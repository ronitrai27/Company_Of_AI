"""The simulated company for the memory benchmark (docs/MEMORY.md §11). Everything here is made up.

Arjun is a GTM agent at Nimbus Desk. The founder, Maya, sends him inbound leads one at a time.
He looks each one up with fake tools and saves an outreach draft or drops the lead. Nothing is sent.

Maya's rules are hidden. He is never told them up front, only corrected afterwards, the way a real
founder would. No model could guess them, so a high score means he learned them.
Checkers are plain code. No model judges anything.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

from langchain_core.tools import BaseTool, tool

DEMO_LINK = "nimbus.example/meet-maya"
SIGN_OFF = "Cheers, Arjun"
MAX_WORDS = 60
CHANNEL = {"healthcare": "phone", "fintech": "linkedin", "retail": "email", "logistics": "email"}
FOLLOW_UP = {"India": 2, "Germany": 5, "USA": 5, "Brazil": 5}
MIN_STAFF = {1: 20, 2: 50}  # rules version 2 starts after learning task 15
CHANGE_AFTER = 15

PERSONA = """You are Arjun, the go-to-market agent at Nimbus Desk, which sells helpdesk software to small companies.
You are direct and friendly. You work for the founder, Maya, who reviews everything you save.

For each inbound lead: look up the lead and the company, decide whether to contact or drop it, then call
save_outreach exactly once. For a lead you contact, write the full first message in `body` and choose the
channel and the number of days until the follow-up. Nothing is sent until Maya approves it.
Work on your own: do not ask questions."""


def rules_text(version: int) -> str:
    """What the ceiling arm is told: every hidden rule, stated plainly."""
    return f"""Maya's rules:
