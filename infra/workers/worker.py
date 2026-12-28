"""Starts the worker. Kill it at any moment: the runs go on from their last finished step when a worker is back.

    uv run worker.py                 both queues, for your own computer
    uv run worker.py interactive     only chat, or only `background`: on a server, each has its own machines
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from temporalio.client import Client
from temporalio.worker import Worker

from agent import Agent
from database import Pool, make_pool
from dispatcher import Dispatcher
from practice import PracticeAgent
from steps import Steps
from workflow import RunWorkflow

QUEUES = {"chat": "interactive", "background": "background"}  # kind of run -> queue
AT_ONCE = {"interactive": 100, "background": 500}  # steps, not runs: a waiting run takes no place


async def connect() -> Client:
    key = os.environ.get("TEMPORAL_API_KEY") or None  # only Temporal Cloud has one
    return await Client.connect(
        os.environ.get("TEMPORAL_ADDRESS") or "127.0.0.1:7233",
        namespace=os.environ.get("TEMPORAL_NAMESPACE") or "default",
        api_key=key,
        tls=bool(key),
    )


def make_worker(client: Client, pool: Pool, agent: Agent, queue: str) -> Worker:
    steps = Steps(pool, agent)
    return Worker(
        client,
        task_queue=queue,
        workflows=[RunWorkflow],
        activities=[steps.begin, steps.decide, steps.use_tool, steps.finish],
        max_concurrent_activities=AT_ONCE[queue],
        max_heartbeat_throttle_interval=timedelta(seconds=1),  # so Stop arrives within about a second
        default_heartbeat_throttle_interval=timedelta(seconds=1),
        graceful_shutdown_timeout=timedelta(seconds=5),
    )


async def main(names: list[str]) -> None:
    url = os.environ["APP_DATABASE_URL"]
    client = await connect()
    agent = PracticeAgent(float(os.environ.get("PRACTICE_PACE") or 1.5))  # the Manager takes this place
    async with make_pool(url) as pool:
        workers = [make_worker(client, pool, agent, queue) for queue in names or QUEUES.values()]
        logging.getLogger(__name__).info("ready: %s", ", ".join(names or QUEUES.values()))
        dispatcher = Dispatcher(client, pool, url, QUEUES)
        await asyncio.gather(dispatcher.run(), *(worker.run() for worker in workers))


def run(coroutine) -> None:
    # psycopg can't use the default event loop of Windows
    loop = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    try:
        asyncio.run(coroutine, loop_factory=loop)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    load_dotenv(Path(__file__).resolve().parent / "../../.env")  # in Docker there is none
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s", datefmt="%H:%M:%S")
    if unknown := set(sys.argv[1:]) - set(AT_ONCE):
        sys.exit(f"no such queue: {', '.join(unknown)}")
    run(main(sys.argv[1:]))
