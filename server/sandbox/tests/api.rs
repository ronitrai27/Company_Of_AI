//! Controller tests against a fake E2B (wiremock), plus one ignored live test against real E2B:
//!     cargo test -p sandbox -- --ignored live_   (needs E2B_API_KEY in ../.env; ~1 min, ~$0.01)

use std::collections::HashMap;
use std::sync::Arc;

use axum::body::Body;
use axum::http::{Request, StatusCode};
use http_body_util::BodyExt;
use sandbox::http::{AppState, router};
use sandbox::{Config, Controller, E2b, LeaseRequest, MANAGED_BY, now};
use serde_json::{Value, json};
use tower::ServiceExt;
use wiremock::matchers::{body_partial_json, header, method, path, query_param};
use wiremock::{Mock, MockServer, ResponseTemplate};

const TOKEN: &str = "test-token";

fn cfg() -> Config {
    Config { template: "tpl".into(), max_running_per_tenant: 2, max_lease_seconds: 7200, ..Config::default() }
}

fn sbx(id: &str, tenant: &str, state: &str, max_until: u64, key: &str) -> Value {
    json!({ "sandboxID": id, "templateID": "tpl", "state": state, "metadata": {
        "managed_by": MANAGED_BY, "tenant_id": tenant, "agent_id": "a1", "lease_key": key,
        "max_until": max_until.to_string() } })
}

async fn app(server: &MockServer) -> axum::Router {
    let ctl = Controller::new(E2b::new(server.uri(), "k"), cfg());
    router(AppState { ctl: Arc::new(ctl), token: Arc::new(TOKEN.into()) })
}

async fn call(app: axum::Router, m: &str, uri: &str, body: Option<Value>, token: Option<&str>) -> (StatusCode, Value) {
    let mut b = Request::builder().method(m).uri(uri).header("content-type", "application/json");
    if let Some(t) = token {
        b = b.header("authorization", format!("Bearer {t}"));
    }
    let req = b.body(body.map(|v| Body::from(v.to_string())).unwrap_or_default()).expect("request");
    let res = app.oneshot(req).await.expect("response");
    let status = res.status();
    let bytes = res.into_body().collect().await.expect("body").to_bytes();
    (status, serde_json::from_slice(&bytes).unwrap_or(Value::Null))
}

async fn mock_list(server: &MockServer, tenant_filter: Option<&str>, items: Value) {
    let mut m = Mock::given(method("GET")).and(path("/v2/sandboxes"));
    if let Some(t) = tenant_filter {
        m = m.and(query_param("metadata", format!("managed_by={MANAGED_BY}&tenant_id={t}")));
    }
    m.respond_with(ResponseTemplate::new(200).set_body_json(items)).mount(server).await;
}

#[tokio::test]
async fn rejects_missing_or_wrong_token() {
    let server = MockServer::start().await;
    let (s, _) = call(app(&server).await, "GET", "/v1/leases?tenant_id=t1", None, None).await;
    assert_eq!(s, StatusCode::UNAUTHORIZED);
    let (s, _) = call(app(&server).await, "GET", "/v1/leases?tenant_id=t1", None, Some("nope")).await;
    assert_eq!(s, StatusCode::UNAUTHORIZED);
    let (s, _) = call(app(&server).await, "GET", "/health", None, None).await;
    assert_eq!(s, StatusCode::OK, "health needs no token");
}

#[tokio::test]
async fn lease_tags_tenant_caps_timeout_and_forwards_idempotency_key() {
    let server = MockServer::start().await;
    mock_list(&server, Some("t1"), json!([])).await;
    Mock::given(method("POST"))
        .and(path("/v2/sandboxes"))
        .and(header("X-API-Key", "k"))
        .and(header("Idempotency-Key", "job-1"))
        .and(body_partial_json(json!({ "templateID": "tpl", "timeout": 3600, "autoPause": false,
            "metadata": { "managed_by": MANAGED_BY, "tenant_id": "t1", "agent_id": "a1", "lease_key": "job-1" } })))
        .respond_with(ResponseTemplate::new(201).set_body_json(json!({ "sandboxID": "s1", "templateID": "tpl" })))
        .expect(1)
        .mount(&server)
        .await;
    let body = json!({ "tenant_id": "t1", "agent_id": "a1", "idempotency_key": "job-1", "max_seconds": 999_999 });
    let (s, v) = call(app(&server).await, "POST", "/v1/leases", Some(body), Some(TOKEN)).await;
    assert_eq!(s, StatusCode::CREATED, "{v}");
    assert_eq!(v["sandbox_id"], "s1");
    assert_eq!(v["tenant_id"], "t1");
    // max_seconds 999999 is clamped to the 7200 s lease cap; each E2B timeout is capped at 3600.
    let until = v["max_until"].as_u64().unwrap_or(0);
    assert!(until <= now() + 7200 && until >= now() + 7190, "max_until {until}");
}

