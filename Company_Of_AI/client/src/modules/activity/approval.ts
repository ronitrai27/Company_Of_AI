// An action that waits for you: what it will do, in words, and your answer.
import { useState } from "react";
import { toast } from "sonner";
import type { Approval, Step } from "./types.ts";

export type Field = { name: string; text: string };

/** How the card calls the fields of an app, in the order it shows them. Others come after these. */
const NAMES: Record<string, string> = {
  recipient_email: "To",
  recipients: "To",
  extra_recipients: "Also to",
  cc: "Cc",
  subject: "Subject",
  title: "Title",
  label_name: "Label",
  add_label_ids: "Add",
  addLabelIds: "Add",
  remove_label_ids: "Remove",
  removeLabelIds: "Remove",
  find_text: "Find",
  replace_text: "Replace with",
  properties: "Fields",
  items: "Rows",
  cellData: "Rows",
  tab_properties: "Tab",
  additional_text: "Note",
  message_body: "Text",
  body: "Text",
  markdown: "Text",
  markdown_text: "Text",
  content: "Text",
  text: "Text",
  content_blocks: "Text",
  new_children: "Text",
  child_blocks: "Text",
  comment: "Comment",
};
const ORDER = Object.keys(NAMES);
/** Switches for the app itself. They say nothing about what happens. */
const SWITCHES = new Set([
  "create_backup",
  "match_case",
  "archive",
  "options",
  "fields",
  "insertAtEndOfSegment",
  "rows",
  "columns",
]);
/** Where it happens, in the app's own numbers. "About" says it in words. */
const PLACES = new Set([
  "after",
  "parent",
  "range",
  "requests",
  "start_index",
  "table_start_index",
  "row_index",
  "column_index",
  "tableCellLocation",
]);
/** How a block of text is built, not what it says. */
const SHAPE = new Set([
  "type",
  "object",
  "color",
  "annotations",
  "block_property",
]);

const isPlace = (name: string) =>
  PLACES.has(name) || (!/label/i.test(name) && /(^|_)ids?$|Ids?$/.test(name));
const rank = (name: string) =>
  ORDER.includes(name) ? ORDER.indexOf(name) : ORDER.length;

/** Every word that will be sent, from the saved action itself. A place is left out when we could show what is there. */
export function fieldsOf({ args, about }: Approval): Field[] {
  const fields = Object.entries(args)
    .filter(([name]) => !SWITCHES.has(name) && !(about && isPlace(name)))
    .sort(([a], [b]) => rank(a) - rank(b))
    .map(([name, value]) => ({
      name: NAMES[name] ?? inWords(name),
      text: name === "items" ? rowsOf(value) : textOf(value),
    }))
    .filter(({ text }) => text !== "");
  if (about) fields.push({ name: "About", text: about });
  return fields;
}

const inWords = (name: string) => {
  const words = name
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .replaceAll("_", " ")
    .toLowerCase();
  return words.charAt(0).toUpperCase() + words.slice(1);
};

function textOf(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (Array.isArray(value)) {
    const plain = value.every((v) => typeof v !== "object");
    return value
      .map(textOf)
      .filter(Boolean)
      .join(plain ? ", " : "\n");
  }
  if (typeof value !== "object") return String(value);
  const it = value as Record<string, unknown>;
  if (typeof it.name === "string" && "value" in it)
    return `${it.name}: ${textOf(it.value)}`;
  return Object.entries(it)
    .filter(([name]) => !SHAPE.has(name))
    .map(([name, inside]) =>
      name === "checked"
        ? inside
          ? "(ticked)"
          : "(not ticked)"
        : textOf(inside),
    )
    .filter(Boolean)
    .join(" ");
}

/** Notion's "update these rows or add them": one line for every row. */
const rowsOf = (items: unknown) =>
  (items as { update?: { properties?: Record<string, unknown> } }[])
    .map((item) =>
      Object.entries(item.update?.properties ?? {})
        .map(([column, value]) => `${column}: ${textOf(value)}`)
        .join(", "),
    )
    .join("\n");

/** The step that waits for you, if there is one. */
export const waitingIn = (steps: Step[]) =>
  steps.findLast((s) => s.approval?.status === "waiting" && !s.endedAt);

/** How long this run stood still because of you. That is not work. */
export const waitedIn = (steps: Step[], now: number) =>
  steps.reduce(
    (all, { approval }) =>
      approval ? all + (approval.decidedAt ?? now) - approval.askedAt : all,
    0,
  );

/** Sends your answer. The card changes when the saved answer comes back over the live stream. */
export function useDecide(id: string) {
  const [busy, setBusy] = useState(false);
  const decide = async (accept: boolean) => {
    setBusy(true);
    const res = await fetch(`/api/approvals/${id}`, {
      method: "POST",
      body: JSON.stringify({ accept }),
    }).catch(() => null);
    if (res?.ok) return;
    setBusy(false);
    toast.error(
      res?.status === 409
        ? "This was already decided, or it stopped."
        : "Couldn't save your answer. Try again.",
    );
  };
  return { busy, decide };
}
