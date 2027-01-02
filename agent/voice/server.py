"""The voice server. The web app asks for a room with one agent in it; the agent joins, and the call starts.

GET  /health   {"ready": true} when there are keys for the voice and for the model
POST /call     Wish in shared/call.schema.json, answered with the address and a short-lived key of the room

Only the web app may ask: it has checked the login. So this port stays on this computer, and a request from a web page is refused.
"""

from __future__ import annotations

import asyncio
import logging
import os
import secrets
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from uuid import UUID

from aiohttp import web
from pydantic import ValidationError

import livekit_server
from agent import Wish
from call import MAX_CALL_S, Call, Keys
from chat import Pool, make_pool
from talker import server

PORT = 8091
HOSTS = {f"{name}:{PORT}" for name in ("localhost", "127.0.0.1", "voice")}
JOIN_S = 10
POOL = web.AppKey("pool", Pool)
log = logging.getLogger("server")
calls: dict[UUID, asyncio.Task[None]] = {}  # one per company


@web.middleware
async def only_the_web_app(request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]) -> web.StreamResponse:
    if "Origin" in request.headers or request.host not in HOSTS:
        raise web.HTTPForbidden
    return await handler(request)


def keys() -> Keys | None:
    names = ("SARVAM_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "POLICY_TOKEN")  # Sarvam's is also a model's
    sarvam, openai, anthropic, policy = (os.environ.get(name) or "" for name in names)
    url = os.environ.get("POLICY_URL") or "http://127.0.0.1:8090"
    return Keys(sarvam, openai, anthropic, policy, url) if sarvam and policy else None


def cant_talk(model: str, keys: Keys) -> str:
    """Why an agent with this model can't be called. Empty: it can."""
    if model.startswith("sarvam:"):
        return ""  # its key is the voice's
    if model.startswith("custom:"):
        key = server(model)[1]
        return f"{key} is missing" if key and not os.environ.get(key) else ""
    if model.startswith("claude-"):
        return "" if keys.anthropic else "ANTHROPIC_API_KEY is missing"
    return "" if keys.openai else "OPENAI_API_KEY is missing"


async def health(_: web.Request) -> web.Response:
    return web.json_response({"ready": keys() is not None})


async def start_call(request: web.Request) -> web.Response:
    have = keys()
    if not have:
        raise web.HTTPServiceUnavailable(text="SARVAM_API_KEY or POLICY_TOKEN is missing")
    try:
        wish = Wish.model_validate_json(await request.text())
    except ValidationError as error:
        raise web.HTTPBadRequest(text=str(error)) from None
    if why := cant_talk(wish.agent.model, have):
        raise web.HTTPServiceUnavailable(text=why)

    if old := calls.get(wish.tenant):
        old.cancel()
        await asyncio.wait([old])
    room = f"call-{secrets.token_hex(8)}"
    token = livekit_server.room_token(room, "agent", MAX_CALL_S)
    call = Call(livekit_server.URL, token, have, wish, request.app[POOL], os.environ["APP_DATABASE_URL"])
    task = calls[wish.tenant] = asyncio.create_task(call.run())
    task.add_done_callback(lambda done: end_call(wish.tenant, done))
    joined = asyncio.create_task(call.joined.wait())
    await asyncio.wait([joined, task], timeout=JOIN_S, return_when=asyncio.FIRST_COMPLETED)
    if not call.joined.is_set():
        joined.cancel()
        task.cancel()
        raise web.HTTPBadGateway(text="the agent could not join the room")
    return web.json_response({"url": livekit_server.URL, "token": livekit_server.room_token(room, "user", MAX_CALL_S)})


def end_call(tenant: UUID, task: asyncio.Task[None]) -> None:
    if calls.get(tenant) is task:
        del calls[tenant]
    if not task.cancelled() and (error := task.exception()):
        log.error("a call crashed", exc_info=error)


async def running(app: web.Application) -> AsyncIterator[None]:
    app[POOL] = pool = make_pool(os.environ["APP_DATABASE_URL"])
    await pool.open()
    livekit = await livekit_server.start()
    log.info("ready on port %d", PORT)
    yield
    going = list(calls.values())
    for task in going:
        task.cancel()
    await asyncio.gather(*going, return_exceptions=True)
    livekit_server.stop(livekit)
    await pool.close()


def make_app() -> web.Application:
    app = web.Application(middlewares=[only_the_web_app])
    app.cleanup_ctx.append(running)
    app.router.add_get("/health", health)
    app.router.add_post("/call", start_call)
    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(name)s: %(message)s", datefmt="%H:%M:%S")
    for noisy in ("aiohttp.access", "httpx", "httpx2"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    logging.getLogger("livekit").addFilter(lambda record: "libwebrtc" not in record.getMessage())
    if not os.environ.get("APP_DATABASE_URL"):
        raise SystemExit(f"APP_DATABASE_URL is missing. Without Docker: uv run --env-file ../../.env {Path(__file__).name}")
    web.run_app(make_app(), host=livekit_server.BIND, port=PORT, print=None)


if __name__ == "__main__":
    main()
