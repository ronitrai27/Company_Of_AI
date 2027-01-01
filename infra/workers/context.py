"""What an agent gets to know before it decides, and the whiteboard it writes on. All of it from Postgres.

Agents have no database access of their own: agent/agents/ only sees the `Run` that is put together here.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from agent_runtime.manager import Card
from agent_runtime.shared.run import PastStep, Run
from psycopg.types.json import Jsonb

from database import Connection, Pool, as_tenant

CHAT, CHAT_TEXT = 10, 2_000  # messages, and characters of each
COMPANY = 4_000  # characters
BOARD = 30  # cards

RUN = """
SELECT r.tenant_id, r.id, r.agent_id, r.session_id, r.task, r.created_at, v.role, v.role_config, v.apps, a.name,
       coalesce((SELECT settings ->> 'timeZone' FROM company_settings), 'UTC') AS zone
  FROM runs r
  JOIN agents a ON a.tenant_id = r.tenant_id AND a.id = r.agent_id
  JOIN agent_versions v ON v.tenant_id = r.tenant_id AND v.agent_id = r.agent_id AND v.version = r.agent_version
 WHERE r.id = %s"""
STEPS = "SELECT turn, place, tool, status, output, title, input FROM run_steps WHERE run_id = %s ORDER BY turn, place"
EARLIER = """
SELECT m.from_user_id IS NOT NULL AS founder, left(m.text, %s) AS text FROM messages m
  JOIN runs r ON r.tenant_id = m.tenant_id AND r.id = m.run_id
 WHERE r.session_id = %s AND (r.created_at, r.id) < (%s, %s) ORDER BY m.created_at DESC, m.id DESC LIMIT %s"""
WAITS = """
SELECT s.title FROM approvals p JOIN runs r ON r.tenant_id = p.tenant_id AND r.id = p.run_id
  JOIN run_steps s ON s.tenant_id = p.tenant_id AND s.run_id = p.run_id AND s.turn = p.turn AND s.place = p.place
 WHERE r.session_id = %s AND r.id <> %s AND p.status = 'waiting' ORDER BY p.asked_at"""
ABOUT = """
SELECT left(f.content, %s) AS text FROM vault_files f JOIN sessions s ON s.tenant_id = f.tenant_id AND s.user_id = f.user_id
 WHERE s.id = %s AND f.name = 'company-info.md'"""
CARDS = """
SELECT c.title, c.status, c.status_reason, c.deadline, a.name AS owner, jsonb_array_length(c.done_when) AS points,
       (SELECT count(*) FROM jsonb_array_elements(c.done_when) d WHERE d ->> 'done' = 'true') AS checked
  FROM cards c LEFT JOIN agents a ON a.tenant_id = c.tenant_id AND a.id = c.owner_id
 WHERE c.status <> 'cancelled' ORDER BY c.created_at DESC LIMIT %s"""


async def load_run(db: Connection, id: str) -> Run:
    async def rows(text: str, *values: Any) -> list[dict[str, Any]]:
        return await (await db.execute(text, values)).fetchall()

    found = await rows(RUN, id)
    if not found:
        raise LookupError("this run was deleted")
    run, zone = found[0], zone_of(found[0]["zone"])
    steps = [PastStep(**row) for row in await rows(STEPS, id)]
    session = run["session_id"]
    chat = await rows(EARLIER, CHAT_TEXT, session, run["created_at"], id, CHAT) if session else []
    waits = await rows(WAITS, session, id) if session else []
    about = await rows(ABOUT, COMPANY, session) if session else []
    return Run(
        run["tenant_id"], run["id"], run["agent_id"], run["role"], run["task"], steps,
        name=run["name"],
        model=run["role_config"].get("model") or "",
        wishes=run["role_config"].get("instructions") or "",
        apps=run["apps"],
        asked_at=run["created_at"].astimezone(zone),
        chat=[f"{'Founder' if m['founder'] else 'You'}: {m['text']}" for m in reversed(chat)]
        + [f"You: This is not done yet. It waits until you press Accept or Reject on its card, words don't count: {w['title']}" for w in waits],
        board=[line_of(card, zone) for card in reversed(await rows(CARDS, BOARD))],
        company=about[0]["text"] if about else "",
    )  # fmt: skip


def zone_of(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def line_of(card: dict[str, Any], zone: ZoneInfo) -> str:
    """One card as the Manager reads it: "Leads board updated": waiting, nobody has started, due Friday 02 January."""
    status = "waiting, nobody has started" if card["status"] == "ready" else card["status"].replace("_", " ")
    who = f" ({card['owner']})" if card["owner"] else ""
    checked = f", {card['checked']} of {card['points']} points checked" if card["checked"] else ""
    due = f", due {card['deadline'].astimezone(zone):%A %d %B %Y, %H:%M}" if card["deadline"] else ""
    why = f": {card['status_reason']}" if card["status_reason"] else ""
    return f'"{card["title"]}"{who}: {status}{checked}{due}{why}'


class Whiteboard:
    """Where add_card ends up. The office sees the new row by itself (NOTIFY in db/0017_whiteboard.sql)."""

    def __init__(self, pool: Pool) -> None:
        self.pool = pool

    async def add(self, run: Run, call_id: UUID, card: Card) -> None:
        key = f"add_card:{call_id}"  # the same when the step is done again, so there is never a second card
        points = Jsonb([{"text": text, "done": False} for text in card.done_when])
        deadline = datetime.fromisoformat(card.deadline) if card.deadline else None
        async with as_tenant(self.pool, run.tenant_id) as db:
            await db.execute(
                """INSERT INTO cards (tenant_id, title, brief, done_when, for_role, made_by, deadline, idempotency_key)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (tenant_id, idempotency_key) DO NOTHING""",
                (run.tenant_id, card.title, card.goal, points, card.for_role, run.agent_id, deadline, key),
            )
            await db.execute(
                """INSERT INTO card_events (tenant_id, card_id, agent_id, kind, text, idempotency_key)
                   SELECT tenant_id, id, %s, 'created', title, %s FROM cards WHERE idempotency_key = %s
                   ON CONFLICT (tenant_id, idempotency_key) DO NOTHING""",
                (run.agent_id, f"{key}:created", key),
            )
