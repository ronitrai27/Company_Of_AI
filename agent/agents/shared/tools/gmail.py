"""Gmail. The founder's settings decide if drafts, sending, labels and deleting run at once, wait or are refused:
server/policy checks that, not this file.
"""

from __future__ import annotations

from typing import Annotated, Any

from langchain_core.tools import BaseTool, tool
from pydantic import Field

from .app import App, CallId, Results, finished, share
from .policy import Caller, Policy

People = Annotated[list[str], Field(min_length=1, max_length=20, description="Email addresses. Never guess one")]
Labels = Annotated[list[str], Field(max_length=20, description="Label ids from gmail_list_labels, or INBOX, UNREAD, STARRED, IMPORTANT")]
LABEL_HELP = "Archive = remove INBOX. Mark as read = remove UNREAD."


def email(m: dict[str, Any], parts: int = 1) -> dict[str, Any]:
    files = [{"file_name": a.get("filename"), "attachment_id": a.get("attachmentId")} for a in m.get("attachmentList") or []]
    found = {
        "email_id": m.get("messageId") or m.get("id"),
        "thread_id": m.get("threadId"),
        "from": m.get("sender"),
        "to": m.get("to"),
        "subject": m.get("subject"),
        "date": m.get("messageTimestamp"),
        "unread": "UNREAD" in (m.get("labelIds") or []),
        "text": share(m.get("messageText"), parts),
    }
    return found | ({"files": files} if files else {})


def write(to: list[str] | None, cc: list[str] | None, subject: str | None, body: str | None) -> dict[str, Any]:
    first, *others = to or [None]
    return {"recipient_email": first, "extra_recipients": others or None, "cc": cc or None, "subject": subject, "body": body}


def reading(app: App) -> list[BaseTool]:
    @tool
    async def gmail_search(query: str, tool_call_id: CallId, results: Results = 5, page: str | None = None) -> str:
        """Find emails, newest first. `query` works like Gmail's search box: "from:priya is:unread",
        "in:inbox after:2026/12/01", "subject:invoice". Empty = the latest emails. Long emails are cut: open one with
        gmail_read. `page`: next_page of the answer before."""
        args = {"query": query, "max_results": results, "include_payload": False, "page_token": page}
        data = await app.ask("gmail_search", args, tool_call_id)
        emails = [email(m, results) for m in data.get("messages") or []]
        more = data.get("nextPageToken")
        return app.show(emails and {"emails": emails, "next_page": more or None}, "No emails found.")

    @tool
    async def gmail_read(email_id: str, tool_call_id: CallId) -> str:
        """Open one email and read all of it."""
        return app.show(email(await app.ask("gmail_read", {"message_id": email_id, "format": "full"}, tool_call_id)), "")

    @tool
    async def gmail_read_thread(thread_id: str, tool_call_id: CallId) -> str:
        """Open a whole conversation, oldest email first."""
        emails = (await app.ask("gmail_read_thread", {"thread_id": thread_id}, tool_call_id)).get("messages") or []
        return app.show([email(m, len(emails)) for m in emails], "This conversation is empty.")

    @tool
    async def gmail_get_attachment(email_id: str, attachment_id: str, file_name: str, tool_call_id: CallId) -> str:
        """Fetch a file of an email. The ids are in `files` of gmail_read. Gives its name, type and a private address
        that works for a short time. It does not give the text inside."""
        args = {"message_id": email_id, "attachment_id": attachment_id, "file_name": file_name}
        file = (await app.ask("gmail_get_attachment", args, tool_call_id)).get("file") or {}
        found = {"file_name": file.get("name"), "type": file.get("mimetype"), "address": file.get("s3url")}
        return app.show(found if found["address"] else None, "This file could not be fetched.")

    @tool
    async def gmail_list_drafts(tool_call_id: CallId, results: Results = 10) -> str:
        """Drafts that were not sent yet, newest first."""
        data = await app.ask("gmail_list_drafts", {"max_results": results, "verbose": True}, tool_call_id)
        drafts = data.get("drafts") or []
        found = [{"draft_id": d.get("id")} | email(d.get("message") or d, len(drafts)) for d in drafts]
        return app.show(found, "There are no drafts.")

    @tool
    async def gmail_read_draft(draft_id: str, tool_call_id: CallId) -> str:
        """Open one draft."""
        data = await app.ask("gmail_read_draft", {"draft_id": draft_id, "format": "full"}, tool_call_id)
        return app.show({"draft_id": draft_id} | email(data.get("message") or data), "")

    @tool
    async def gmail_list_labels(tool_call_id: CallId) -> str:
        """All labels with their ids. The other label tools need the id, not the name."""
        labels = (await app.ask("gmail_list_labels", {}, tool_call_id)).get("labels") or []
        return app.show([{"id": x.get("id"), "name": x.get("name")} for x in labels], "There are no labels.")

    @tool
    async def gmail_find_contact(name: str, tool_call_id: CallId) -> str:
        """The email address of a person, by name, from the contacts and from people they wrote with. Nothing found?
        Then look for the name with gmail_search. Never guess an address."""
        data = await app.ask("gmail_find_contact", {"query": name, "page_size": 10, "other_contacts": True}, tool_call_id)
        people = [r.get("person") or r for r in data.get("results") or data.get("people") or []]
        found = [
            {"name": first(p.get("names"), "displayName"), "emails": [e.get("value") for e in p.get("emailAddresses") or []]}
            for p in people
        ]
        return app.show([p for p in found if p["emails"]], f"No contact is called {name}.")

    return [gmail_search, gmail_read, gmail_read_thread, gmail_get_attachment, gmail_list_drafts, gmail_read_draft,
            gmail_list_labels, gmail_find_contact]  # fmt: skip


