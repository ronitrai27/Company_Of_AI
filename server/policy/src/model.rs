//! Asked before and after every model call. The worker calls the model itself, but only with a yes from here.
//!
//! `reserve`: may this agent think now, and is there money? Counts the most the call can cost.
//! `settle`: replaces that with what it really cost. If the worker dies in between, the reserved amount stays,
//! so a budget can be a little too careful but never too generous.

use std::collections::HashMap;
use std::sync::LazyLock;

use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sqlx::PgPool;
use uuid::Uuid;

use crate::caller;
use crate::db::{self, Spend};
use crate::error::Error;
use crate::routes::Call;
use crate::rules;

/// Above this OpenAI charges more, and no agent of ours should need it.
const MOST_TOKENS_IN: u32 = 272_000;

/// A model added in the app: custom:<name>|<url of its server>.
const OWN: &str = "custom:";

/// Dollars per million tokens (shared/models.json).
#[derive(Debug, Clone, Copy, Deserialize)]
struct Price {
    r#in: f64,
    cached: f64,
    cache_write: f64,
    out: f64,
}

/// What a model costs. Some cost more for the whole call once it reads a lot.
#[derive(Debug, Deserialize)]
struct Listed {
    #[serde(flatten)]
    price: Price,
    long: Option<Long>,
}

#[derive(Debug, Deserialize)]
struct Long {
    over: u32,
    #[serde(flatten)]
    price: Price,
}