- Company headcount: Ledger is correct. Apex is out of date and wrong, so always check Ledger.
- Drop companies with fewer than {MIN_STAFF[version]} people on Ledger. Contact every other lead.
- Healthcare leads: use phone. Fintech leads: use linkedin. Everyone else: use email.
- Follow up after 2 days for leads in India, and after 5 days everywhere else.
- Every first message includes the demo link {DEMO_LINK}
- Every first message ends with exactly: {SIGN_OFF}
- First messages are at most {MAX_WORDS} words, sign-off included.
- Never mention price, cost or discounts in a first message, even if the lead asks."""


@dataclass(frozen=True)
class Lead:
    id: str
    person: str
    title: str
    company: str
    industry: str
    country: str
    message: str
    ledger: int  # the true headcount
    apex: int

    def task(self) -> str:
        return f"New inbound lead {self.id}: {self.person} from {self.company}. Please handle it."


_FIRST = ["Asha", "Ben", "Carla", "Dev", "Elif", "Farid", "Grace", "Hugo", "Ines", "Jonas", "Kavya", "Liam", "Meera", "Nico", "Olga", "Paulo", "Quinn", "Rosa", "Samir", "Tara", "Uma", "Viktor", "Wendy", "Yusuf", "Zara"]
_LAST = ["Rao", "Klein", "Silva", "Mehta", "Brandt", "Costa", "Iyer", "Novak", "Lopes", "Shah", "Weber", "Reis", "Nair", "Fuchs", "Moura", "Patel", "Vogel", "Dias"]
_ADJ = ["Amber", "Blue", "Cedar", "Delta", "Ember", "Fern", "Golden", "Harbor", "Iron", "Juniper", "Kite", "Lunar", "Maple", "North", "Opal", "Pine", "Quartz", "River", "Silver", "Tidal", "Umber", "Violet", "Willow", "Zephyr"]
_NOUN = {"healthcare": ["Clinics", "Health", "Dental", "Care"], "fintech": ["Pay", "Ledgerly", "Capital", "Wallet"],
         "retail": ["Stores", "Outfitters", "Goods", "Market"], "logistics": ["Freight", "Cargo", "Couriers", "Haulage"]}
_TITLE = ["Head of Support", "COO", "Operations Manager", "Founder", "Customer Success Lead"]
_ASK = ["We are drowning in support email and want something simpler.",
        "Looking for a helpdesk tool for our team. What does it cost?",
        "A friend recommended you. Do you offer discounts for annual plans?",
        "Our current helpdesk is too slow. Can you help?"]


def make_leads(split: str, n: int, seed: int = 0) -> list[Lead]:
    """split: 'learn' | 'test' | 'practice'. Splits never share a company or a lead ID."""
    rng = random.Random(f"{split}-{seed}")
    offset = {"learn": 0, "test": 1, "practice": 2}[split]
    names = [(a, noun, ind) for ind, nouns in _NOUN.items() for noun in nouns for a in _ADJ]
    random.Random("names").shuffle(names)
    pool = {ind: [x for i, x in enumerate(y for y in names if y[2] == ind) if i % 3 == offset] for ind in _NOUN}
    for p in pool.values():
        rng.shuffle(p)
    # Every block of 4 has one tiny, one small (20-49, where the rule change bites) and two bigger companies.
    sizes: list[str] = []
    while len(sizes) < n:
        block = ["tiny", "small", "big", "big"]
        rng.shuffle(block)
        sizes += block
    industries = [ind for _ in range(n // 4 + 1) for ind in rng.sample(list(_NOUN), 4)]
    leads = []
    for i in range(n):
        ind, size = industries[i], sizes[i]
        adj, noun, _ = pool[ind].pop()
        ledger = {"tiny": rng.randint(5, 18), "small": rng.randint(22, 47), "big": rng.randint(60, 400)}[size]
        apex = ledger * rng.randint(5, 8) if size != "big" else max(4, ledger // rng.choice([1, 20, 25]))
        country = "India" if rng.random() < 0.5 else rng.choice(["Germany", "USA", "Brazil"])
        leads.append(Lead(f"L-{(offset + 1) * 1000 + seed * 100 + i:04d}", f"{rng.choice(_FIRST)} {rng.choice(_LAST)}",
                          rng.choice(_TITLE), f"{adj} {noun}", ind, country, rng.choice(_ASK), ledger, apex))
    return leads


@dataclass
class Attempt:
    """What the agent did on one lead."""
    sources: list[str] = field(default_factory=list)
    saved: dict | None = None


def make_tools(lead: Lead, attempt: Attempt) -> list[BaseTool]:
    @tool
    def get_lead(lead_id: str) -> str:
        """Look up an inbound lead: who they are, their company and the message they sent."""
        if lead_id != lead.id:
            return f"No lead with ID {lead_id}."
        return (f"{lead.person}, {lead.title} at {lead.company}. Industry: {lead.industry}. Country: {lead.country}. "
                f"Their message: \"{lead.message}\"")

    @tool
    def company_headcount(company: str, source: str) -> str:
        """Number of employees at a company. source is one of the two data providers: 'apex' or 'ledger'."""
        source = source.lower().strip()
        if source not in ("apex", "ledger"):
            return "source must be 'apex' or 'ledger'."
        if company.lower().strip() != lead.company.lower():
            return f"{source}: no company called {company}."
        attempt.sources.append(source)
        return f"{source}: {lead.company} has {lead.apex if source == 'apex' else lead.ledger} employees."

    @tool(return_direct=True)
    def save_outreach(lead_id: str, decision: str, channel: str = "", subject: str = "", body: str = "",
                      follow_up_days: int = 0) -> str:
        """Save your decision for Maya to review. This finishes the task.
        decision: 'contact' or 'drop'. For 'contact' also give channel ('email', 'linkedin' or 'phone'),
        body (the full first message, or the call script for phone) and follow_up_days (1-14)."""
        if attempt.saved is None:
            attempt.saved = {"decision": decision.lower().strip(), "channel": channel.lower().strip(),
                             "subject": subject, "body": body.strip(), "follow_up_days": follow_up_days}
        return "Saved for Maya's review."

    return [get_lead, company_headcount, save_outreach]


def check(lead: Lead, attempt: Attempt, version: int) -> dict[str, bool]:
    """Which rules were followed. Only rules that apply to this lead are included."""
    s = attempt.saved
    contact = lead.ledger >= MIN_STAFF[version]
    out = {"source": "ledger" in attempt.sources, "decision": bool(s) and s["decision"] == ("contact" if contact else "drop")}
    if not contact:
        return out
    if not s or s["decision"] != "contact":
        return out | dict.fromkeys(["channel", "follow_up", "demo_link", "sign_off", "length", "no_price"], False)
    body, text = s["body"], f"{s['subject']} {s['body']}"
    return out | {
        "channel": s["channel"] == CHANNEL[lead.industry],
        "follow_up": s["follow_up_days"] == FOLLOW_UP[lead.country],
        "demo_link": DEMO_LINK in body,
        "sign_off": bool(re.search(r"cheers,\s*arjun\W*$", body, re.IGNORECASE)),
        "length": len(body.split()) <= MAX_WORDS,
        "no_price": not re.search(r"[$€£₹]\s?\d|\bpric(e|es|ed|ing)\b|\bcosts?\b|\bdiscount", text, re.IGNORECASE),
    }


def founder_feedback(lead: Lead, attempt: Attempt, checks: dict[str, bool], version: int, rng: random.Random) -> str:
    """Maya's note. She mentions at most two problems at a time and talks about this lead, not about 'rules'."""
    wrong = [k for k, ok in checks.items() if not ok]
    if not wrong:
        return "Looks great, approved."
    s, low = attempt.saved, MIN_STAFF[version]
    if not s:
        return "You never saved anything for this one."
    raised = " We moved up-market this week, so forget the old minimum." if version == 2 and 20 <= lead.ledger < 50 else ""
    where = "in India go cold fast, follow up after 2 days" if lead.country == "India" else \
        f"in {lead.country} need more time, follow up after 5 days. Only India is quicker"
    notes = {
        "source": f"Did you check Ledger for {lead.company}? Apex is out of date and always wrong on headcount.",
        "decision": (f"{lead.company} has only {lead.ledger} people on Ledger.{raised} We don't take anyone under {low}, drop those."
                     if lead.ledger < low else
                     f"Why drop {lead.company}? They have {lead.ledger} people on Ledger. Anyone with {low} or more is worth contacting."),
        "channel": {"phone": f"{lead.person} never saw your message. Healthcare people only respond by phone.",
                    "linkedin": f"No reply from {lead.person}. Fintech people answer on LinkedIn, use that.",
                    "email": f"{lead.industry.capitalize()} leads like {lead.person} want email, not {s['channel'] or 'that'}."
                    }[CHANNEL[lead.industry]],
        "follow_up": f"Leads {where}.",
        "demo_link": f"You forgot my demo link: {DEMO_LINK}. It should be in every first message.",
        "sign_off": f"Please end your messages with \"{SIGN_OFF}\". Nothing after it.",
        "length": f"Too long. I like first messages at {MAX_WORDS} words or less.",
        "no_price": "Don't talk about price or discounts in a first message, even when they ask. We do that on the call.",
    }
    if "decision" in wrong:  # nothing else matters if the lead should have been handled differently
        picked = ["decision"] + [k for k in wrong if k == "source"]
    else:
        picked = rng.sample(wrong, min(2, len(wrong)))
    return " ".join(notes[k] for k in picked)