def first(items: list[dict[str, Any]] | None, key: str) -> str | None:
    return items[0].get(key) if items else None


def writing(app: App) -> list[BaseTool]:
    @tool
    async def gmail_draft(
        subject: str, body: str, tool_call_id: CallId, to: People | None = None, cc: People | None = None,
        thread_id: str | None = None,
    ) -> str:  # fmt: skip
        """Write a draft. Nothing is sent. `body` is plain text. To answer a conversation, give its thread_id and leave
        the subject empty. Leave `to` out when you don't know the address."""
        args = write(to, cc, subject, body) | {"thread_id": thread_id}
        return await app.do("gmail_draft", args, tool_call_id, "the draft is saved, not sent")

    @tool
    async def gmail_edit_draft(
        draft_id: str, subject: str, body: str, tool_call_id: CallId, to: People | None = None, cc: People | None = None
    ) -> str:
        """Replace a draft. Give all of it, also what stays the same."""
        args = write(to, cc, subject, body) | {"draft_id": draft_id}
        return await app.do("gmail_edit_draft", args, tool_call_id, "the draft is changed, not sent")

    @tool
    async def gmail_send(
        to: People, subject: str, body: str, tool_call_id: CallId, cc: People | None = None, vault_files: list[str] | None = None
    ) -> str:
        """Send a new email. It can't be taken back. `body` is plain text. `vault_files`: names of files in the Vault to attach."""
        return await app.do("gmail_send", write(to, cc, subject, body) | {"vault_files": vault_files or None}, tool_call_id, "the email is sent")

    @tool
    async def gmail_reply(thread_id: str, to: People, body: str, tool_call_id: CallId) -> str:
        """Answer in a conversation. It is sent at once and can't be taken back."""
        args = {k: v for k, v in write(to, None, None, None).items() if v} | {"thread_id": thread_id, "message_body": body}
        return await app.do("gmail_reply", args, tool_call_id, "the reply is sent")

    @tool
    async def gmail_forward(email_id: str, to: People, tool_call_id: CallId, note: str | None = None) -> str:
        """Send an email on to other people, with an optional note above it. It can't be taken back."""
        args = {"message_id": email_id, "recipients": to, "additional_text": note}
        return await app.do("gmail_forward", args, tool_call_id, "the email is forwarded")

    @tool
    async def gmail_send_draft(draft_id: str, tool_call_id: CallId) -> str:
        """Send a draft as it is. It can't be taken back."""
        return await app.do("gmail_send_draft", {"draft_id": draft_id}, tool_call_id, "the draft is sent")

    return [gmail_draft, gmail_edit_draft, gmail_send, gmail_reply, gmail_forward, gmail_send_draft]


def organising(app: App) -> list[BaseTool]:
    @tool(description=f"Add labels to one email or remove them. {LABEL_HELP}")
    async def gmail_label(email_id: str, tool_call_id: CallId, add: Labels = [], remove: Labels = []) -> str:  # noqa: B006
        args = {"message_id": email_id, "add_label_ids": add, "remove_label_ids": remove}
        return await app.do("gmail_label", args, tool_call_id, "the labels are changed")

    @tool(description=f"Add labels to a whole conversation or remove them. {LABEL_HELP}")
    async def gmail_label_thread(thread_id: str, tool_call_id: CallId, add: Labels = [], remove: Labels = []) -> str:  # noqa: B006
        args = {"thread_id": thread_id, "add_label_ids": add, "remove_label_ids": remove}
        return await app.do("gmail_label_thread", args, tool_call_id, "the labels are changed")

    @tool(description=f"Add labels to many emails at once or remove them. {LABEL_HELP}")
    async def gmail_label_many(
        email_ids: Annotated[list[str], Field(min_length=1, max_length=500)], tool_call_id: CallId,
        add: Labels = [], remove: Labels = [],  # noqa: B006
    ) -> str:  # fmt: skip
        args = {"messageIds": email_ids, "addLabelIds": add, "removeLabelIds": remove}
        return await app.do("gmail_label_many", args, tool_call_id, f"the labels of {len(email_ids)} emails are changed")

    @tool
    async def gmail_create_label(name: str, tool_call_id: CallId) -> str:
        """Create a label. The answer has its id."""
        return await app.do("gmail_create_label", {"label_name": name}, tool_call_id, "the label is created")

    @tool
    async def gmail_trash(email_id: str, tool_call_id: CallId) -> str:
        """Move one email to the trash. Gmail deletes it for good after 30 days."""
        return await app.do("gmail_trash", {"message_id": email_id}, tool_call_id, "the email is in the trash")

    @tool
    async def gmail_trash_thread(thread_id: str, tool_call_id: CallId) -> str:
        """Move a whole conversation to the trash. Gmail deletes it for good after 30 days."""
        return await app.do("gmail_trash_thread", {"thread_id": thread_id}, tool_call_id, "the conversation is in the trash")

    @tool
    async def gmail_delete_draft(draft_id: str, tool_call_id: CallId) -> str:
        """Delete a draft. It is gone for good, there is no trash for drafts."""
        return await app.do("gmail_delete_draft", {"draft_id": draft_id}, tool_call_id, "the draft is deleted")

    return [gmail_label, gmail_label_thread, gmail_label_many, gmail_create_label, gmail_trash, gmail_trash_thread,
            gmail_delete_draft]  # fmt: skip


def gmail_tools(policy: Policy, caller: Caller) -> list[BaseTool]:
    app = App(policy, caller, "emails")
    return finished([*reading(app), *writing(app), *organising(app)])
