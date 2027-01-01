"""Google Docs. The founder's settings decide if edits and deleting run at once, wait or are refused:
server/policy checks that, not this file.

Google counts places in characters, and every change moves them. `googledocs_outline` says where everything is now.
"""

from __future__ import annotations

from typing import Annotated, Any

from langchain_core.tools import BaseTool, tool
from pydantic import Field

from .app import App, CallId, Results, finished
from .policy import Caller, Policy

Text = Annotated[
    str, Field(min_length=1, max_length=30_000, description="Markdown: # headings, - lists, **bold**, tables. No pictures")
]
Row = Annotated[list[str], Field(min_length=1, max_length=20)]
FILE = "id,name,createdTime,modifiedTime,webViewLink,shared,owners(displayName,emailAddress),lastModifyingUser(displayName,emailAddress)"


def words_of(paragraph: dict[str, Any]) -> str:
    return "".join((e.get("textRun") or {}).get("content", "") for e in paragraph.get("elements") or [])


def words_in(content: list[dict[str, Any]]) -> str:
    return "".join(words_of(c["paragraph"]) for c in content if "paragraph" in c).strip()


def parts_of(content: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Google's nested form of one tab, as a short list: every paragraph and table with its place."""
    parts: list[dict[str, Any]] = []
    for item in content:
        place = {"start": item.get("startIndex", 0), "end": item.get("endIndex")}
        if "table" in item:
            rows = item["table"].get("tableRows") or []
            cells = [[words_in(cell.get("content") or [])[:40] for cell in row.get("tableCells") or []] for row in rows]
            parts.append({"table_start": place["start"], "end": place["end"], "rows": cells})
        elif text := words_of(item.get("paragraph") or {}).strip():
            style = item["paragraph"].get("paragraphStyle", {}).get("namedStyleType", "")
            parts.append(place | ({"style": style} if style not in ("", "NORMAL_TEXT") else {}) | {"text": text[:80]})
    return parts


def words_at(part: dict[str, Any]) -> str:
    return part.get("text") or "\n".join(" | ".join(row) for row in part.get("rows") or [])


def every_tab(tabs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [t for tab in tabs for t in (tab, *every_tab(tab.get("childTabs") or []))]


def outline_of(document: dict[str, Any]) -> list[dict[str, Any]]:
    tabs = []
    for tab in every_tab(document.get("tabs") or []):
        about, body = tab.get("tabProperties") or {}, (tab.get("documentTab") or {}).get("body") or {}
        tabs.append({"tab_id": about.get("tabId"), "tab": about.get("title"), "parts": parts_of(body.get("content") or [])})
    return tabs


def cell(table_start: int, row: int, tab_id: str | None, column: int = 0) -> dict[str, Any]:
    start = {"index": table_start} | ({"tabId": tab_id} if tab_id else {})
    return {"tableStartLocation": start, "rowIndex": row, "columnIndex": column}


def reading(app: App) -> list[BaseTool]:
    @tool
    async def googledocs_search(
        query: str, tool_call_id: CallId, changed_after: str | None = None, shared_with_me: bool | None = None,
        results: Results = 10, page: str | None = None,
    ) -> str:  # fmt: skip
        """Find documents by words in their title or text, last changed first. Empty = the ones changed last.
        `changed_after`: like 2026-12-29T00:00:00Z. `page`: next_page of the answer before."""
        args = {"query": query, "modified_after": changed_after, "shared_with_me": shared_with_me, "max_results": results,
                "order_by": "modifiedTime desc", "page_token": page}  # fmt: skip
        data = await app.ask("googledocs_search", args, tool_call_id)
        files = [
            {"document_id": f.get("id"), "title": f.get("name"), "changed": f.get("modifiedTime"), "url": f.get("webViewLink")}
            for f in data.get("files") or []
        ]
        return app.show(files and {"documents": files, "next_page": data.get("next_page_token")}, "No documents found.")

    @tool
    async def googledocs_read(document_id: str, tool_call_id: CallId) -> str:
        """The whole text of one document, with its tables and all its tabs."""
        data = await app.ask("googledocs_read", {"document_id": document_id, "include_tabs_content": True}, tool_call_id)
        return app.show((data.get("plain_text") or "").strip(), "This document is empty.")

    @tool
    async def googledocs_outline(document_id: str, tool_call_id: CallId) -> str:
        """Where everything is: the tabs with their ids, and the start and end of every paragraph and table. Only needed
        before a change that asks for a place or a tab. Every change moves the places, so look again after one."""
        data = await app.ask("googledocs_outline", {"id": document_id, "includeTabsContent": True}, tool_call_id)
        return app.show(outline_of(data), "This document is empty.")

    @tool
    async def googledocs_about(document_id: str, tool_call_id: CallId) -> str:
        """Who owns a document, who changed it last and when, and its address."""
        return app.show(await app.ask("googledocs_about", {"fileId": document_id, "fields": FILE}, tool_call_id), "")

    @tool
    async def googledocs_sharing(document_id: str, tool_call_id: CallId) -> str:
        """Who can open a document, and whether they may change it."""
        found = (await app.ask("googledocs_sharing", {"fileId": document_id, "pageSize": 100}, tool_call_id)).get("permissions")
        people = [
            {"who": p.get("emailAddress") or p.get("domain") or p.get("type"), "name": p.get("displayName"), "may": p.get("role")}
            for p in found or []
        ]
        return app.show(people, "Nobody else can open it, or we may not see who can.")

    @tool
    async def googledocs_pdf(document_id: str, tool_call_id: CallId) -> str:
        """Make a PDF of a document. The answer has a link to download it, which works only for a while."""
        data = await app.ask("googledocs_pdf", {"file_id": document_id}, tool_call_id)
        file = data.get("download_url") or {}
        return app.show(file and {"name": file.get("name"), "link": file.get("s3url")}, "FAILED: there is no file in the answer.")

    return [googledocs_search, googledocs_read, googledocs_outline, googledocs_about, googledocs_sharing, googledocs_pdf]


def writing(app: App) -> list[BaseTool]:
    @tool
    async def googledocs_create(title: str, text: Text, tool_call_id: CallId) -> str:
        """Create a document. The answer has its id and address."""
        return await app.do("googledocs_create", {"title": title, "markdown_text": text}, tool_call_id, "the document is created")

    @tool
    async def googledocs_copy(document_id: str, title: str, tool_call_id: CallId) -> str:
        """Copy a document, for example a template, with a new title."""
        return await app.do("googledocs_copy", {"document_id": document_id, "title": title}, tool_call_id, "the document is copied")

    @tool
    async def googledocs_add(
        document_id: str, text: Text, tool_call_id: CallId, at: int | None = None, tab_id: str | None = None
    ) -> str:
        """Add text at the end of a document, or at a place from googledocs_outline."""
        args = {"document_id": document_id, "markdown_text": text, "start_index": at, "tab_id": tab_id}
        return await app.do("googledocs_add", args, tool_call_id, "the text is added")

    @tool
    async def googledocs_replace_text(
        document_id: str, find: Annotated[str, Field(min_length=1)], replace_with: Annotated[str, Field(min_length=1)],
        tool_call_id: CallId, tab_id: str | None = None,
    ) -> str:  # fmt: skip
        """Change words everywhere in a document. Upper and lower case must match. To change one place, `find` a whole
        sentence that is there only once."""
        args = {"document_id": document_id, "find_text": find, "replace_text": replace_with, "match_case": True,
                "tab_ids": [tab_id] if tab_id else None}  # fmt: skip
        data = await app.ask("googledocs_replace_text", args, tool_call_id)
        if changes_in(data) == 0:
            return "FAILED: these words are not in the document, so nothing was changed. Read it and copy them exactly."
        return "DONE: the words are replaced."

    @tool
    async def googledocs_rewrite(document_id: str, text: Text, tool_call_id: CallId, tab_id: str | None = None) -> str:
        """Replace everything in a document, or in one tab. Google keeps the old version in the version history. To add
        something use googledocs_add, to change some words googledocs_replace_text."""
        args = {"id": document_id, "markdown": text, "tab_id": tab_id}
        return await app.do("googledocs_rewrite", args, tool_call_id, "the document is rewritten, the old text is in its version history")

    @tool
    async def googledocs_add_tab(document_id: str, title: str, tool_call_id: CallId) -> str:
        """Add an empty tab to a document. Fill it with googledocs_add, with the tab_id from googledocs_outline."""
        args = {"document_id": document_id, "tab_properties": {"title": title}}
        return await app.do("googledocs_add_tab", args, tool_call_id, "the tab is added")

    @tool
    async def googledocs_rename_tab(document_id: str, tab_id: str, title: str, tool_call_id: CallId) -> str:
        """Give a tab a new name."""
        args = {"document_id": document_id, "tab_id": tab_id, "tab_properties": {"title": title}, "fields": "title"}
        return await app.do("googledocs_rename_tab", args, tool_call_id, "the tab has its new name")

    return [googledocs_create, googledocs_copy, googledocs_add, googledocs_replace_text, googledocs_rewrite,
            googledocs_add_tab, googledocs_rename_tab]  # fmt: skip


def changes_in(answer: Any) -> int | None:
    """How often Google replaced the words. It leaves the number out when it found nothing. None: the answer does not say."""
    if isinstance(answer, dict):
        if isinstance(answer.get("replaceAllText"), dict):
            return int(answer["replaceAllText"].get("occurrencesChanged") or 0)
        answer = list(answer.values())
    if isinstance(answer, list):
        return next((n for n in map(changes_in, answer) if n is not None), None)
    return None


def tables(app: App) -> list[BaseTool]:
    @tool
    async def googledocs_add_table(
        document_id: str, rows: Annotated[list[Row], Field(min_length=1, max_length=20)], tool_call_id: CallId, tab_id: str | None = None
    ) -> str:
        """Add a table at the end of a document. The first row holds the names of the columns."""
        wide = max(map(len, rows))
        cells = [[*row, *[""] * (wide - len(row))] for row in rows]
        args = {"documentId": document_id, "rows": len(rows), "columns": wide, "cellData": cells, "insertAtEndOfSegment": True, "tabId": tab_id}
        return await app.do("googledocs_add_table", args, tool_call_id, "the table is added")

    @tool
    async def googledocs_add_table_row(
        document_id: str, table_start: int, below_row: Annotated[int, Field(ge=0, description="0 is the first row")],
        tool_call_id: CallId, tab_id: str | None = None,
    ) -> str:  # fmt: skip
        """Add an empty row to a table. Then fill it with googledocs_fill_cell. table_start: from googledocs_outline."""
        where = {"tableCellLocation": cell(table_start, below_row, tab_id), "insertBelow": True}
        args = {"document_id": document_id, "requests": [{"insertTableRow": where}]}
        return await app.do("googledocs_add_table_row", args, tool_call_id, f"the table has a new empty row {below_row + 1}")

    @tool
    async def googledocs_fill_cell(
        document_id: str, table_start: int, row: Annotated[int, Field(ge=0)], column: Annotated[int, Field(ge=0)],
        text: Annotated[str, Field(min_length=1)], tool_call_id: CallId, tab_id: str | None = None,
    ) -> str:  # fmt: skip
        """Write into an EMPTY cell of a table. Rows and columns count from 0. To change a cell that has text, use
        googledocs_replace_text."""
        args = {"document_id": document_id, "text": text, "table_start_index": table_start, "row_index": row, "column_index": column,
                "tabId": tab_id}  # fmt: skip
        return await app.do("googledocs_fill_cell", args, tool_call_id, "the cell is filled")

    return [googledocs_add_table, googledocs_add_table_row, googledocs_fill_cell]


def deleting(app: App) -> list[BaseTool]:
    async def tabs_now(document_id: str, call_id: str) -> list[dict[str, Any]]:
        """What is there now, so that the founder sees what they say yes to."""
        return outline_of(await app.ask("googledocs_outline", {"id": document_id, "includeTabsContent": True}, f"{call_id}:check"))

    @tool
    async def googledocs_delete_text(
        document_id: str, start: int, end: int, first_words: Annotated[str, Field(min_length=3)], tool_call_id: CallId,
        tab_id: str | None = None,
    ) -> str:  # fmt: skip
        """Delete whole paragraphs. start and end: from googledocs_outline. first_words: how the first of them begins.
        Nothing is deleted when something else is there now."""
        tabs = await tabs_now(document_id, tool_call_id)
        tab = next((t for t in tabs if tab_id in (None, t["tab_id"])), {"parts": []})
        there = next((p.get("text", "") for p in tab["parts"] if p.get("start") == start), "")
        if not there.lower().startswith(first_words.strip().lower()[:80]):
            return f"FAILED: at {start} is {there!r} and not {first_words!r}, so nothing was deleted. Look up the place again."
        about = "Will be deleted\n" + "\n".join(words_at(p) for p in tab["parts"] if start <= p.get("start", p.get("table_start")) < end)
        if tab["parts"][-1]["end"] == end:
            end -= 1  # Google never lets the last line break of a document go
        place = {"startIndex": start, "endIndex": end} | ({"tabId": tab_id} if tab_id else {})
        return await app.do("googledocs_delete_text", {"document_id": document_id, "range": place}, tool_call_id, "the text is deleted", about)

    @tool
    async def googledocs_delete_table_row(
        document_id: str, table_start: int, row: Annotated[int, Field(ge=0)], tool_call_id: CallId, tab_id: str | None = None
    ) -> str:
        """Delete one row of a table. Rows count from 0. table_start: from googledocs_outline."""
        tabs = [t for t in await tabs_now(document_id, tool_call_id) if tab_id in (None, t["tab_id"])][:1]
        table = next((p["rows"] for t in tabs for p in t["parts"] if p.get("table_start") == table_start), [])
        about = "Will be deleted\n" + " | ".join(table[row]) if row < len(table) else ""
        args = {"documentId": document_id, "tableCellLocation": cell(table_start, row, tab_id)}
        return await app.do("googledocs_delete_table_row", args, tool_call_id, "the row is deleted", about)

    @tool
    async def googledocs_delete_tab(document_id: str, tab_id: str, tool_call_id: CallId) -> str:
        """Delete a tab with everything in it, also the tabs below it."""
        tab = next((t for t in await tabs_now(document_id, tool_call_id) if t["tab_id"] == tab_id), None)
        about = "\n".join([f"Will be deleted: the tab {tab['tab']}", *map(words_at, tab["parts"])]) if tab else ""
        args = {"document_id": document_id, "tab_id": tab_id}
        return await app.do("googledocs_delete_tab", args, tool_call_id, "the tab is deleted", about)

    return [googledocs_delete_text, googledocs_delete_table_row, googledocs_delete_tab]


def googledocs_tools(policy: Policy, caller: Caller) -> list[BaseTool]:
    app = App(policy, caller, "Google Docs")
    return finished([*reading(app), *writing(app), *tables(app), *deleting(app)])
