"""Voice preview server: starts LiveKit, serves the page and runs one agent per call.
The page and call setup answer on localhost only. The audio port (UDP 7882) is on your network card, encrypted by WebRTC.

    uv run python preview/setup.py                                   # once
    uv run --env-file ../../../.env python preview/server.py         # then open http://localhost:8090
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import secrets
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

from aiohttp import web
from audio import LANGUAGES, Call
from livekit import api

HERE = Path(__file__).parent
PORT, LK_PORT = 8090, 7880
LK_URL = f"ws://127.0.0.1:{LK_PORT}"
KEY, SECRET = "preview", secrets.token_hex(32)       # made up fresh on every start; nothing to register or store
MAX_CALLS, MAX_CALL_S = 4, 15 * 60
PAGES = {"/": "index.html", "/face": "face.html", "/face.js": "face.js", "/voice.js": "voice.js"}
HOSTS = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
log = logging.getLogger("server")
calls: set[asyncio.Task] = set()


def token(room: str, who: str) -> str:
    return (api.AccessToken(KEY, SECRET).with_identity(who).with_ttl(timedelta(seconds=MAX_CALL_S))
            .with_grants(api.VideoGrants(room_join=True, room=room)).to_jwt())


def start_livekit() -> subprocess.Popen:
    exe, pid = HERE / "bin" / "livekit-server.exe", HERE / "bin" / "livekit.pid"
    if not exe.exists() or not (HERE / "bin" / "silero_vad.onnx").exists():
        raise SystemExit("Run this first:  uv run python preview/setup.py")
    if pid.exists():                                 # left over from a run that was killed
        subprocess.run(["taskkill", "/F", "/PID", pid.read_text(), "/FI", "IMAGENAME eq livekit-server.exe"], capture_output=True)
    config = (f"port: {LK_PORT}\nbind_addresses: ['127.0.0.1']\nkeys: {{{KEY}: {SECRET}}}\n"
              f"rtc: {{udp_port: {LK_PORT + 2}, tcp_port: 0}}\nroom: {{max_participants: 2, empty_timeout: 30}}\n")
    p = subprocess.Popen([str(exe)], env={**os.environ, "LIVEKIT_CONFIG": config, "SARVAM_API_KEY": "", "GROQ_API_KEY": "", "OPENAI_API_KEY": ""},
                         stdout=(HERE / "bin" / "livekit.log").open("w"), stderr=subprocess.STDOUT)
    pid.write_text(str(p.pid))
    return p


@web.middleware
async def local_only(request: web.Request, handler):
    """Other websites must not be able to start calls on your API key."""
    origin = request.headers.get("Origin")
    if request.host not in HOSTS or (origin and origin.removeprefix("http://") not in HOSTS):
        raise web.HTTPForbidden(text="This preview only answers its own page on localhost.")
    return await handler(request)


async def page(request: web.Request) -> web.FileResponse:
    return web.FileResponse(HERE / PAGES[request.path], headers={"Cache-Control": "no-store"})


async def new_call(request: web.Request) -> web.Response:
    if len(calls) >= MAX_CALLS:
        return web.json_response({"error": "Too many calls are open. Close another tab and try again."}, status=429)
    body = await request.json()
    language, pace = body.get("language", "auto"), min(1.0, max(0.0, float(body.get("pace", 1))))      # tests ask for faster fake tools
    if language not in LANGUAGES:
        return web.json_response({"error": "Unknown language."}, status=400)
    room = f"preview-{secrets.token_hex(4)}"
    task = asyncio.create_task(Call(LK_URL, token(room, "agent"), os.environ["SARVAM_API_KEY"], language, pace).run(MAX_CALL_S))
    calls.add(task)

    def done(t: asyncio.Task) -> None:
        calls.discard(t)
        if not t.cancelled() and t.exception():
            log.error("call crashed", exc_info=t.exception())

    task.add_done_callback(done)
    return web.json_response({"url": LK_URL, "token": token(room, "you")})


async def lifecycle(_app: web.Application):
    livekit = start_livekit()
    for _ in range(50):
        if livekit.poll() is not None:
            raise SystemExit(f"LiveKit stopped at once. See {HERE / 'bin' / 'livekit.log'} (is port {LK_PORT} in use?)")
        with contextlib.suppress(OSError):
            _r, w = await asyncio.open_connection("127.0.0.1", LK_PORT)
            w.close()
            break
        await asyncio.sleep(0.1)
    log.info("ready: http://localhost:%d", PORT)
    yield
    for t in list(calls):
        t.cancel()
    await asyncio.gather(*calls, return_exceptions=True)
    livekit.terminate()
    (HERE / "bin" / "livekit.pid").unlink(missing_ok=True)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(name)s: %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    logging.getLogger("livekit").addFilter(lambda r: "libwebrtc" not in r.getMessage())  # WebRTC internals
    if not os.environ.get("SARVAM_API_KEY") or not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("SARVAM_API_KEY or GROQ_API_KEY is missing. Start with:  uv run --env-file ../../../.env python preview/server.py")
    app = web.Application(middlewares=[local_only])
    app.cleanup_ctx.append(lifecycle)
    for path in PAGES:
        app.router.add_get(path, page)
    app.router.add_post("/call", new_call)
    web.run_app(app, host="127.0.0.1", port=PORT, print=None)


if __name__ == "__main__":
    main()
