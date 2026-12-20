//! HTTP surface of the controller. Internal only: callers (policy, agent workers) send
//! `Authorization: Bearer <SANDBOX_CONTROLLER_TOKEN>`.

use std::sync::Arc;

use axum::extract::{Path, Query, Request, State};
use axum::http::{StatusCode, header};
use axum::middleware::{self, Next};
use axum::response::{IntoResponse, Response};
use axum::routing::{get, post};
use axum::{Json, Router};
use serde_json::json;

use crate::{Controller, Error, LeaseRequest, TenantRef};

#[derive(Clone)]
pub struct AppState {
    pub ctl: Arc<Controller>,
    pub token: Arc<String>,
}

impl IntoResponse for Error {
    fn into_response(self) -> Response {
        let (code, kind) = match &self {
            Error::BadRequest(_) => (StatusCode::BAD_REQUEST, "bad_request"),
            Error::NotFound => (StatusCode::NOT_FOUND, "not_found"),
            Error::Budget(_) => (StatusCode::TOO_MANY_REQUESTS, "budget_exceeded"),
            Error::Provider { .. } | Error::Http(_) => (StatusCode::BAD_GATEWAY, "provider_error"),
        };
        if code == StatusCode::BAD_GATEWAY {
            tracing::error!(error = %self, "provider call failed");
        }
        (code, Json(json!({ "error": kind, "message": self.to_string() }))).into_response()
    }
}

async fn auth(State(st): State<AppState>, req: Request, next: Next) -> Response {
    let ok = req
        .headers()
        .get(header::AUTHORIZATION)
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.strip_prefix("Bearer "))
        .is_some_and(|t| !st.token.is_empty() && t == st.token.as_str());
    if !ok {
        return (StatusCode::UNAUTHORIZED, Json(json!({ "error": "unauthorized", "message": "bad token" })))
            .into_response();
    }
    next.run(req).await
}

async fn lease(State(st): State<AppState>, Json(req): Json<LeaseRequest>) -> Result<impl IntoResponse, Error> {
    Ok((StatusCode::CREATED, Json(st.ctl.lease(req).await?)))
}

async fn list(State(st): State<AppState>, Query(t): Query<TenantRef>) -> Result<impl IntoResponse, Error> {
    Ok(Json(st.ctl.list(&t.tenant_id).await?))
}

async fn pause(
    State(st): State<AppState>,
    Path(id): Path<String>,
    Json(t): Json<TenantRef>,
) -> Result<impl IntoResponse, Error> {
    Ok(Json(st.ctl.pause(&t.tenant_id, &id).await?))
}

async fn resume(
    State(st): State<AppState>,
    Path(id): Path<String>,
    Json(t): Json<TenantRef>,
) -> Result<impl IntoResponse, Error> {
    Ok(Json(st.ctl.resume(&t.tenant_id, &id).await?))
}

async fn kill(
    State(st): State<AppState>,
    Path(id): Path<String>,
    Query(t): Query<TenantRef>,
) -> Result<impl IntoResponse, Error> {
    Ok(Json(st.ctl.kill(&t.tenant_id, &id).await?))
}

pub fn router(st: AppState) -> Router {
    let api = Router::new()
        .route("/v1/leases", post(lease).get(list))
        .route("/v1/leases/{id}", axum::routing::delete(kill))
        .route("/v1/leases/{id}/pause", post(pause))
        .route("/v1/leases/{id}/resume", post(resume))
        .route_layer(middleware::from_fn_with_state(st.clone(), auth));
    Router::new().route("/health", get(|| async { "ok" })).merge(api).with_state(st)
}
