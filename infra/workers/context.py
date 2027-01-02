"""What an agent gets to know before it decides, and the whiteboard it writes on. All of it from Postgres.

Agents have no database access of their own: agent/agents/ only sees the `Run` that is put together here.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from agent_runtime.manager import Card, Days
from agent_runtime.researcher import Question, Scope
from agent_runtime.researcher.case import Fact, Known, Opened, PageRead, Proof, Start, Verdicts
from agent_runtime.researcher.check import same_text
from agent_runtime.shared.run import PastStep, Run
from agent_runtime.shared.tools.policy import Page
from psycopg.types.json import Jsonb

from database import Connection, Pool, as_tenant

CHAT, CHAT_TEXT = 10, 2_000  # messages, and characters of each
COMPANY = 4_000  # characters
WORKS, WORK_TEXT, LAST_WORK = 8, 3_000, 12_000  # background runs, and characters of each result. The newest may be longer
GOING = timedelta(minutes=10)  # so long after its start a research can still be joined with the next message
KNOWN, KNOWN_FACTS = 20, 4  # pages of earlier researches, and facts of each
OPEN, DONE, LOOKED_UP = 100, 60, 100  # cards

RUN = """
SELECT r.tenant_id, r.id, r.agent_id, r.session_id, r.kind, r.task, r.created_at, v.role, v.role_config, v.apps, a.name,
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
# Only of this chat: a new chat starts without the old ones. Work from a card has no chat, so it counts from when this one began
WORK = """
SELECT r.title, r.status, r.created_at,
       left(r.result, CASE row_number() OVER (ORDER BY r.created_at DESC) WHEN 1 THEN %s ELSE %s END) AS result,
       (SELECT string_agg(f.name, ', ') FROM vault_files f WHERE f.tenant_id = r.tenant_id AND f.run_id = r.id) AS files FROM runs r
 WHERE r.agent_id = %s AND r.kind = 'background' AND (r.session_id = %s OR r.session_id IS NULL
   AND (r.ended_at IS NULL OR r.created_at >= (SELECT min(created_at) FROM runs WHERE session_id = %s)))
 ORDER BY r.created_at DESC LIMIT %s"""
GOING_ON = """
SELECT id, title, task FROM runs
 WHERE session_id = %s AND agent_id = %s AND kind = 'background' AND ended_at IS NULL AND stop_requested_at IS NULL AND created_at > %s ORDER BY created_at"""
ABOUT = """
SELECT left(f.content, %s) AS text FROM vault_files f JOIN sessions s ON s.tenant_id = f.tenant_id AND s.user_id = f.user_id
 WHERE s.id = %s AND f.name = 'company-info.md'"""
# Work from a card has no chat, so nobody to take it from: then it is the file that was changed last
ABOUT_ANY = "SELECT left(content, %s) AS text FROM vault_files WHERE name = 'company-info.md' ORDER BY updated_at DESC LIMIT 1"
FILES = """
SELECT f.name FROM vault_files f JOIN sessions s ON s.tenant_id = f.tenant_id AND s.user_id = f.user_id
 WHERE s.id = %s ORDER BY f.updated_at DESC LIMIT 30"""
CARD = """
SELECT c.title, c.status, c.status_reason, c.deadline, c.status_at, c.created_at, a.name AS owner, jsonb_array_length(c.done_when) AS points,
       (SELECT count(*) FROM jsonb_array_elements(c.done_when) d WHERE d ->> 'done' = 'true') AS checked
  FROM cards c LEFT JOIN agents a ON a.tenant_id = c.tenant_id AND a.id = c.owner_id
"""
ON_BOARD = CARD + "WHERE c.status NOT IN ('done', 'cancelled') ORDER BY c.created_at DESC LIMIT %s"
# Since the start of last month, so "last month" can be answered without another look
LATELY_DONE = CARD + """WHERE c.status = 'done' AND c.status_at >= (date_trunc('month', %s AT TIME ZONE %s) - interval '1 month') AT TIME ZONE %s
 ORDER BY c.status_at DESC LIMIT %s"""
