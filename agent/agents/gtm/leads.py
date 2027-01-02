"""The list of leads, and what code does with it: no model decides what is a double or what has no contact.

A model gives leads to `save_leads` after each round of searching. Here they are joined with the ones saved before in the
same run, doubles are merged, each gets its status, and the whole list is written as CSV.
"""

from __future__ import annotations

import csv
import io
import re
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

SAVE_LEADS = "save_leads"
MOST_LEADS = 300
# One of these as a website is not the business's own, so two businesses may share it
SHARED_SITES = ("facebook.com", "instagram.com", "linkedin.com", "google.com", "justdial.com", "reddit.com", "x.com", "linktr.ee")

READY, NO_CONTACT, LEFT_OUT = "ready", "no contact yet", "left out"


class Lead(BaseModel):
    name: str = Field(min_length=1, max_length=200, description="The company or business")
    person: str = Field("", max_length=120, description="Who to write to, when known")
    role: str = Field("", max_length=120)
    email: str = Field("", max_length=200, description="Only one a tool returned")
    phone: str = Field("", max_length=60, description="Only one a tool returned")
    website: str = Field("", max_length=400)
    city: str = Field("", max_length=120)
    why: str = Field("", max_length=400, description="Why write to them now, or why they are left out")
    source: str = Field("", max_length=600, description="Where you found it: an address, or the app")
    fit: Literal["yes", "maybe", "no"] = Field("maybe", description="no: not a lead, say why")

    def status(self) -> str:
        if self.fit == "no":
            return LEFT_OUT
        return READY if self.email or self.phone else NO_CONTACT


class Save(BaseModel):
    title: str = Field(min_length=2, max_length=80, description="What the list is, such as Dentists in Pune. Keep it the same")
    leads: list[Lead] = Field(min_length=1, max_length=50)


def plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


def keys(lead: Lead) -> list[tuple[str, ...]]:
    """Two leads with one of these in common are the same one. A phone or a website can be shared by two people, so the
    person belongs to those."""
    person, digits = plain(lead.person), re.sub(r"\D", "", lead.phone)
    parts = urlsplit(lead.website if "//" in lead.website else f"//{lead.website}")
    host, path = (parts.hostname or "").removeprefix("www."), parts.path.rstrip("/").lower()
    site = f"{host}{path}" if any(host == s or host.endswith(f".{s}") for s in SHARED_SITES) else host
    found = [("name", plain(lead.name), plain(lead.city), person)]
    if lead.email:
        found.append(("email", lead.email.strip().lower()))
    if len(digits) >= 7:
        found.append(("phone", digits[-10:], person))
    if site:
        found.append(("site", site, person))
    return found


def merged(batches: list[list[Lead]]) -> tuple[list[Lead], int]:
    """All leads of all batches, each once, and how many doubles there were. What is said later counts, but an empty
    field never replaces a filled one. The same batch twice changes nothing."""
    leads: list[Lead] = []
    at: dict[tuple[str, ...], int] = {}
    seen: set[str] = set()
    doubles = 0
    for lead in (lead for batch in batches for lead in batch):
        said = lead.model_dump_json()
        if said in seen:
            continue
        seen.add(said)
        n = next((at[key] for key in keys(lead) if key in at), None)
        if n is None:
            n = len(leads)
            leads.append(lead)
        else:
            doubles += 1
            leads[n] = leads[n].model_copy(update={k: v for k, v in lead.model_dump().items() if v})
        for key in keys(leads[n]) + keys(lead):
            at[key] = n
    return leads[:MOST_LEADS], doubles


def cell(text: str) -> str:
    """The list opens in Excel, which runs a cell that starts like a formula. The text comes from websites."""
    text = " ".join(text.split())
    if not text.startswith(("=", "+", "-", "@")):
        return text
    return f"\t{text}" if re.fullmatch(r"[+\d\s().-]+", text) else f"'{text}"  # a phone number stays as it is


def table(leads: list[Lead]) -> str:
    """CSV with the ready ones first. It starts with the mark that tells Excel it is UTF-8."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(["Status", "Company", "Person", "Role", "Email", "Phone", "Website", "City", "Why", "Source"])
    for lead in sorted(leads, key=lambda lead: [READY, NO_CONTACT, LEFT_OUT].index(lead.status())):
        values = [lead.name, lead.person, lead.role, lead.email, lead.phone, lead.website, lead.city, lead.why, lead.source]
        writer.writerow([lead.status(), *map(cell, values)])
    return "\ufeff" + out.getvalue()


def told(name: str, leads: list[Lead], doubles: int) -> str:
    """What the model reads after saving."""
    of = {status: [lead for lead in leads if lead.status() == status] for status in (READY, NO_CONTACT, LEFT_OUT)}
    said = (
        f"DONE: saved as {name} in the Vault. The whole list now: {len(of[READY])} ready, {len(of[NO_CONTACT])} without "
        f"email or phone, {len(of[LEFT_OUT])} left out. {doubles} doubles were merged."
    )
    if of[NO_CONTACT]:
        said += "\nStill without email or phone: " + ", ".join(lead.name for lead in of[NO_CONTACT][:30])
    return said
