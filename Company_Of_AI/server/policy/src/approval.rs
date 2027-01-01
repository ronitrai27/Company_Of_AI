//! An action on "Ask me" waits here for the founder. The row holds exactly what would be sent, and its hash.
//!
//! waiting -> accepted: the same call comes again and may run.
//! waiting -> rejected, expired or cancelled: it never runs.
//! Only the web app writes the founder's answer. An agent and its worker can't.

use crate::caller::Caller;
use crate::db::Tx;
use crate::error::Error;
use crate::ledger;
use crate::routes::Call;
use crate::tools::Kind;

const REJECTED: &str = "the founder rejected this, so it is not done. Don't try it again or in another way. Say that it is not done, and ask what should be different";
const EXPIRED: &str = "the founder did not answer in time, so this was cancelled and is not done";

/// Ok: the founder accepted this very call. Otherwise the reason why it may not run now.
pub async fn check(tx: &mut Tx, call: &Call, caller: &Caller, kind: Kind, hours: i32) -> Result<(), Error> {
    let hash = ledger::hash(tx, call).await?;
    let asked = sqlx::query!(
        "SELECT run_id, tool, payload_hash, status, extract(epoch FROM expires_at - now())::float8 AS \"seconds!\"
           FROM approvals WHERE id = $1",
        call.call_id
    )
    .fetch_optional(&mut **tx)
    .await?;
    if let Some(row) = asked {
        if row.run_id != call.run_id || row.tool != call.tool || row.payload_hash != hash {
            return Err(Error::BadRequest("this call_id was used for a different call".into()));
        }
        return match row.status.as_str() {
            "accepted" => Ok(()),
            "waiting" if row.seconds > 0.0 => Err(Error::NeedsApproval { seconds: row.seconds }),
            "waiting" => {
                sqlx::query!("UPDATE approvals SET status = 'expired', decided_at = now() WHERE id = $1 AND status = 'waiting'", call.call_id)
                    .execute(&mut **tx)
                    .await?;
                Err(Error::Refused(EXPIRED.into()))
            }
            "rejected" => Err(Error::Refused(REJECTED.into())),
            _ => Err(Error::Refused(EXPIRED.into())),
        };
    }

    // The model asks again for what was just rejected, word for word: the founder is not bothered twice
    let said_no = sqlx::query_scalar!(
        "SELECT EXISTS (SELECT FROM approvals WHERE run_id = $1 AND tool = $2 AND payload_hash = $3 AND status = 'rejected') AS \"no!\"",
        call.run_id,
        call.tool,
        hash
    )
    .fetch_one(&mut **tx)
    .await?;
    if said_no {
        return Err(Error::Refused(REJECTED.into()));
    }

    let seconds = sqlx::query_scalar!(
        "INSERT INTO approvals (tenant_id, id, run_id, turn, place, agent_id, tool, kind, args, payload_hash, expires_at)
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, now() + make_interval(hours => $11))
         RETURNING extract(epoch FROM expires_at - now())::float8 AS \"seconds!\"",
        call.tenant_id,
        call.call_id,
        call.run_id,
        call.turn,
        call.place,
        caller.agent_id,
        call.tool,
        kind.name(),
        call.args,
        hash,
        hours
    )
    .fetch_one(&mut **tx)
    .await?;
    Err(Error::NeedsApproval { seconds })
}