COUNTS = "SELECT period, done, added FROM app.tasks_by_period(%s, %s)"
IN_DAYS = """WHERE c.status <> 'cancelled' AND (c.created_at >= %(since)s AND c.created_at < %(until)s
    OR c.status = 'done' AND c.status_at >= %(since)s AND c.status_at < %(until)s) ORDER BY c.created_at DESC"""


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
    about = await (rows(ABOUT, COMPANY, session) if session else rows(ABOUT_ANY, COMPANY))
    files = await rows(FILES, session) if session else []
    work = await rows(WORK, LAST_WORK, WORK_TEXT, run["agent_id"], session, session, WORKS) if run["kind"] == "chat" else []
    going = await rows(GOING_ON, session, run["agent_id"], run["created_at"] - GOING) if run["kind"] == "chat" and session else []
    asked, open_cards = run["created_at"], await rows(ON_BOARD, OPEN)
    done = await rows(LATELY_DONE, asked, zone.key, zone.key, DONE)
    states = Counter(state_of(card) for card in open_cards)
    counts = [f"now open: {len(open_cards)}" + "".join(f"; {state}: {n}" for state, n in states.items())]
    counts += [f"{row['period']}: {row['done']} done, {row['added']} added" for row in await rows(COUNTS, asked, zone.key)]
    return Run(
        run["tenant_id"], run["id"], run["agent_id"], run["role"], run["task"], steps,
        name=run["name"],
        kind=run["kind"],
        depth=run["role_config"].get("depth") or "neutral",
        model=run["role_config"].get("model") or "",
        work_model=run["role_config"].get("work_model") or run["role_config"].get("model") or "",  # none chosen: the same
        wishes=run["role_config"].get("instructions") or "",
        apps=run["apps"],
        asked_at=run["created_at"].astimezone(zone),
        chat=[f"{'Founder' if m['founder'] else 'You'}: {m['text']}" for m in reversed(chat)]
        + [f"You: This is not done yet. It waits until you press Accept or Reject on its card, words don't count: {w['title']}" for w in waits],
        board=[line_of(card, zone) for card in reversed(open_cards)],
        done=[line_of(card, zone) for card in done],
        counts=counts,
        work=[f"“{w['title']}”, asked {w['created_at'].astimezone(zone):%d %B, %H:%M}: {w['status']}{f", saved in the Vault as {w['files']}" if w['files'] else ''}\n{w['result']}".strip() for w in work],
        going={w["id"]: f"{w['title']}\n{w['task']}" for w in going},
        company=about[0]["text"] if about else "",
        vault=[f["name"] for f in files],
    )  # fmt: skip


