"""Daily job report, page change alert, search in your documents, token usage."""
import hashlib
import json
import re
import time
import urllib.request

from firebull import jobs
from firebull.paths import WS
from firebull.registry import register

_STR = {"type": "string"}


@register("report", "Report of the last 24 hours: jobs done and failed, and tokens used.", {"type": "object", "properties": {}})
def report(args):
    since = time.time() - 86400
    rows = [m for m in jobs.recent(500) if m.get("created", 0) >= since]
    count = {}
    for m in rows:
        count[m["status"]] = count.get(m["status"], 0) + 1
    failed = [{"id": m["id"], "task": m["task"][:80], "error": m.get("error", "")[:120]}
              for m in rows if m["status"] == "error"]
    tokens = 0
    try:
        for line in (WS / "usage.log").read_text().splitlines():
            when, used = line.split()
            if float(when) >= since:
                tokens += int(used)
    except (OSError, ValueError):
        pass
    return {"ok": True, "jobs": count, "failed": failed[:10], "tokens_reported_by_api": tokens}


@register("page_watch", "Check if a web page's text changed since the last check (price drop, new post). Schedule it with automate.",
          {"type": "object", "properties": {"url": _STR}, "required": ["url"]})
def page_watch(args):
    url = str(args.get("url") or "")
    if not url.startswith(("http://", "https://")):
        return {"ok": False, "error": "Give an http(s) URL."}
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=30) as response:
            html = response.read(2_000_000).decode("utf-8", "replace")
    except Exception as error:
        return {"ok": False, "error": str(error)[:200]}
    html = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
    text = " ".join(re.sub(r"<[^>]+>", " ", html).split())
    store = WS / "watch.json"
    try:
        seen = json.loads(store.read_text())
    except (OSError, ValueError):
        seen = {}
    digest = hashlib.sha256(text.encode()).hexdigest()
    old = seen.get(url)
    seen[url] = digest
    WS.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps(seen))
    return {"ok": True, "first_check": old is None, "changed": old is not None and old != digest, "text": text[:1500]}


@register("docs_search", "Search your own text documents (.txt .md .csv) in workspace/docs and get the best matching parts.",
          {"type": "object", "properties": {"query": _STR}, "required": ["query"]})
def docs_search(args):
    words = set(re.findall(r"\w+", str(args.get("query") or "").lower()))
    if not words:
        return {"ok": False, "error": "Give a query."}
    folder = WS / "docs"
    hits = []
    for path in folder.rglob("*"):
        if path.suffix.lower() not in (".txt", ".md", ".csv") or not path.resolve().is_relative_to(folder.resolve()):
            continue
        text = path.read_text(errors="replace")
        for start in range(0, len(text), 800):
            part = text[start:start + 1000]
            score = len(words & set(re.findall(r"\w+", part.lower())))
            if score:
                hits.append((score, path.name, part))
    hits.sort(key=lambda h: h[0], reverse=True)
    return {"ok": True, "matches": [{"file": f, "text": p} for _, f, p in hits[:4]]}
