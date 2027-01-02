//! What agents use: POST /v1/call for a tool, /v1/apps for what is connected, /v1/model/* for their thoughts. Only our own runtime can reach it, with POLICY_TOKEN.

use std::sync::Arc;

use axum::extract::{Request, State};
use axum::http::header::AUTHORIZATION;
use axum::middleware::{self, Next};
use axum::response::Response;
use axum::routing::{get, post};
use axum::{Json, Router};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use sqlx::PgPool;
use uuid::Uuid;

use crate::apps::{Apps, Linked};
use crate::attach;
use crate::db::{self, Start};
use crate::error::Error;
use crate::model::{self, Cost, Reserve, Settle};
use crate::talk::{self, Talk};
use crate::tools::{Tool, Tools};
use crate::web::{Page, Web};

pub struct Policy {
    pub token: String,
    pub pool: PgPool,
    pub tools: Tools,
    pub web: Web,
    pub apps: Apps,
}

/// The worker says which run this is for, never which agent: `caller.rs` reads that from the run itself.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Call {
    pub call_id: Uuid,
    pub tenant_id: Uuid,
    pub run_id: Uuid,
    /// The step of the run this call belongs to.
    pub turn: i32,
    pub place: i16,
    pub tool: String,
    pub args: Value,
}

/// Which apps has this company connected? Names no account and no login.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
struct Who {
    tenant_id: Uuid,
}

#[derive(Debug, Serialize)]
pub struct Answer {
    pub call_id: Uuid,
    pub provider: Option<String>,
    pub usd: f64,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub pages: Option<Vec<Page>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub data: Option<Value>,
}

pub fn router(policy: Arc<Policy>) -> Router {
    Router::new()
        .route("/v1/call", post(call))
        .route("/v1/apps", post(linked))
        .route("/v1/model/reserve", post(reserve))
        .route("/v1/model/settle", post(settle))
        .route("/v1/talk/reserve", post(reserve_talk))
        .route_layer(middleware::from_fn_with_state(policy.clone(), only_our_runtime))
        .route("/health", get(|| async { "ok" }))
        .with_state(policy)
}

async fn only_our_runtime(State(policy): State<Arc<Policy>>, request: Request, next: Next) -> Result<Response, Error> {
    let given = request.headers().get(AUTHORIZATION).and_then(|h| h.to_str().ok()).and_then(|h| h.strip_prefix("Bearer "));
    if policy.token.is_empty() || given != Some(policy.token.as_str()) {
        return Err(Error::Unauthorized);
    }
    Ok(next.run(request).await)
}

async fn call(State(policy): State<Arc<Policy>>, Json(call): Json<Call>) -> Result<Json<Answer>, Error> {
    // In its own task, so it is still written down when the caller hangs up halfway.
    let running = tokio::spawn(async move { policy.run(call).await });
    running.await.map_err(|e| Error::Internal(e.to_string()))?.map(Json)
}

async fn linked(State(policy): State<Arc<Policy>>, Json(who): Json<Who>) -> Result<Json<Linked>, Error> {
    policy.apps.linked(who.tenant_id).await.map(Json)
}

async fn reserve(State(policy): State<Arc<Policy>>, Json(ask): Json<Reserve>) -> Result<Json<Cost>, Error> {
    model::reserve(&policy.pool, &ask).await.map(Json)
}

async fn reserve_talk(State(policy): State<Arc<Policy>>, Json(ask): Json<Talk>) -> Result<Json<Cost>, Error> {
    talk::reserve(&policy.pool, &ask).await.map(Json)
}

async fn settle(State(policy): State<Arc<Policy>>, Json(done): Json<Settle>) -> Result<Json<Cost>, Error> {
    model::settle(&policy.pool, &done).await.map(Json)
}

impl Policy {
    async fn run(&self, call: Call) -> Result<Answer, Error> {
        let tool = self.tools.get(&call.tool);
        let (job, settings) = match db::start(&self.pool, &call, tool).await? {
            Start::Saved(answer) => return Ok(answer),
            Start::Run(job, settings) => (job, settings),
        };
        let result = match &job {
            Some(job) => self.web.run(job, &settings.blocked_sites).await.map(|found| Answer {
                call_id: call.call_id,
                provider: Some(found.provider.into()),
                usd: found.usd,
                pages: Some(found.pages),
                data: None,
            }),
            None => self.run_app(&call, tool).await,
        };
        db::finish(&self.pool, &call, &result).await?;
        result
    }

    async fn run_app(&self, call: &Call, tool: Option<&Tool>) -> Result<Answer, Error> {
        let name = tool
            .and_then(|t| t.composio.as_deref())
            .ok_or_else(|| Error::Internal(format!("{} has no composio name in tools.json", call.tool)))?;
        let args = match call.tool.as_str() {
            "gmail_send" => attach::attach(&self.apps, &self.token, call).await?,
            _ => call.args.clone(),
        };
        let data = self.apps.run(call.tenant_id, name, &args).await?;
        Ok(Answer { call_id: call.call_id, provider: Some("composio".into()), usd: 0.0, pages: None, data: Some(data) })
    }
}
