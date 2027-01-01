"""Between Notion's large nested format and short text a model can read and write."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field

LONGEST = 2_000  # characters Notion takes in one piece of text
Kind = Literal["title", "rich_text", "number", "select", "multi_select", "status", "date", "checkbox", "url", "email",
               "phone_number", "people", "relation"]  # fmt: skip


class Cell(BaseModel):
    """One value of a row."""

    column: str = Field(description="The exact name of the column, from notion_read_database")
    type: Kind = Field(description="The type of that column, from notion_read_database")
    value: str = Field(description='As text: "42", "True", "2026-12-31". Several options or ids: "a,b"')


def plain(parts: Any) -> str:
    return "".join(p.get("plain_text") or (p.get("text") or {}).get("content", "") for p in parts or [] if isinstance(p, dict))


def title_of(thing: dict[str, Any]) -> str:
    """Of a page, a row or a database. In a page it sits in whichever property has the type "title"."""
    title = thing.get("title")
    if isinstance(title, (str, list)):
        return title if isinstance(title, str) else plain(title)
    for value in (thing.get("properties") or {}).values():
        if isinstance(value, dict) and value.get("type") == "title":
            return plain(value.get("title"))
    return ""


def value_of(cell: Any) -> Any:
    """{"type": "select", "select": {"name": "Done"}} becomes "Done"."""
    if not isinstance(cell, dict) or "type" not in cell:
        return cell
    inside = cell.get(cell["type"])
    if isinstance(inside, list):
        if cell["type"] in ("title", "rich_text"):
            return plain(inside)
        return [i.get("name") or i.get("id") if isinstance(i, dict) else i for i in inside]
    if isinstance(inside, dict):
        if cell["type"] in ("formula", "rollup"):
            return value_of(inside)
        if cell["type"] == "date":
            return inside["start"] + (f" to {inside['end']}" if inside.get("end") else "")
        return inside.get("name") or inside.get("id") or inside.get("number")
    return inside


def row(page: dict[str, Any]) -> dict[str, Any]:
    cells = {name: value_of(cell) for name, cell in (page.get("properties") or {}).items()}
    filled = {name: value for name, value in cells.items() if value not in (None, "", [])}
    return {"row_id": page.get("id"), "url": page.get("url"), "edited": page.get("last_edited_time"), "values": filled}


def column(name: str, about: dict[str, Any]) -> dict[str, Any]:
    kind = about.get("type", "")
    options = [o.get("name") for o in (about.get(kind) or {}).get("options") or []]
    return {"column": name, "type": kind} | ({"options": options} if options else {})


def property_of(cell: Cell) -> dict[str, Any]:
    """The other way round, for the one tool that wants Notion's own format."""
    many = [part.strip() for part in cell.value.split(",") if part.strip()]
    if cell.type in ("title", "rich_text"):
        return {cell.type: rich(cell.value)}
    if cell.type in ("select", "status"):
        return {cell.type: {"name": cell.value}}
    if cell.type == "multi_select":
        return {"multi_select": [{"name": name} for name in many]}
    if cell.type in ("people", "relation"):
        return {cell.type: [{"id": id} for id in many]}
    if cell.type == "number":
        return {"number": float(cell.value)}
    if cell.type == "checkbox":
        return {"checkbox": cell.value.lower() == "true"}
    if cell.type == "date":
        return {"date": {"start": cell.value}}
    return {cell.type: cell.value}


def rich(text: str) -> list[dict[str, Any]]:
    pieces = [text[i : i + LONGEST] for i in range(0, len(text), LONGEST)] or [""]
    return [{"type": "text", "text": {"content": piece}} for piece in pieces]


STARTS = [  # how a line of Markdown starts -> which block it becomes
    (r"### ", "heading_3"),
    (r"## ", "heading_2"),
    (r"# ", "heading_1"),
    (r"[-*] \[[ xX]\] ", "to_do"),
    (r"[-*] ", "bulleted_list_item"),
    (r"\d+[.)] ", "numbered_list_item"),
    (r"> ", "quote"),
]


def blocks(markdown: str) -> list[dict[str, Any]]:
    """Headings, lists, check boxes, quotes and lines. Anything else is a paragraph."""
    found = []
    for line in (line.strip() for line in markdown.splitlines() if line.strip()):
        if line == "---":
            found.append({"object": "block", "type": "divider", "divider": {}})
            continue
        start, kind = next(((m, kind) for start, kind in STARTS if (m := re.match(start, line))), (None, "paragraph"))
        inside: dict[str, Any] = {"rich_text": rich(line[start.end() :] if start else line)}
        if kind == "to_do" and start:
            inside["checked"] = "x" in start[0].lower()
        found.append({"object": "block", "type": kind, kind: inside})
    return found


def block(b: dict[str, Any]) -> dict[str, Any]:
    kind = b.get("type", "")
    inside = b.get(kind) or {}
    found = {"block_id": b.get("id"), "type": kind, "text": plain(inside.get("rich_text")) or inside.get("title") or ""}
    children = [block(child) for child in b.get("children") or []]
    return found | ({"checked": inside["checked"]} if "checked" in inside else {}) | ({"children": children} if children else {})
