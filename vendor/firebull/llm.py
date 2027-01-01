"""OpenAI-compatible chat client for many APIs at once.

Works with NVIDIA NIM, Groq, OpenRouter, Together, a local llama.cpp / vLLM
server, and anything else that speaks /chat/completions.

Providers come from env, in this order:
1. `LLM_PROVIDERS` as a JSON list: [{"base_url": "...", "api_key": "...", "model": "..."}]
2. Numbered blocks: `LLM_BASE_URL_2`, `LLM_API_KEY_2`, `LLM_MODEL_2`, ... up to 9
3. The single block: `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`

When a model is missing or dead, the client asks agent/models.py for the best
models of that API, probes them, and remembers the winner. A local server needs
no key: an empty key means no Authorization header.
"""
import json
import os
import queue
import threading
import time
import urllib.error
import urllib.request

from firebull import models


class LLMError(Exception):
    pass


# Providers that just said "no key / no credit / no balance" rest for a while.
# Re-asking them on every chat message only wasted time before the working API answered.
_DOWN = {}
_DOWN_SECONDS = int(os.environ.get("LLM_DOWN_SECONDS") or 300)
_AUTH_WORDS = ("insufficient_quota", "unfunded", "credit", "balance", "subscription", "exhausted", "plan")


def _mark_down(provider):
    _DOWN[provider["base_url"]] = time.time() + _DOWN_SECONDS


def _is_auth_text(detail):
    low = (detail or "").lower()
    return any(word in low for word in _AUTH_WORDS)


class _Abandon(Exception):
    """Another model already started to answer, so this one stops."""


def _block(base_url, api_key="", model="", name=""):
    base_url = (base_url or "").strip().rstrip("/")
    if not base_url:
        return None
    return {"base_url": base_url, "api_key": (api_key or "").strip(), "model": (model or "").strip(), "name": name or base_url}


def _from_json(raw):
    rows = []
    try:
        data = json.loads(raw)
    except ValueError:
        return rows
    for row in data if isinstance(data, list) else []:
        if isinstance(row, dict):
            block = _block(row.get("base_url") or row.get("url"), row.get("api_key") or row.get("key"), row.get("model"), row.get("name"))
            if block:
                rows.append(block)
    return rows


def _configured():
    """Every configured API, in the order to try them, resting ones included."""
    rows = []
    deepseek = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if deepseek:
        block = _block(
            os.environ.get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com/v1",
            deepseek,
            os.environ.get("DEEPSEEK_MODEL") or "deepseek-chat",
            "deepseek",
        )
        if block:
            rows.append(block)
    rows += _from_json(os.environ.get("LLM_PROVIDERS", "").strip())
    for index in range(2, 10):
        block = _block(
            os.environ.get(f"LLM_BASE_URL_{index}"),
            os.environ.get(f"LLM_API_KEY_{index}"),
            os.environ.get(f"LLM_MODEL_{index}"),
            os.environ.get(f"LLM_NAME_{index}"),
        )
        if block:
            rows.append(block)
    single = _block(
        os.environ.get("LLM_BASE_URL", "https://integrate.api.nvidia.com/v1"),
        os.environ.get("LLM_API_KEY") or os.environ.get("NVIDIA_API_KEY", ""),
        os.environ.get("LLM_MODEL", ""),
        os.environ.get("LLM_NAME"),
    )
    if single and not any(row["base_url"] == single["base_url"] for row in rows):
        rows.append(single)
    local = os.environ.get("LLM_BASE_URL", "").startswith(("http://localhost", "http://127.0.0.1", "http://0.0.0.0"))
    return [row for row in rows if row["api_key"] or local]


def providers():
    """Configured APIs that are not resting after a no-credit/key error."""
    rows = _configured()
    now = time.time()
    return [row for row in rows if _DOWN.get(row["base_url"], 0) <= now]


def _error(kind, message):
    error = LLMError(message)
    error.kind = kind
    return error


def _note_usage(data):
    """Keep the token count the API reports, for the daily report. Never breaks a call."""
    try:
        used = int(data["usage"]["total_tokens"])
        from firebull.paths import WS

        WS.mkdir(parents=True, exist_ok=True)
        with (WS / "usage.log").open("a") as handle:
            handle.write(f"{time.time():.0f} {used}\n")
    except Exception:
        pass


