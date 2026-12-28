//! `sandbox` service: HTTP API + a reaper loop. Config from env (repo-root `.env` locally):
//! E2B_API_KEY, SANDBOX_CONTROLLER_TOKEN, E2B_TEMPLATE, E2B_API_URL, SANDBOX_BIND,
//! SANDBOX_MAX_RUNNING_PER_TENANT, SANDBOX_MAX_LEASE_SECONDS, SANDBOX_REAP_EVERY_SECONDS.

use std::sync::Arc;
use std::time::Duration;

use sandbox::http::{AppState, router};
use sandbox::{Config, Controller, E2b};

fn env_or(k: &str, d: &str) -> String {
    std::env::var(k).unwrap_or_else(|_| d.to_string())
}

fn env_num<T: std::str::FromStr>(k: &str, d: T) -> T {
    std::env::var(k).ok().and_then(|v| v.parse().ok()).unwrap_or(d)
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let _ = dotenvy::from_filename("../.env").or_else(|_| dotenvy::from_filename(".env"));
    tracing_subscriber::fmt()
        .with_env_filter(tracing_subscriber::EnvFilter::try_from_default_env().unwrap_or_else(|_| "info".into()))
        .init();

    let key = std::env::var("E2B_API_KEY").map_err(|_| "E2B_API_KEY is not set")?;
    let token = std::env::var("SANDBOX_CONTROLLER_TOKEN").map_err(|_| "SANDBOX_CONTROLLER_TOKEN is not set")?;
    let d = Config::default();
    let cfg = Config {
        template: env_or("E2B_TEMPLATE", &d.template),
        max_running_per_tenant: env_num("SANDBOX_MAX_RUNNING_PER_TENANT", d.max_running_per_tenant),
        max_lease_seconds: env_num("SANDBOX_MAX_LEASE_SECONDS", d.max_lease_seconds),
        ..d
    };
    let ctl = Arc::new(Controller::new(E2b::new(env_or("E2B_API_URL", "https://api.e2b.app"), key), cfg));

    let reaper = ctl.clone();
    let every = Duration::from_secs(env_num("SANDBOX_REAP_EVERY_SECONDS", 60u64));
    tokio::spawn(async move {
        let mut tick = tokio::time::interval(every);
        loop {
            tick.tick().await;
            match reaper.reap().await {
                Ok(k) if !k.is_empty() => tracing::info!(count = k.len(), "reaper killed expired sandboxes"),
                Ok(_) => {}
                Err(e) => tracing::warn!(error = %e, "reaper failed"),
            }
        }
    });

    let bind = env_or("SANDBOX_BIND", "127.0.0.1:8090");
    let listener = tokio::net::TcpListener::bind(&bind).await?;
    let shutdown = shutdown_signal()?;
    tracing::info!(%bind, "sandbox controller listening");
    axum::serve(listener, router(AppState { ctl, token: Arc::new(token) }))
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

        tracing::info!("sandbox draining open requests before shutdown");
    })
}

#[cfg(all(test, unix))]
#[path = "../../graceful_shutdown_test.rs"]
mod graceful_shutdown_test;