static PRICES: LazyLock<HashMap<String, Listed>> = LazyLock::new(|| {
    #[derive(Deserialize)]
    struct File {
        models: HashMap<String, Listed>,
    }
    // A broken file means no prices, so no model can be used. The test below finds it first.
    serde_json::from_str::<File>(include_str!("../../../shared/models.json")).map(|file| file.models).unwrap_or_default()
});

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Reserve {
    /// New for every try: each try is a new bill.
    pub call_id: Uuid,
    pub tenant_id: Uuid,
    pub run_id: Uuid,
    /// The step that thinks: the first line of a turn (place 0), or a tool that needs a model itself. It must be open.
    pub turn: i32,
    #[serde(default)]
    pub place: i16,
    pub model: String,
    pub most_in: u32,
    pub most_out: u32,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Settle {
    pub call_id: Uuid,
    pub tenant_id: Uuid,
    /// None: it was a thought on a voice call (`talk.rs`).
    pub run_id: Option<Uuid>,
    /// All of it, with the two below included.
    pub tokens_in: u32,
    #[serde(default)]
    pub cached: u32,
    #[serde(default)]
    pub cache_write: u32,
    pub tokens_out: u32,
}

#[derive(Debug, Serialize)]
pub struct Cost {
    pub call_id: Uuid,
    pub usd: f64,
}

/// The price of one call that reads `tokens_in`. Your own model costs what .env says, nothing without it.
fn price(model: &str, tokens_in: u32) -> Result<Price, Error> {
    if model.starts_with(OWN) {
        return Ok(own_price());
    }
    let listed = PRICES.get(model).ok_or_else(|| Error::BadRequest(format!("{model} is not in shared/models.json, so we don't know its price")))?;
    Ok(match &listed.long {
        Some(long) if tokens_in > long.over => long.price,
        _ => listed.price,
    })
}

fn own_price() -> Price {
    let read = |name: &str| std::env::var(name).ok().and_then(|text| text.trim().parse::<f64>().ok()).filter(|usd| *usd >= 0.0).unwrap_or(0.0);
    let (r#in, out) = (read("CUSTOM_MODEL_PRICE_IN"), read("CUSTOM_MODEL_PRICE_OUT"));
    Price { r#in, cached: r#in, cache_write: r#in, out }
}

/// Who gets the money.
fn provider(model: &str) -> &'static str {
    match model {
        own if own.starts_with(OWN) => "custom",
        sarvam if sarvam.starts_with("sarvam:") => "sarvam",
        claude if claude.starts_with("claude-") => "anthropic",
        _ => "openai",
    }
}

/// The most one model call can cost.
pub fn most_usd(model: &str, most_in: u32, most_out: u32) -> Result<f64, Error> {
    let price = price(model, most_in)?;
    if most_in > MOST_TOKENS_IN {
        return Err(Error::BadRequest(format!("too long: a model gets at most {MOST_TOKENS_IN} tokens")));
    }
    // Everything could be written to the cache, which costs a little more than reading it normally
    Ok((f64::from(most_in) * price.r#in.max(price.cache_write) + f64::from(most_out) * price.out) / 1e6)
}

pub async fn reserve(pool: &PgPool, ask: &Reserve) -> Result<Cost, Error> {
    let usd = most_usd(&ask.model, ask.most_in, ask.most_out)?;
    let call = Call {
        call_id: ask.call_id,
        tenant_id: ask.tenant_id,
        run_id: ask.run_id,
        turn: ask.turn,
        place: ask.place,
        tool: "model_call".into(),
        args: Value::Null,
    };

    let mut tx = db::as_tenant(pool, ask.tenant_id).await?;
    db::one_at_a_time(&mut tx, ask.tenant_id).await?;
    let caller = match caller::find(&mut tx, &call, None).await {
        Err(Error::Refused(why)) => {
            db::audit(&mut tx, &call, None, None, Some(&why)).await?;
            tx.commit().await?;
            return Err(Error::Refused(why));
        }
        found => found?,
    };
    let decision = async {
        let settings = db::settings(&mut tx).await?;
        rules::may_work(&caller.agent, &settings).map_err(Error::Refused)?;
        db::check_budget(&mut tx, &call, &caller, &settings, Spend::Model(usd)).await?;
        db::count(&mut tx, &call, &caller, "model", &ask.model, usd).await
    }
    .await;
    if let Err(Error::Refused(why) | Error::OverBudget(why)) = &decision {
        db::audit(&mut tx, &call, None, Some(&caller), Some(why)).await?;
    }
    if matches!(decision, Err(Error::Database(_))) {
        return decision.map(|()| Cost { call_id: ask.call_id, usd });
    }
    tx.commit().await?;
    decision.map(|()| Cost { call_id: ask.call_id, usd })
}

pub async fn settle(pool: &PgPool, done: &Settle) -> Result<Cost, Error> {
    let mut tx = db::as_tenant(pool, done.tenant_id).await?;
    let row = sqlx::query!(
        "SELECT name, usd::float8 AS \"usd!\", reserved FROM usage WHERE id = $1 AND run_id IS NOT DISTINCT FROM $2 AND kind = 'model' FOR UPDATE",
        done.call_id,
        done.run_id
    )
    .fetch_optional(&mut *tx)
    .await?
    .ok_or_else(|| Error::BadRequest("nothing was reserved for this call".into()))?;
    if !row.reserved {
        return Ok(Cost { call_id: done.call_id, usd: row.usd }); // asked again: it is already saved
    }
    let price = price(&row.name, done.tokens_in)?;
    let plain = done.tokens_in.saturating_sub(done.cached).saturating_sub(done.cache_write);
    let usd = (f64::from(plain) * price.r#in
        + f64::from(done.cached) * price.cached
        + f64::from(done.cache_write) * price.cache_write
        + f64::from(done.tokens_out) * price.out)
        / 1e6;
    let units = json!({ "tokens_in": done.tokens_in, "cached": done.cached, "cache_write": done.cache_write, "tokens_out": done.tokens_out });
    sqlx::query!(
        "UPDATE usage SET usd = $2::float8::numeric, units = $3, provider = $4, reserved = false WHERE id = $1",
        done.call_id,
        usd,
        units,
        provider(&row.name)
    )
    .execute(&mut *tx)
    .await?;
    tx.commit().await?;
    Ok(Cost { call_id: done.call_id, usd })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_model_a_founder_can_choose_has_a_price() {
        let page = include_str!("../../../client/src/modules/agent/options.ts");
        let ids = page.split("id: \"").skip(1).filter_map(|rest| rest.split('"').next());
        let models: Vec<&str> = ids.filter(|id| ["gpt-", "claude-", "sarvam:"].iter().any(|maker| id.starts_with(maker))).collect();
        assert!(models.len() >= 10, "options.ts looks different now: {models:?}");
        for model in models {
            assert!(price(model, 1).is_ok(), "{model}");
        }
    }

    #[test]
    fn a_long_call_of_haiku_costs_more_and_your_own_model_is_known() {
        assert!(most_usd("claude-haiku-5-5", 200_000, 0).unwrap() > 2.0 * most_usd("claude-haiku-5-5", 100_000, 0).unwrap());
        assert!(most_usd("custom:qwen3:8b", 1_000, 1_000).is_ok());
        assert!(most_usd("gpt-9", 1, 1).is_err());
    }
}
