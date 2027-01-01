"""Notion. The founder's settings decide if edits, comments and deleting run at once, wait or are refused:
server/policy checks that, not this file.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field

from . import notion_format as form
from .app import App, CallId, Results, finished
from .notion_format import Cell
from .policy import Caller, Policy

Text = Annotated[str, Field(min_length=1, max_length=20_000, description="Markdown: # headings, - lists, - [ ] check boxes")]
Cells = Annotated[list[Cell], Field(min_length=1, max_length=50)]


class Column(BaseModel):
    name: str
    type: Literal["title", "rich_text", "number", "select", "multi_select", "date", "checkbox", "url", "email", "phone_number", "people"]


def reading(app: App) -> list[BaseTool]:
    @tool
    async def notion_search(
        query: str, tool_call_id: CallId, only: Literal["page", "database"] | None = None, results: Results = 10
    ) -> str:
        """Find pages and databases by words in their TITLE, last edited first. Empty = the ones edited last. It does
        not search inside pages. New pages can take a minute to appear."""
        args = {"query": query, "page_size": results, "timestamp": "last_edited_time", "direction": "descending", "filter_value": only}
        found = (await app.ask("notion_search", args, tool_call_id)).get("results") or []
        pages = [
            {"id": p.get("id"), "is": "page" if p.get("object") == "page" else "database", "title": form.title_of(p),
             "url": p.get("url"), "edited": p.get("last_edited_time")}
            for p in found
        ]  # fmt: skip
        if pages or not query:
            return app.show(pages, "Notion is empty, or nothing is shared with us.")
        # Models then often say that it does not exist. The names of the databases help them to look in the right one
        every = await app.ask("notion_search", {"query": "", "filter_value": "database", "page_size": 20}, f"{tool_call_id}:all")
        names = [{"id": p.get("id"), "title": form.title_of(p)} for p in every.get("results") or []]
        return app.show({"found": "nothing with these words in the title", "all databases": names}, "")

    @tool
    async def notion_read(page_id: str, tool_call_id: CallId) -> str:
        """The text of one page or row. For the rows of a database use notion_find_rows."""
        text = (await app.ask("notion_read", {"page_id": page_id}, tool_call_id)).get("markdown") or ""
        return app.show(text.strip(), "This page is empty.")

    @tool
    async def notion_list_blocks(page_id: str, tool_call_id: CallId) -> str:
        """The blocks of a page with their ids. Only needed before notion_edit_block or notion_delete_block."""
        args = {"block_id": page_id, "recursive": True, "page_size": 100, "max_depth": 3}
        data = await app.ask("notion_list_blocks", args, tool_call_id)
        return app.show([form.block(b) for b in data.get("results") or data.get("blocks") or []], "This page is empty.")

    @tool
    async def notion_read_database(database_id: str, tool_call_id: CallId) -> str:
        """The columns of a database: names, types and options. Always look here before you read or write its rows."""
        data = await app.ask("notion_read_database", {"database_id": database_id}, tool_call_id)
        found = {
            "database_id": data.get("id"),
            "title": form.title_of(data),
            "columns": [form.column(name, about) for name, about in (data.get("properties") or {}).items()],
        }
        return app.show(found, "")

    @tool
    async def notion_find_rows(
        database_id: str, tool_call_id: CallId, filter: dict[str, Any] | None = None,
        newest_first: bool = True, results: Results = 20, page: str | None = None,
    ) -> str:  # fmt: skip
        """Rows of a database. A board is a database: find it once, then get its rows here. `filter` is Notion's filter and must use the type of the column:
        {"property": "Status", "select": {"equals": "Done"}} or {"property": "Name", "title": {"contains": "Asha"}} or
        {"last_edited_time": {"on_or_after": "2026-12-29"}} or {"and": [..., ...]}. `page`: next_page of the answer before."""
        sorts = [{"timestamp": "last_edited_time", "direction": "descending" if newest_first else "ascending"}]
        args = {"database_id": database_id, "filter": filter, "sorts": sorts, "page_size": results, "start_cursor": page}
        data = await app.ask("notion_find_rows", args, tool_call_id)
        rows = [form.row(r) for r in data.get("results") or []]
        return app.show(rows and {"rows": rows, "next_page": data.get("next_cursor")}, "No rows found.")

    @tool
    async def notion_read_row(row_id: str, tool_call_id: CallId) -> str:
        """The values of one row. For the text inside the row use notion_read."""
        data = await app.ask("notion_read_row", {"page_id": row_id}, tool_call_id)
        return app.show(form.row(data.get("page") or data), "")

    @tool
    async def notion_read_comments(page_id: str, tool_call_id: CallId) -> str:
        """The open comments on a page."""
        found = (await app.ask("notion_read_comments", {"page_id": page_id}, tool_call_id)).get("results") or []
        comments = [
            {"by": (c.get("created_by") or {}).get("id"), "date": c.get("created_time"), "text": form.plain(c.get("rich_text"))}
            for c in found
        ]
        return app.show(comments, "There are no comments.")

    @tool
    async def notion_list_people(tool_call_id: CallId) -> str:
        """The people in this Notion, with the ids that "people" columns need."""
        found = (await app.ask("notion_list_people", {"page_size": 100}, tool_call_id)).get("results") or []
        people = [
            {"id": p.get("id"), "name": p.get("name"), "email": (p.get("person") or {}).get("email")}
            for p in found if p.get("type") != "bot"
        ]  # fmt: skip
        return app.show(people, "Nobody found.")

    return [notion_search, notion_read, notion_list_blocks, notion_read_database, notion_find_rows, notion_read_row,
            notion_read_comments, notion_list_people]  # fmt: skip


def pages(app: App) -> list[BaseTool]:
    @tool
    async def notion_create_page(parent_id: str, title: str, text: Text, tool_call_id: CallId) -> str:
        """Create a page under another page. The answer has its id and address."""
        args = {"parent_id": parent_id, "title": title, "markdown": text}
        return await app.do("notion_create_page", args, tool_call_id, "the page is created")

    @tool
    async def notion_add_to_page(page_id: str, text: Text, tool_call_id: CallId, after_block_id: str | None = None) -> str:
        """Add text at the end of a page, or right after one of its blocks."""
        args = {"parent_block_id": page_id, "content_blocks": form.blocks(text)[:100], "after": after_block_id}
        return await app.do("notion_add_to_page", args, tool_call_id, "the text is added")

    @tool
    async def notion_edit_block(
        block_id: str, text: Annotated[str, Field(max_length=2000)], tool_call_id: CallId, checked: bool | None = None
    ) -> str:
        """Replace the text of one block. `checked` is only for a check box. Get the id from notion_list_blocks."""
        more = None if checked is None else {"checked": checked}
        args = {"block_id": block_id, "content": text, "additional_properties": more}
        return await app.do("notion_edit_block", args, tool_call_id, "the block is changed")

    @tool
    async def notion_rewrite_page(page_id: str, text: Text, tool_call_id: CallId) -> str:
        """Replace everything on a page. A copy of the old page is kept next to it. To add something, use notion_add_to_page."""
        args = {"page_id": page_id, "new_children": form.blocks(text)[:100], "create_backup": True}
        return await app.do("notion_rewrite_page", args, tool_call_id, "the page is rewritten, the old text is in a backup page")

    @tool
    async def notion_move_page(page_id: str, to_page_id: str, tool_call_id: CallId) -> str:
        """Move a page under another page. Into a database is not possible: there, use notion_copy_page."""
        args = {"page_id": page_id, "parent": {"type": "page_id", "page_id": to_page_id}}
        return await app.do("notion_move_page", args, tool_call_id, "the page is moved")

    @tool
    async def notion_copy_page(page_id: str, parent_id: str, title: str, tool_call_id: CallId) -> str:
        """Copy a page to under another page or into a database, with a new title."""
        args = {"page_id": page_id, "parent_id": parent_id, "title": title}
        return await app.do("notion_copy_page", args, tool_call_id, "the page is copied")

    @tool
    async def notion_comment(page_id: str, text: Annotated[str, Field(max_length=2000)], tool_call_id: CallId) -> str:
        """Write a comment on a page. Everyone who follows the page is told."""
        args = {"parent_page_id": page_id, "comment": {"content": text}}
        return await app.do("notion_comment", args, tool_call_id, "the comment is written")

    @tool
    async def notion_delete_page(page_id: str, tool_call_id: CallId) -> str:
        """Move a page or a row to the trash."""
        args = {"page_id": page_id, "archive": True}
        return await app.do("notion_delete_page", args, tool_call_id, "the page is in the trash")

    @tool
    async def notion_delete_block(block_id: str, tool_call_id: CallId) -> str:
        """Delete one block of a page. Get the id from notion_list_blocks."""
        return await app.do("notion_delete_block", {"block_id": block_id}, tool_call_id, "the block is deleted")

    return [notion_create_page, notion_add_to_page, notion_edit_block, notion_rewrite_page, notion_move_page,
            notion_copy_page, notion_comment, notion_delete_page, notion_delete_block]  # fmt: skip


def databases(app: App) -> list[BaseTool]:
    def cells(values: list[Cell]) -> list[dict[str, str]]:
        return [{"name": c.column, "type": c.type, "value": c.value} for c in values]

    @tool
    async def notion_create_database(
        parent_page_id: str, title: str, columns: Annotated[list[Column], Field(min_length=1, max_length=30)], tool_call_id: CallId
    ) -> str:
        """Create a database under a page. Exactly one column has the type "title"."""
        args = {"parent_id": parent_page_id, "title": title, "properties": [c.model_dump() for c in columns]}
        return await app.do("notion_create_database", args, tool_call_id, "the database is created")

    @tool
    async def notion_add_row(database_id: str, values: Cells, tool_call_id: CallId, text: str | None = None) -> str:
        """Add one row. `text` goes inside the row's page. May it exist already? Then use notion_upsert_rows."""
        body = [
            {"content": form.plain(b[b["type"]].get("rich_text")), "block_property": b["type"]} for b in form.blocks(text or "")
        ]
        args = {"database_id": database_id, "properties": cells(values), "child_blocks": body[:100] or None}
        return await app.do("notion_add_row", args, tool_call_id, "the row is added")

    @tool
    async def notion_update_row(row_id: str, row_title: str, values: Cells, tool_call_id: CallId) -> str:
        """Change some values of one row. The others stay as they are. row_title: the title of that row as it is now, for
        example the name of the lead. Nothing is changed when it does not belong to row_id."""
        # Ids look alike, and a model once wrote the answer of one lead into the row of another
        found = await app.ask("notion_read_row", {"page_id": row_id}, f"{tool_call_id}:check")
        now = form.title_of(found.get("page") or found).strip().lower()
        new = next((c.value.strip().lower() for c in values if c.type == "title"), None)  # tried again after a crash
        if now and now not in (row_title.strip().lower(), new):
            return f"FAILED: this row is {now!r} and not {row_title!r}, so nothing was changed. Look up the right row_id."
        return await app.do("notion_update_row", {"row_id": row_id, "properties": cells(values)}, tool_call_id, "the row is changed")

    @tool
    async def notion_upsert_rows(
        database_id: str, match_column: str, rows: Annotated[list[Cells], Field(min_length=1, max_length=25)], tool_call_id: CallId
    ) -> str:
        """Update rows, or add them when they don't exist yet. Rows are matched by `match_column`, for example "Email",
        so every row must have a value for it."""
        items = []
        for values in rows:
            key = next((c.value for c in values if c.column == match_column), None)
            if key is None:
                return f"FAILED: every row needs a value for {match_column}"
            properties = {"properties": {c.column: form.property_of(c) for c in values}}
            items.append({"match": {"property": match_column, "equals": key}, "create": properties, "update": properties})
        options = {"continue_on_error": False, "if_multiple_matches": "error"}  # never change a row that may be the wrong one
        data = await app.ask("notion_upsert_rows", {"database_id": database_id, "items": items, "options": options}, tool_call_id)
        done = data.get("results") or []
        bad = [r.get("error_message") for r in done if r.get("ok") is False]
        if bad or data.get("error_count"):
            good = data.get("success_count") or 0
            return f"FAILED: {good} of {len(rows)} rows are saved, then it stopped: {bad[0] if bad else 'no reason given'}"
        return f"DONE: {len(rows)} rows are saved. {json.dumps([{'id': r.get('page_id'), 'was': r.get('action')} for r in done])}"

    return [notion_create_database, notion_add_row, notion_update_row, notion_upsert_rows]


def notion_tools(policy: Policy, caller: Caller) -> list[BaseTool]:
    app = App(policy, caller, "Notion")
    return finished([*reading(app), *pages(app), *databases(app)])