class LLM:
    """One chat client. Tries each provider and each sane model until one answers."""

    def __init__(self, model=None):
        self.providers = providers()
        if not self.providers:
            resting = _configured()
            if resting:
                now = time.time()
                wait = max(1, int(min(_DOWN.get(row["base_url"], now) for row in resting) - now))
                raise LLMError(f"All LLM providers are resting after a no-credit or key error. Try again in {wait}s.")
            raise LLMError("No LLM key. Copy .env.example to .env and set LLM_API_KEY (or LLM_PROVIDERS).")
        self.model = (model or os.environ.get("LLM_MODEL") or self.providers[0]["model"] or "").strip()
        self.base_url = self.providers[0]["base_url"]
        self.api_key = self.providers[0]["api_key"]
        self.temperature = float(os.environ.get("LLM_TEMPERATURE", "0.2"))
        self.timeout = int(os.environ.get("LLM_TIMEOUT") or 120)
        self.retries = int(os.environ.get("LLM_RETRIES") or 2)
        self.auto = os.environ.get("LLM_AUTO_MODEL", "1") != "0"
        self.dead = set()
        # How many models ask the same question at once. One fast answer wins.
        self.race = max(1, int(os.environ.get("CHAT_RACE") or 3))

    def candidates(self, provider):
        """Model names to try on one provider, best first."""
        names = []
        first = provider["model"] or (self.model if provider is self.providers[0] else "")
        if first:
            names.append(first)
        if self.auto:
            names += models.candidates(provider["base_url"], provider["api_key"])
        return [name for name in dict.fromkeys(names) if name and name not in self.dead][:6]

    def chat(self, messages, tools=None, on_text=None):
        """One model answer. Raises LLMError when every provider and model failed.

        With `on_text`, the words reach the caller while the model still writes,
        so a chat message grows in place instead of arriving late and whole.
        """
        if self.race > 1:
            # Mix models from every provider in each race, so one dead provider
            # cannot fill the whole race and block the working one.
            lists = [(provider, self.candidates(provider)) for provider in self.providers]
            pairs = []
            for index in range(max((len(names) for _, names in lists), default=0)):
                for provider, names in lists:
                    if index < len(names):
                        pairs.append((provider, names[index]))
            last = None
            while pairs:
                batch, pairs = pairs[: self.race], pairs[self.race :]
                try:
                    return self._race(batch, messages, tools, on_text)
                except LLMError as error:
                    last = error
            raise last or LLMError("No model answered.")

        last = None
        for provider in self.providers:
            for model in self.candidates(provider):
                shown = []
                sink = (lambda text: (shown.append(text), on_text(text))) if on_text else None
                try:
                    if sink is None:
                        message = self._post(provider, model, messages, tools)
                    else:
                        message = self._stream(provider, model, messages, tools, on_text)
                except LLMError as error:
                    last = error
                    # A failed model after some words is not worth a second try in chat.
                    if shown:
                        return {"role": "assistant", "content": shown[-1]}
                    if error.kind == "auth":
                        _mark_down(provider)
                        break
                    if error.kind == "model":
                        self.dead.add(model)
                        continue
                    continue
                models.remember(provider["base_url"], model)
                self.model = model
                return message
        raise last or LLMError("No model answered.")

    def _race(self, pairs, messages, tools, on_text):
        """Send one question to a few models at once. The first answer wins.

        A slow or dead API then costs one second, not half a minute: as soon as
        a model starts to talk, the other requests are dropped.
        """
        if not pairs:
            raise LLMError("No model to ask.")
        results = queue.Queue()
        lock = threading.Lock()
        winner = {"index": None}

        def worker(index, provider, model):
            parts = []

            def sink(text):
                with lock:
                    if winner["index"] is None:
                        winner["index"] = index
                    if winner["index"] != index:
                        raise _Abandon()
                parts.append(text)
                on_text(text)

            try:
                if on_text is None:
                    message = self._post(provider, model, messages, tools)
                else:
                    message = self._stream(provider, model, messages, tools, sink)
            except _Abandon:
                return
            except LLMError as error:
                if getattr(error, "kind", "") == "auth":
                    _mark_down(provider)
                results.put(("error", index, provider, model, error))
                return
            except Exception as error:  # a broken partial line must not hang the race
                results.put(("error", index, provider, model, LLMError(f"{type(error).__name__}: {error}")))
                return
            with lock:
                if winner["index"] is None:
                    winner["index"] = index
                mine = winner["index"] == index
            if mine:
                results.put(("ok", index, provider, model, message))

        threads = []
        for index, (provider, model) in enumerate(pairs):
            thread = threading.Thread(target=worker, args=(index, provider, model), daemon=True)
            thread.start()
            threads.append(thread)

        deadline = time.time() + self.timeout
        errors = []
        while time.time() < deadline:
            try:
                kind, _index, provider, model, payload = results.get(timeout=1)
            except queue.Empty:
                continue
            if kind == "ok":
                models.remember(provider["base_url"], model)
                self.model = model
                return payload
            errors.append(payload)
            if len(errors) >= len(pairs):
                # Every model in this batch failed: no point waiting for the timeout.
                raise errors[-1]
        raise errors[-1] if errors else LLMError("No model answered in time.")

    def _stream(self, provider, model, messages, tools, on_text):
        """Read the answer as server-sent events and pass the growing text on."""
        body = {
            "model": model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": int(os.environ.get("LLM_MAX_TOKENS", "4096")),
            "stream": True,
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        body.update(self._extra(provider))
        request = urllib.request.Request(
            provider["base_url"] + "/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers=self._headers(provider),
            method="POST",
        )
        calls = {}
        parts = []
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                for raw in response:
                    line = raw.decode("utf-8", "replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except ValueError:
                        continue
                    for choice in chunk.get("choices") or []:
                        delta = choice.get("delta") or {}
                        piece = delta.get("content") or ""
                        if piece:
                            parts.append(piece)
                            on_text("".join(parts))
                        for call in delta.get("tool_calls") or []:
                            slot = calls.setdefault(
                                call.get("index", 0),
                                {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
                            )
                            if call.get("id"):
                                slot["id"] = call["id"]
                            function = call.get("function") or {}
                            if function.get("name"):
                                slot["function"]["name"] += function["name"]
                            if function.get("arguments"):
                                slot["function"]["arguments"] += function["arguments"]
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:300]
            if error.code in (401, 402, 403) or (error.code == 429 and _is_auth_text(detail)):
                raise _error("auth", f"Key rejected or no plan/credit at {provider['name']}: {detail}")
            raise _error("http", f"LLM HTTP {error.code}: {detail}")
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise _error("net", f"LLM connection error: {getattr(error, 'reason', error)}")
        message = {"role": "assistant", "content": "".join(parts)}
        if calls:
            message["tool_calls"] = [calls[index] for index in sorted(calls)]
        return message

    @staticmethod
    def _extra(provider):
        """Speed: NVIDIA reasoning models write hidden thinking before the answer.

        With thinking off, the first real word comes in under a second instead of
        ten. Other APIs do not get this field.
        """
        if os.environ.get("LLM_DISABLE_THINKING", "1") == "0":
            return {}
        if "nvidia" in (provider.get("base_url") or ""):
            return {"chat_template_kwargs": {"enable_thinking": False}}
        return {}

    @staticmethod
    def _headers(provider):
        headers = {"Content-Type": "application/json"}
        if provider["api_key"]:
            headers["Authorization"] = f"Bearer {provider['api_key']}"
        return headers

    def _post(self, provider, model, messages, tools=None):
        body = {
            "model": model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": int(os.environ.get("LLM_MAX_TOKENS", "4096")),
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        body.update(self._extra(provider))
        headers = self._headers(provider)
        request = urllib.request.Request(
            provider["base_url"] + "/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        for attempt in range(max(self.retries, 1)):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    data = json.load(response)
                _note_usage(data)
                return data["choices"][0]["message"]
            except urllib.error.HTTPError as error:
                detail = error.read().decode("utf-8", "replace")[:300]
                if error.code in (401, 402, 403) or (error.code == 429 and _is_auth_text(detail)):
                    raise _error("auth", f"Key rejected or no plan/credit at {provider['name']}: {detail}")
                if error.code in (404, 410, 422) or "model" in detail.lower() and error.code == 400:
                    raise _error("model", f"{model} is not usable: {detail}")
                if error.code in (429, 500, 502, 503, 504) and attempt + 1 < self.retries:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise _error("http", f"LLM HTTP {error.code}: {detail}")
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                reason = getattr(error, "reason", error)
                if attempt + 1 < self.retries:
                    time.sleep(1)
                    continue
                raise _error("net", f"LLM connection error: {reason}")
        raise _error("net", "LLM gave up.")
