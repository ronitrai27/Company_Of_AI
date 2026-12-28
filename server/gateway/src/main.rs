//! Starts the gateway. Settings come from the environment (locally: the repo's `.env`):
//! - BETTER_AUTH_URL: the web app's public address
//! - APP_DATABASE_URL: the database, as app_user
//! - AUTH_KEYS_URL (optional): where to fetch the login keys, if BETTER_AUTH_URL is not reachable from here
//! - GATEWAY_BIND (optional): default 127.0.0.1:8080

use std::{env, sync::Arc};

use gateway::auth::TokenChecker;
use gateway::routes::{App, router};
use sqlx::PgPool;
use tokio::net::TcpListener;
use tracing_subscriber::EnvFilter;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    dotenvy::from_filename("../.env").ok(); // no file on AWS, that is fine
    let log_level = EnvFilter::try_from_default_env().unwrap_or_else(|_| "info".into());
    tracing_subscriber::fmt().with_env_filter(log_level).init();

    let web_url = env::var("BETTER_AUTH_URL").map_err(|_| "BETTER_AUTH_URL is not set")?;
    let database_url = env::var("APP_DATABASE_URL").map_err(|_| "APP_DATABASE_URL is not set")?;
    let keys_url = env::var("AUTH_KEYS_URL").unwrap_or_else(|_| format!("{web_url}/api/auth/jwks"));
    let bind = env::var("GATEWAY_BIND").unwrap_or_else(|_| "127.0.0.1:8080".into());

    let web_origin = web_url.parse()?;
    let app = App {
        tokens: Arc::new(TokenChecker::new(web_url, keys_url)),
        pool: PgPool::connect(&database_url).await?,
    };
    let listener = TcpListener::bind(&bind).await?;
    let shutdown = shutdown_signal()?;
    tracing::info!(%bind, "gateway listening");
    axum::serve(listener, router(app, web_origin))
        .with_graceful_shutdown(shutdown)
        .await?;
    Ok(())
}

fn shutdown_signal() -> std::io::Result<impl std::future::Future<Output = ()>> {
    #[cfg(unix)]
    let mut terminate = tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate())?;

    Ok(async move {
        #[cfg(unix)]
        tokio::select! {
            _ = tokio::signal::ctrl_c() => {},
            _ = terminate.recv() => {},
        }
        #[cfg(not(unix))]
        let _ = tokio::signal::ctrl_c().await;

        tracing::info!("gateway draining open requests before shutdown");
    })
}

#[cfg(all(test, unix))]
#[path = "../../graceful_shutdown_test.rs"]
mod graceful_shutdown_test;