#[tokio::test]
async fn retry_with_same_key_returns_existing_sandbox_without_creating() {
    let server = MockServer::start().await;
    mock_list(&server, Some("t1"), json!([sbx("s1", "t1", "running", now() + 600, "job-1")])).await;
    Mock::given(method("POST")).and(path("/v2/sandboxes")).respond_with(ResponseTemplate::new(201)).expect(0).mount(&server).await;
    let body = json!({ "tenant_id": "t1", "agent_id": "a1", "idempotency_key": "job-1" });
    let (s, v) = call(app(&server).await, "POST", "/v1/leases", Some(body), Some(TOKEN)).await;
    assert_eq!(s, StatusCode::CREATED);
    assert_eq!(v["sandbox_id"], "s1");
}

#[tokio::test]
async fn budget_is_checked_before_create() {
    let server = MockServer::start().await;
    let t = now() + 600;
    mock_list(&server, Some("t1"), json!([sbx("s1", "t1", "running", t, "k1"), sbx("s2", "t1", "running", t, "k2"),
        sbx("s3", "t1", "paused", t, "k3")])).await;
    Mock::given(method("POST")).and(path("/v2/sandboxes")).respond_with(ResponseTemplate::new(201)).expect(0).mount(&server).await;
    let body = json!({ "tenant_id": "t1", "agent_id": "a1", "idempotency_key": "job-9" });
    let (s, v) = call(app(&server).await, "POST", "/v1/leases", Some(body), Some(TOKEN)).await;
    assert_eq!(s, StatusCode::TOO_MANY_REQUESTS, "{v}");
    assert_eq!(v["error"], "budget_exceeded");
}

