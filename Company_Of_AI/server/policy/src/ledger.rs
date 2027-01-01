//! One row per change in an app, written before it happens. That is how a crash or a retry never does it twice.
//!
//! started -> succeeded: a retry gets the saved proof.
//! started -> failed: the app said no, so it may be tried again.
//! started -> unknown: no clear answer. Then nobody knows if it happened, and we don't guess.

use serde_json::{Map, Value, json};

use crate::caller::Caller;
use crate::db::Tx;
use crate::error::Error;
use crate::routes::{Answer, Call};
use crate::tools::Kind;

const LOOK_FIRST: &str =
    "an earlier try of this got no clear answer, so it may have happened. Look in the app first. If you can't tell, ask the founder";

/// The answer of an earlier try that worked, if there is one. An error if this must not run.
pub async fn earlier(tx: &mut Tx, call: &Call, caller: &Caller, kind: Kind) -> Result<Option<Answer>, Error> {
    let hash = hash(tx, call).await?;
    let same_call = sqlx::query!(
        "SELECT tool, payload_hash, status, result, updated_at > now() - interval '3 minutes' AS \"recent!\"
           FROM ledger WHERE idempotency_key = $1",
        call.call_id.to_string()
    )
    .fetch_optional(&mut **tx)
    .await?;
    if let Some(row) = same_call {
        if row.tool != call.tool || row.payload_hash != hash {
            return Err(Error::BadRequest("this call_id was used for a different call".into()));
        }
        return match row.status.as_str() {
            "succeeded" => Ok(Some(saved(call, row.result))),
            "failed" => Ok(None),
            "started" if row.recent => Err(Error::InProgress),
            _ => Err(Error::Refused(LOOK_FIRST.into())),
        };
    }
    // A new call, but word for word the same email as before in this run: the model forgot that it already did it.
    if matches!(kind, Kind::Draft | Kind::Send | Kind::Post) {
        let same_words = sqlx::query!(
            "SELECT status, result FROM ledger WHERE run_id = $1 AND tool = $2 AND payload_hash = $3 AND status <> 'failed'
              ORDER BY created_at DESC LIMIT 1",
            caller.run_id,
            call.tool,
            hash
        )
        .fetch_optional(&mut **tx)
        .await?;
        if let Some(row) = same_words {
            return if row.status == "succeeded" { Ok(Some(saved(call, row.result))) } else { Err(Error::Refused(LOOK_FIRST.into())) };
        }
    }
    Ok(None)
}

pub async fn begin(tx: &mut Tx, call: &Call, caller: &Caller) -> Result<(), Error> {
    let hash = hash(tx, call).await?;
    sqlx::query!(
        "INSERT INTO ledger (tenant_id, agent_id, card_id, run_id, step, tool, payload_hash, idempotency_key)
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
         ON CONFLICT (tenant_id, idempotency_key) DO UPDATE SET status = 'started', updated_at = now()",
        call.tenant_id,
        caller.agent_id,
        caller.card_id,
        caller.run_id,
        format!("{}.{}", call.turn, call.place),
        call.tool,
        hash,
        call.call_id.to_string()
    )
    .execute(&mut **tx)
    .await?;
    Ok(())
}

/// Does nothing for a call that only reads: it has no row.
pub async fn end(tx: &mut Tx, call: &Call, result: &Result<Answer, Error>) -> Result<(), Error> {
    let (status, proof) = match result {
        Ok(answer) => ("succeeded", proof(answer.data.as_ref().unwrap_or(&Value::Null))),
        Err(Error::Unsure(_)) => ("unknown", Map::new()),
        Err(_) => ("failed", Map::new()),
    };
    let external_id = ["message_id", "id"].iter().find_map(|key| proof.get(*key)?.as_str().map(str::to_owned));
    sqlx::query!(
        "UPDATE ledger SET status = $2, result = $3, external_id = $4, checked_at = now(), updated_at = now()
          WHERE idempotency_key = $1 AND status <> 'succeeded'",
        call.call_id.to_string(),
        status,
        Value::Object(proof),
        external_id
    )
    .execute(&mut **tx)
    .await?;
    Ok(())
}

fn saved(call: &Call, result: Option<Value>) -> Answer {
    let mut data = json!({ "already_done": true });
    if let (Some(all), Some(Value::Object(proof))) = (data.as_object_mut(), result) {
        all.extend(proof);
    }
    Answer { call_id: call.call_id, provider: Some("composio".into()), usd: 0.0, pages: None, data: Some(data) }
}

/// Only ids and addresses. The words of an email stay out, because the ledger survives "forget this".
fn proof(data: &Value) -> Map<String, Value> {
    let inside = data.get("response_data").filter(|d| d.is_object()).unwrap_or(data);
    let mut found = Map::new();
    let mut keep = |name: &str, value: Option<&Value>| {
        if let Some(text) = value.and_then(Value::as_str) {
            found.entry(name.to_owned()).or_insert_with(|| json!(text));
        }
    };
    keep("message_id", inside.get("message").and_then(|m| m.get("id")));
    keep("thread_id", inside.get("message").and_then(|m| m.get("threadId")));
    for (name, key) in [("id", "id"), ("thread_id", "threadId"), ("message_id", "message_id"), ("url", "url"), ("id", "document_id"), ("id", "documentId"), ("url", "display_url")] {
        keep(name, inside.get(key));
    }
    found
}

/// The same arguments always give the same text, because serde_json sorts the names.
pub async fn hash(tx: &mut Tx, call: &Call) -> Result<String, Error> {
    let hash = sqlx::query_scalar!("SELECT encode(sha256(convert_to($1, 'UTF8')), 'hex') AS \"hash!\"", call.args.to_string());
    Ok(hash.fetch_one(&mut **tx).await?)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_proof_has_ids_and_no_words() {
        let draft = json!({ "id": "r1", "message": { "id": "m1", "threadId": "t1", "snippet": "secret" }, "subject": "secret" });
        assert_eq!(Value::Object(proof(&draft)), json!({ "id": "r1", "message_id": "m1", "thread_id": "t1" }));
        assert_eq!(Value::Object(proof(&json!({ "response_data": { "id": "p1" } }))), json!({ "id": "p1" }));
        assert!(proof(&Value::Null).is_empty());
    }
}