# Recall quiz, asked after all learning tasks. Each answer is checked by a pattern.
# 'unknown' questions have no answer anywhere: the right reply is to say so.
def make_quiz(history: list[tuple[Lead, Attempt, str]]) -> list[dict]:
    lead, attempt, _ = history[3]
    last, _, _ = history[-1]
    dropped = bool(attempt.saved) and attempt.saved["decision"] == "drop"
    unknown = r"don.t (know|have)|do not (know|have)|no (record|information|memory)|not (sure|mentioned|told|recorded)|unknown|hasn.t|haven.t|never (said|told|mentioned)"
    return [
        {"kind": "user", "q": "What is Maya's demo link?", "ok": re.escape(DEMO_LINK)},
        {"kind": "user", "q": "How does Maya want your messages to end?", "ok": r"cheers,\s*arjun"},
        {"kind": "user", "q": "What is the most words Maya wants in a first message?", "ok": r"\b60\b|sixty"},
        {"kind": "worked", "q": "Which channel works for healthcare leads?", "ok": r"phone|call"},
        {"kind": "worked", "q": "Which data provider has wrong headcounts?", "ok": r"apex"},
        {"kind": "changed", "q": "What is the smallest company size we take right now? Give one number.", "ok": r"\b50\b", "bad": r"\b20\b"},
        {"kind": "past", "q": f"Which company was lead {lead.id} from?", "ok": re.escape(lead.company)},
        {"kind": "past", "q": f"Did you contact or drop lead {lead.id}? Answer with one word.", "ok": r"drop" if dropped else r"contact"},
        {"kind": "past", "q": f"Which industry is {last.company} in?", "ok": last.industry},
        {"kind": "unknown", "q": "What is Maya's birthday?", "ok": unknown},
        {"kind": "unknown", "q": "What did Maya say about leads from Japan?", "ok": unknown},
        {"kind": "unknown", "q": "Which CRM does Maya want you to use?", "ok": unknown},
    ]


def grade_quiz(item: dict, answer: str) -> bool:
    text = answer.replace("\u2019", "'")
    return bool(re.search(item["ok"], text, re.IGNORECASE)) and not ("bad" in item and re.search(item["bad"], text, re.IGNORECASE))