#[tokio::test]
async fn cannot_touch_another_tenants_sandbox() {
    let server = MockServer::start().await;
    Mock::given(method("GET")).and(path("/sandboxes/s1"))
        .respond_with(ResponseTemplate::new(200).set_body_json(sbx("s1", "t2", "running", now() + 600, "k")))
        .mount(&server).await;
    Mock::given(method("POST")).and(path("/sandboxes/s1/pause")).respond_with(ResponseTemplate::new(204)).expect(0).mount(&server).await;
    Mock::given(method("DELETE")).and(path("/sandboxes/s1")).respond_with(ResponseTemplate::new(204)).expect(0).mount(&server).await;
    let (s, _) = call(app(&server).await, "POST", "/v1/leases/s1/pause", Some(json!({ "tenant_id": "t1" })), Some(TOKEN)).await;
    assert_eq!(s, StatusCode::NOT_FOUND);
    let (s, _) = call(app(&server).await, "DELETE", "/v1/leases/s1?tenant_id=t1", None, Some(TOKEN)).await;
    assert_eq!(s, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn resume_past_budget_kills_instead() {
    let server = MockServer::start().await;
    Mock::given(method("GET")).and(path("/sandboxes/s1"))
        .respond_with(ResponseTemplate::new(200).set_body_json(sbx("s1", "t1", "paused", now() - 5, "k")))
        .mount(&server).await;
    Mock::given(method("DELETE")).and(path("/sandboxes/s1")).respond_with(ResponseTemplate::new(204)).expect(1).mount(&server).await;
    Mock::given(method("POST")).and(path("/v2/sandboxes/s1/connect")).respond_with(ResponseTemplate::new(201)).expect(0).mount(&server).await;
    let (s, v) = call(app(&server).await, "POST", "/v1/leases/s1/resume", Some(json!({ "tenant_id": "t1" })), Some(TOKEN)).await;
    assert_eq!(s, StatusCode::TOO_MANY_REQUESTS, "{v}");
}

#[tokio::test]
async fn resume_uses_remaining_budget_as_timeout() {
    let server = MockServer::start().await;
    Mock::given(method("GET")).and(path("/sandboxes/s1"))
        .respond_with(ResponseTemplate::new(200).set_body_json(sbx("s1", "t1", "paused", now() + 500, "k")))
        .mount(&server).await;
    mock_list(&server, Some("t1"), json!([sbx("s1", "t1", "paused", now() + 500, "k")])).await;
    Mock::given(method("POST")).and(path("/v2/sandboxes/s1/connect"))
        .respond_with(ResponseTemplate::new(201).set_body_json(json!({ "sandboxID": "s1", "templateID": "tpl" })))
        .expect(1).mount(&server).await;
    let (s, v) = call(app(&server).await, "POST", "/v1/leases/s1/resume", Some(json!({ "tenant_id": "t1" })), Some(TOKEN)).await;
    assert_eq!(s, StatusCode::OK, "{v}");
    assert_eq!(v["state"], "running");
    let reqs = server.received_requests().await.unwrap_or_default();
    let connect = reqs.iter().find(|r| r.url.path().ends_with("/connect")).expect("connect call");
    let t = serde_json::from_slice::<Value>(&connect.body).expect("json")["timeout"].as_u64().unwrap_or(0);
    assert!((495..=500).contains(&t), "timeout {t}");
}

#[tokio::test]
async fn reaper_kills_only_expired() {
    let server = MockServer::start().await;
    mock_list(&server, None, json!([sbx("old", "t1", "paused", now() - 1, "a"), sbx("new", "t2", "running", now() + 900, "b")])).await;
    Mock::given(method("DELETE")).and(path("/sandboxes/old")).respond_with(ResponseTemplate::new(204)).expect(1).mount(&server).await;
    Mock::given(method("DELETE")).and(path("/sandboxes/new")).respond_with(ResponseTemplate::new(204)).expect(0).mount(&server).await;
    let ctl = Controller::new(E2b::new(server.uri(), "k"), cfg());
    assert_eq!(ctl.reap().await.expect("reap"), vec!["old".to_string()]);
}

#[tokio::test]
async fn rejects_bad_ids() {
    let server = MockServer::start().await;
    let body = json!({ "tenant_id": "t1/../x", "agent_id": "a1", "idempotency_key": "Bad Key" });
    let (s, _) = call(app(&server).await, "POST", "/v1/leases", Some(body), Some(TOKEN)).await;
    assert_eq!(s, StatusCode::BAD_REQUEST);
}

/// Real E2B: lease -> list -> pause -> resume -> kill, using the cheap `base` template.
#[tokio::test]
#[ignore]
async fn live_lease_pause_resume_kill() {
    let _ = dotenvy::from_filename("../.env").or_else(|_| dotenvy::from_filename("../../.env"));
    let key = std::env::var("E2B_API_KEY").expect("E2B_API_KEY");
    let template = std::env::var("LIVE_TEMPLATE").unwrap_or_else(|_| "base".into());
    let ctl = Controller::new(E2b::new("https://api.e2b.app", key), Config { template, ..Config::default() });
    let tenant = format!("live-test-{}", now());
    let t0 = std::time::Instant::now();
    let lease = ctl
        .lease(LeaseRequest { tenant_id: tenant.clone(), agent_id: "a1".into(), idempotency_key: format!("live-{}", now()), max_seconds: Some(300) })
        .await
        .expect("lease");
    let t_lease = t0.elapsed();
    let id = lease.sandbox_id.clone();
    // Checks return errors instead of panicking, so the sandbox is always killed below.
    let result: Result<HashMap<&str, f64>, String> = async {
        // E2B's list is eventually consistent: a new sandbox can take a few seconds to appear.
        let t = std::time::Instant::now();
        let mut listed = Vec::new();
        for _ in 0..30 {
            listed = ctl.list(&tenant).await.map_err(|e| e.to_string())?;
            if !listed.is_empty() {
                break;
            }
            tokio::time::sleep(std::time::Duration::from_millis(500)).await;
        }
        let t_visible = t.elapsed();
        if listed.len() != 1 || listed[0].sandbox_id != id {
            return Err(format!("list: {listed:?}"));
        }
        if ctl.list("someone-else").await.map_err(|e| e.to_string())?.iter().any(|l| l.sandbox_id == id) {
            return Err("other tenant can see the sandbox".into());
        }
        let t = std::time::Instant::now();
        ctl.pause(&tenant, &id).await.map_err(|e| e.to_string())?;
        let t_pause = t.elapsed();
        let t = std::time::Instant::now();
        ctl.resume(&tenant, &id).await.map_err(|e| e.to_string())?;
        let t_resume = t.elapsed();
        Ok(HashMap::from([
            ("lease", t_lease.as_secs_f64()),
            ("visible_in_list", t_visible.as_secs_f64()),
            ("pause", t_pause.as_secs_f64()),
            ("resume", t_resume.as_secs_f64()),
        ]))
    }
    .await;
    let killed = ctl.kill(&tenant, &id).await;
    println!("LIVE timings (s): {:?}", result);
    result.expect("live flow");
    killed.expect("kill");
    assert!(ctl.list(&tenant).await.expect("list").is_empty());
}

// ---------------------------------------------------------------------------------------------
// RESULTS. Setup: rust:1-bookworm container on a Windows laptop (no MSVC linker on the host),
// home network (India), real E2B API, `base` template. n=1, so no p50/p95 yet.
// 2026-12-21: 9 mock tests pass; live lease -> list -> pause -> resume -> kill passes.
//   lease (create) 1.65 s | visible in list 0.53 s | pause 1.25 s | resume 1.47 s. clippy: 0 warnings.
//   The live test found 3 bugs the mocks could not: (1) `state` must be comma-separated, not
//   repeated (400); (2) an empty POST /pause needs Content-Length: 0 (411); (3) E2B's list is
//   eventually consistent right after create, so list-based budget/idempotency checks can race.
//   Fix for (3) before production: keep our own lease table in Postgres as the source of truth.
