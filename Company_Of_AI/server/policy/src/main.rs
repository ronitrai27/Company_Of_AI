//! Starts the policy server. Settings come from the environment (locally: the repo's `.env`):
//! - APP_DATABASE_URL: the database, as app_user
//! - POLICY_TOKEN: what our agent runtime sends to prove who it is
//! - TAVILY_API_KEY, FIRECRAWL_API_KEY, SERPAPI_API_KEY, COMPOSIO_API_KEY: a missing one only switches off its tools
//! - POLICY_BIND (optional): default 127.0.0.1:8090

use std::{env, sync::Arc, time::Duration};

use policy::apps::Apps;
use policy::routes::{Policy, router};
use policy::web::{Keys, Urls, Web};
use sqlx::PgPool;
use tokio::net::TcpListener;
use tracing_subscriber::EnvFilter;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    dotenvy::from_filename("../.env").ok(); // no file on AWS, that is fine
    let log_level = EnvFilter::try_from_default_env().unwrap_or_else(|_| "info".into());
    tracing_subscriber::fmt().with_env_filter(log_level).init();

    let database_url = env::var("APP_DATABASE_URL").map_err(|_| "APP_DATABASE_URL is not set")?;
    let token = env::var("POLICY_TOKEN").unwrap_or_default();
    if token.len() < 32 {
        return Err("POLICY_TOKEN must have at least 32 characters: openssl rand -base64 32".into());
    }
    let key = |name: &str| env::var(name).unwrap_or_default();
    let keys = Keys { tavily: key("TAVILY_API_KEY"), firecrawl: key("FIRECRAWL_API_KEY"), serpapi: key("SERPAPI_API_KEY") };
    let http = reqwest::Client::builder().user_agent("aikya-policy/0.1").build()?;

    let policy = Policy {
        token,
        pool: PgPool::connect(&database_url).await?,
        tools: policy::tools::load()?,
        web: Web::new(http.clone(), keys, Urls::default(), Duration::from_secs(3)),
        apps: Apps { http, url: "https://backend.composio.dev/api/v3.1".into(), key: key("COMPOSIO_API_KEY") },
    };
    let bind = env::var("POLICY_BIND").unwrap_or_else(|_| "127.0.0.1:8090".into());
    let listener = TcpListener::bind(&bind).await?;
    tracing::info!(%bind, "policy listening");
    axum::serve(listener, router(Arc::new(policy)))
        .with_graceful_shutdown(async {
            tokio::signal::ctrl_c().await.ok();
        })
        .await?;
    Ok(())
}
