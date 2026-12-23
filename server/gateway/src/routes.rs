//! The endpoints. To add one: write a handler that takes a `User`, then add it to `router`.

use std::sync::Arc;

use axum::extract::State;
use axum::http::{HeaderValue, header::AUTHORIZATION};
use axum::routing::get;
use axum::{Json, Router};
use serde::Serialize;
use sqlx::PgPool;
use tower_http::cors::CorsLayer;

use crate::auth::{TokenChecker, User};
use crate::{db, error::Error};

#[derive(Clone)]
pub struct App {
    pub tokens: Arc<TokenChecker>,
    pub pool: PgPool,
}

/// `web_origin`: the only site whose pages may call us from a browser.
pub fn router(app: App, web_origin: HeaderValue) -> Router {
    Router::new()
        .route("/health", get(|| async { "ok" }))
        .route("/v1/me", get(me))
        .layer(CorsLayer::new().allow_origin(web_origin).allow_headers([AUTHORIZATION]))
        .with_state(app)
}

#[derive(Serialize)]
struct Me {
    user: User,
    company: String,
}

/// Who am I, and which company is mine?
async fn me(State(app): State<App>, user: User) -> Result<Json<Me>, Error> {
    let mut tx = db::as_tenant(&app.pool, &user).await?;
    // no WHERE needed: row-level security only shows this user's tenant
    let company = sqlx::query_scalar!("SELECT name FROM tenants").fetch_one(&mut *tx).await?;
    Ok(Json(Me { user, company }))
}