def zone_of(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def state_of(card: dict[str, Any]) -> str:
    words = {"ready": "waiting, nobody has started", "needs_approval": "NEEDS THE FOUNDER'S OK"}
    return words.get(card["status"], card["status"].replace("_", " "))


def line_of(card: dict[str, Any], zone: ZoneInfo) -> str:
    """One card as the Manager reads it: "Leads board updated": waiting, nobody has started, due Friday 02 January."""
    if card["status"] == "done":
        return f'"{card["title"]}"{f" ({card['owner']})" if card["owner"] else ""}: done {card["status_at"].astimezone(zone):%A %d %B %Y, %H:%M}'
    status = state_of(card)
    who = f" ({card['owner']})" if card["owner"] else ""
    checked = f", {card['checked']} of {card['points']} points checked" if card["checked"] else ""
    due = f", due {card['deadline'].astimezone(zone):%A %d %B %Y, %H:%M}" if card["deadline"] else ""
    why = f": {card['status_reason']}" if card["status_reason"] else ""
    return f'"{card["title"]}"{who}: {status}{checked}{due}{why}'


class Whiteboard:
    """Where add_card ends up. The office sees the new row by itself (NOTIFY in db/0017_whiteboard.sql)."""

    def __init__(self, pool: Pool) -> None:
        self.pool = pool

    async def look(self, run: Run, days: Days) -> str:
        zone = run.asked_at.tzinfo
        since = datetime.combine(days.since, time(), zone)
        until = datetime.combine(days.until + timedelta(days=1), time(), zone)
        async with as_tenant(self.pool, run.tenant_id) as db:
            cards = await (await db.execute(CARD + IN_DAYS, {"since": since, "until": until})).fetchall()
        done = [c for c in cards if c["status"] == "done" and since <= c["status_at"] < until]
        added = [c for c in cards if since <= c["created_at"] < until]
        shown = "\n".join(f"- {line_of(c, zone)}" for c in cards[:LOOKED_UP]) or "No tasks in these days."
        more = f"\nand {len(cards) - LOOKED_UP} more" if len(cards) > LOOKED_UP else ""
        return f"{days.since} to {days.until}: {len(done)} done, {len(added)} added.\n{shown}{more}"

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


class LeadFile:
    """Where the GTM agent keeps its list of leads: a .csv file in the Vault (db/0029_leads_file.sql)."""

    def __init__(self, pool: Pool) -> None:
        self.pool = pool

    async def save(self, run: Run, title: str, rows: str) -> str | None:
        async with as_tenant(self.pool, run.tenant_id) as db:
            row = await (await db.execute("SELECT app.save_leads(%s, %s, %s) AS name", (run.id, title, rows[:200_000]))).fetchone()
        return row["name"] if row else None


class CaseFile:
    """Where the Researcher writes things down (db/0022_research.sql, 0023, 0025, 0026). Every row has a fixed key, so twice is once."""

    def __init__(self, pool: Pool) -> None:
        self.pool = pool

    async def start(self, run: Run, start: Start) -> None:
        async with as_tenant(self.pool, run.tenant_id) as db:
            await db.execute("SELECT app.start_research(%s, %s, %s, %s, %s)", (run.id, start.title, start.task, start.instead_of, start.save_as))

    async def save_file(self, run: Run, kind: str) -> str | None:
        async with as_tenant(self.pool, run.tenant_id) as db:
            row = await (await db.execute("SELECT app.save_research(%s, %s) AS name", (run.id, kind))).fetchone()
        return row["name"] if row else None

    async def save_scope(self, run: Run, scope: Scope) -> None:
        async with as_tenant(self.pool, run.tenant_id) as db:
            await db.execute(
                """INSERT INTO research (tenant_id, run_id, depth, goal, decision, kinds, assumptions)
                   VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (tenant_id, run_id) DO NOTHING""",
                (run.tenant_id, run.id, run.depth, scope.goal, scope.decision, list(scope.kinds), scope.assumptions),
            )

    async def save_questions(self, run: Run, questions: list[Question]) -> None:
        async with as_tenant(self.pool, run.tenant_id) as db, db.cursor() as cursor:
            await cursor.executemany(
                """INSERT INTO research_questions (tenant_id, run_id, id, track, question, why, important, waits_for, part)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (tenant_id, run_id, id) DO NOTHING""",
                [(run.tenant_id, run.id, q.id, q.track, q.question, q.why, q.important, q.waits_for, q.part) for q in questions],
            )

    async def save_verdicts(self, run: Run, found: Verdicts) -> None:
        await self.save_questions(run, found.new)
        async with as_tenant(self.pool, run.tenant_id) as db, db.cursor() as cursor:
            await cursor.executemany(
                """INSERT INTO research_verdicts (tenant_id, run_id, round, question_id, verdict, why, look, clash)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (tenant_id, run_id, round, question_id) DO NOTHING""",
                [(run.tenant_id, run.id, found.round, v.question, v.verdict, v.why, v.look, v.clash) for v in found.verdicts],
            )

    async def page(self, run: Run, id: UUID) -> PageRead | None:
        key = (run.id, id)
        async with as_tenant(self.pool, run.tenant_id) as db:
            page = await (
                await db.execute("SELECT id, url, title, published, text, copy_of, opened_at, gone FROM research_pages WHERE run_id = %s AND id = %s", key)
            ).fetchone()
            facts = await (
                await db.execute(
                    """SELECT question_id AS question, fact, quote, why_not FROM research_facts
                        WHERE run_id = %s AND page_id = %s ORDER BY place""",
                    key,
                )
            ).fetchall()
        return PageRead(**page, facts=[Fact(**f) for f in facts]) if page else None

    async def text_of(self, run: Run, url: str, days: int) -> Opened | None:
        async with as_tenant(self.pool, run.tenant_id) as db:
            row = await (
                await db.execute(
                    """SELECT url, title, text, published AS date, opened_at, run_id <> %(run)s AS earlier FROM research_pages
                        WHERE url = %(url)s AND (run_id = %(run)s OR opened_at > clock_timestamp() - make_interval(days => %(days)s))
                        ORDER BY run_id <> %(run)s, opened_at DESC LIMIT 1""",
                    {"run": run.id, "url": url, "days": days},
                )
            ).fetchone()
        return Opened(page=Page(url=row["url"], title=row["title"], text=row["text"], date=row["date"]), at=row["opened_at"], earlier=row["earlier"]) if row else None

    async def known(self, run: Run, words: str) -> list[Known]:
        """Full text search in what earlier researches proved. One word is enough to be found, more words come first."""
        async with as_tenant(self.pool, run.tenant_id) as db:
            rows = await (
                await db.execute(
                    """WITH asked AS (SELECT replace(plainto_tsquery('english', %s)::text, ' & ', ' | ')::tsquery AS words),
                            pages AS (SELECT DISTINCT ON (p.url) p.url, p.title, p.opened_at, f.facts FROM research_pages p
                                        JOIN LATERAL (SELECT array_agg(fact ORDER BY place) AS facts FROM research_facts f
                                                       WHERE f.tenant_id = p.tenant_id AND f.run_id = p.run_id AND f.page_id = p.id AND f.why_not = '') f
                                          ON f.facts IS NOT NULL
                                       WHERE p.run_id <> %s ORDER BY p.url, p.opened_at DESC)
                       SELECT url, title, opened_at, facts[1:%s] AS facts FROM pages, asked,
                              to_tsvector('english', title || ' ' || array_to_string(facts, ' ')) AS said
                        WHERE said @@ asked.words ORDER BY ts_rank(said, asked.words) DESC LIMIT %s""",
                    (words, run.id, KNOWN_FACTS, KNOWN),
                )
            ).fetchall()
        return [Known(**row) for row in rows]

    async def facts_before(self, run: Run, url: str) -> list[tuple[Fact, datetime]]:
        async with as_tenant(self.pool, run.tenant_id) as db:
            rows = await (
                await db.execute(
                    """SELECT f.question_id AS question, f.fact, f.quote, p.opened_at FROM research_facts f
                         JOIN (SELECT tenant_id, run_id, id, opened_at FROM research_pages
                                WHERE url = %s AND run_id <> %s ORDER BY opened_at DESC LIMIT 1) p
                           ON p.tenant_id = f.tenant_id AND p.run_id = f.run_id AND p.id = f.page_id
                        WHERE f.why_not = '' ORDER BY f.place""",
                    (url, run.id),
                )
            ).fetchall()
        return [(Fact(question=row["question"], fact=row["fact"], quote=row["quote"]), row["opened_at"]) for row in rows]

    async def texts(self, run: Run, urls: list[str]) -> list[Page]:
        async with as_tenant(self.pool, run.tenant_id) as db:
            rows = await (
                await db.execute(
                    """SELECT DISTINCT ON (url) url, title, text, published AS date FROM research_pages
                        WHERE run_id = %s AND url = ANY(%s) ORDER BY url, read_at""",
                    (run.id, urls),
                )
            ).fetchall()
        return sorted((Page(**row) for row in rows), key=lambda page: urls.index(page.url))

    async def gone(self, run: Run) -> list[tuple[str, str]]:
        async with as_tenant(self.pool, run.tenant_id) as db:
            rows = await (
                await db.execute("SELECT DISTINCT url, unnest(gone) AS said FROM research_pages WHERE run_id = %s ORDER BY url, said", (run.id,))
            ).fetchall()
        return [(row["url"], row["said"]) for row in rows]

    async def save_page(self, run: Run, page: PageRead) -> str:
        """The page and its facts, together or not at all. Returns the address it is a copy of."""
        text = page.text.replace("\0", "")
        async with as_tenant(self.pool, run.tenant_id) as db:
            # One page of a research at a time: two copies that are read together would not see each other
            await db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"pages:{run.id}",))
            before = await (
                await db.execute(
                    "SELECT url, text FROM research_pages WHERE run_id = %s AND url <> %s AND copy_of = '' ORDER BY read_at", (run.id, page.url)
                )
            ).fetchall()
            copy_of = next((old["url"] for old in before if same_text(old["text"], text)), "")
            new = await db.execute(
                """INSERT INTO research_pages (tenant_id, run_id, id, url, title, published, text, copy_of, opened_at, gone)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, coalesce(%s, clock_timestamp()), %s) ON CONFLICT (tenant_id, run_id, id) DO NOTHING""",
                (run.tenant_id, run.id, page.id, page.url, page.title, page.published, text, copy_of, page.opened_at, page.gone),
            )
            if new.rowcount:
                async with db.cursor() as cursor:
                    await cursor.executemany(
                        """INSERT INTO research_facts (tenant_id, run_id, page_id, place, question_id, fact, quote, why_not)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                        [
                            (run.tenant_id, run.id, page.id, n, f.question, f.fact, f.quote.replace("\0", ""), f.why_not)
                            for n, f in enumerate(page.facts, 1)
                        ],
                    )
        return copy_of

    async def proofs(self, run: Run) -> list[Proof]:
        async with as_tenant(self.pool, run.tenant_id) as db:
            rows = await (
                await db.execute(
                    """SELECT f.question_id AS question, f.fact, f.quote, p.url, p.title, p.published, p.copy_of
                         FROM research_facts f
                         JOIN research_pages p ON p.tenant_id = f.tenant_id AND p.run_id = f.run_id AND p.id = f.page_id
                        WHERE f.run_id = %s AND f.why_not = '' ORDER BY p.read_at, p.id, f.place""",
                    (run.id,),
                )
            ).fetchall()
        return [Proof(**row) for row in rows]
