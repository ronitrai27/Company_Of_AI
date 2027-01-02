//! The few words of an app call that go into the audit log: who it went to, which files, which page or record.
//! Only the arguments named here are read, so the text of an email or a page never gets in.

use serde_json::Value;

use crate::tools::Tool;

const TO: &[&str] = &["recipient_email", "extra_recipients", "recipients", "recipient", "to", "attendee_email", "invitee_email", "attendees"];
const NAME: &[&str] = &[
    "title", "summary", "name", "label_name", "dealname", "email", "work_email", "full_name", "domain", "subreddit", "firstname", "first_name",
];
const RANGE: &[&str] = &["range", "sheetName", "sheet_name"];
const MANY: &[&str] = &["inputs", "rows", "messageIds", "contact_ids", "record_ids", "entity_ids"];
const LONGEST: usize = 120;
const MOST: usize = 5;

/// [label, words] pairs, in the order the page shows them.
pub fn about(tool: &Tool, args: &Value) -> Vec<(&'static str, String)> {
    let Some(app) = tool.app.as_deref() else { return Vec::new() };
    let mut found = Vec::new();
    let mut add = |label, words: Vec<String>| {
        if !words.is_empty() {
            let more = words.len().saturating_sub(MOST);
            let shown = words.into_iter().take(MOST).collect::<Vec<_>>().join(", ");
            found.push((label, if more > 0 { format!("{shown} and {more} more") } else { shown }));
        }
    };
    add("To", all(args, TO));
    add("Cc", all(args, &["cc"]));
    add("Files", all(args, &["vault_files"]));
    add("Name", name(args).into_iter().collect());
    add("Range", all(args, RANGE).into_iter().take(1).collect());
    add("Count", MANY.iter().find_map(|key| args.get(key)?.as_array()).map(|list| list.len().to_string()).into_iter().collect());
    if let Some((label, value)) = place(app, args) {
        found.push((label, value));
    }
    found
}

fn all(args: &Value, keys: &[&str]) -> Vec<String> {
    let mut words = Vec::new();
    for value in keys.iter().filter_map(|key| args.get(key)) {
        match value {
            Value::Array(list) => words.extend(list.iter().filter_map(|one| text(one.get("email").unwrap_or(one)))),
            one => words.extend(text(one)),
        }
    }
    words
}

/// What the thing is called. A row of a database has it in its properties.
fn name(args: &Value) -> Option<String> {
    let first = |from: &Value| NAME.iter().find_map(|key| text(from.get(key)?));
    first(args).or_else(|| match args.get("properties")? {
        Value::Array(cells) => cells.iter().find(|cell| cell["type"] == "title").and_then(|cell| text(&cell["value"])),
        properties => first(properties),
    })
}

fn text(value: &Value) -> Option<String> {
    let line = value.as_str()?.split_whitespace().collect::<Vec<_>>().join(" ");
    (!line.is_empty()).then(|| line.chars().take(LONGEST).collect())
}

/// A call that only has an id (deleting a page, say) gets the address of that thing, or else the id.
fn place(app: &str, args: &Value) -> Option<(&'static str, String)> {
    let (keys, address): (&[&str], &str) = match app {
        "notion" => (&["page_id", "row_id", "block_id", "database_id", "parent_page_id", "parent_block_id"], "https://www.notion.so/"),
        "gmail" => (&["message_id", "thread_id"], "https://mail.google.com/mail/u/0/#all/"),
        "googledocs" => (&["document_id", "documentId", "id"], "https://docs.google.com/document/d/"),
        "googlesheets" => (&["spreadsheet_id", "spreadsheetId"], "https://docs.google.com/spreadsheets/d/"),
        _ => (&[], ""),
    };
    // the model wrote the id, so only what an id can look like goes into an address
    let safe = |id: &&str| !id.is_empty() && id.len() <= 100 && id.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_');
    if let Some(id) = keys.iter().find_map(|key| args.get(key)?.as_str()).filter(safe) {
        let id = if app == "notion" { id.replace('-', "") } else { id.to_string() };
        return Some(("Link", format!("{address}{id}")));
    }
    let (_, id) = args.as_object()?.iter().find(|(key, _)| key.ends_with("_id") || key.ends_with("Id") || *key == "uuid")?;
    id.as_str().filter(safe).map(|id| ("Id", id.to_string()))
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    fn said(tool: &str, args: Value) -> Vec<(&'static str, String)> {
        about(&crate::tools::load().unwrap()[tool], &args)
    }

    #[test]
    fn says_who_and_which_but_never_the_text() {
        let email = json!({ "recipient_email": "a@b.co", "subject": "Hi", "body": "secret", "vault_files": ["one.pdf", "two.pdf"] });
        assert_eq!(said("gmail_send", email), [("To", "a@b.co".to_string()), ("Files", "one.pdf, two.pdf".to_string())]);
        let delete = said("notion_delete_page", json!({ "page_id": "ab-12" }));
        assert_eq!(delete, [("Link", "https://www.notion.so/ab12".to_string())]);
        let row = json!({ "database_id": "d1", "properties": [{ "name": "Name", "type": "title", "value": "Asha" }] });
        assert_eq!(said("notion_add_row", row)[0], ("Name", "Asha".to_string()));
    }
}
