//! Minimal E2B platform API client (https://api.e2b.app, header `X-API-Key`).
//! Only the calls the controller needs: create, get, list, pause, connect (resume), kill.

use std::collections::HashMap;

use serde::{Deserialize, Serialize};

use crate::Error;

#[derive(Clone)]
pub struct E2b {
    http: reqwest::Client,
    base: String,
    key: String,
}

/// The fields we read from E2B's `Sandbox`, `SandboxDetail` and `ListedSandbox` objects.
#[derive(Debug, Clone, Deserialize)]
pub struct Sbx {
    #[serde(rename = "sandboxID")]
    pub sandbox_id: String,
    #[serde(rename = "templateID", default)]
    pub template_id: String,
    #[serde(default)]
    pub metadata: HashMap<String, String>,
    /// "running" | "paused". Absent on create/connect responses (they are running).
    #[serde(default)]
    pub state: Option<String>,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct NewSandbox<'a> {
    #[serde(rename = "templateID")]
    template_id: &'a str,
    timeout: u64,
    metadata: &'a HashMap<String, String>,
    auto_pause: bool,
}

impl E2b {
    pub fn new(base: impl Into<String>, key: impl Into<String>) -> Self {
        let http = reqwest::Client::builder()
            .timeout(std::time::Duration::from_secs(60))
            .build()
            .unwrap_or_default();
        Self { http, base: base.into().trim_end_matches('/').to_string(), key: key.into() }
    }

    fn req(&self, m: reqwest::Method, path: &str) -> reqwest::RequestBuilder {
        self.http.request(m, format!("{}{}", self.base, path)).header("X-API-Key", &self.key)
    }

    /// POST /v2/sandboxes. `idempotency_key` is forwarded so a retried create returns the same sandbox.
    pub async fn create(
        &self,
        template: &str,
        timeout_s: u64,
        metadata: &HashMap<String, String>,
        idempotency_key: &str,
    ) -> Result<Sbx, Error> {
        let body = NewSandbox { template_id: template, timeout: timeout_s, metadata, auto_pause: false };
        let r = self
            .req(reqwest::Method::POST, "/v2/sandboxes")
            .header("Idempotency-Key", idempotency_key)
            .json(&body)
            .send()
            .await?;
        json_or_err(r).await
    }

    /// GET /sandboxes/{id}; `None` when E2B says 404 (killed or never existed).
    pub async fn get(&self, id: &str) -> Result<Option<Sbx>, Error> {
        let r = self.req(reqwest::Method::GET, &format!("/sandboxes/{id}")).send().await?;
        if r.status() == reqwest::StatusCode::NOT_FOUND {
            return Ok(None);
        }
        json_or_err(r).await.map(Some)
    }

    /// GET /v2/sandboxes?metadata=k=v&..., following X-Next-Token pages. Returns running and paused.
    pub async fn list(&self, metadata: &[(&str, &str)]) -> Result<Vec<Sbx>, Error> {
        let meta = url::form_urlencoded::Serializer::new(String::new()).extend_pairs(metadata).finish();
        let mut out = Vec::new();
        let mut next: Option<String> = None;
        loop {
            // E2B wants `state` comma-separated (not repeated): found by the live test.
            let mut q: Vec<(&str, String)> =
                vec![("metadata", meta.clone()), ("limit", "100".into()), ("state", "running,paused".into())];
            if let Some(t) = &next {
                q.push(("nextToken", t.clone()));
            }
            let r = self.req(reqwest::Method::GET, "/v2/sandboxes").query(&q).send().await?;
            next = r
                .headers()
                .get("x-next-token")
                .and_then(|v| v.to_str().ok())
                .filter(|s| !s.is_empty())
                .map(str::to_string);
            let page: Vec<Sbx> = json_or_err(r).await?;
            let empty = page.is_empty();
            out.extend(page);
            if next.is_none() || empty {
                return Ok(out);
            }
        }
    }

    /// POST /sandboxes/{id}/pause. 409 (already paused) counts as success.
    pub async fn pause(&self, id: &str) -> Result<(), Error> {
        // Empty POST needs an explicit Content-Length or E2B's edge answers 411 (found by the live test).
        let r = self
            .req(reqwest::Method::POST, &format!("/sandboxes/{id}/pause"))
            .header(reqwest::header::CONTENT_LENGTH, "0")
            .send()
            .await?;
        ok_or_err(r, &[reqwest::StatusCode::CONFLICT]).await
    }

    /// POST /v2/sandboxes/{id}/connect: resumes a paused sandbox (201) or returns a running one (200).
    pub async fn connect(&self, id: &str, timeout_s: u64) -> Result<Sbx, Error> {
        let r = self
            .req(reqwest::Method::POST, &format!("/v2/sandboxes/{id}/connect"))
            .json(&serde_json::json!({ "timeout": timeout_s }))
            .send()
            .await?;
        json_or_err(r).await
    }

    /// DELETE /sandboxes/{id}. 404 (already gone) counts as success.
    pub async fn kill(&self, id: &str) -> Result<(), Error> {
        let r = self.req(reqwest::Method::DELETE, &format!("/sandboxes/{id}")).send().await?;
        ok_or_err(r, &[reqwest::StatusCode::NOT_FOUND]).await
    }
}

async fn json_or_err<T: for<'de> Deserialize<'de>>(r: reqwest::Response) -> Result<T, Error> {
    let status = r.status();
    if status.is_success() {
        return Ok(r.json::<T>().await?);
    }
    Err(Error::Provider { status: status.as_u16(), body: r.text().await.unwrap_or_default() })
}

async fn ok_or_err(r: reqwest::Response, also_ok: &[reqwest::StatusCode]) -> Result<(), Error> {
    let status = r.status();
    if status.is_success() || also_ok.contains(&status) {
        return Ok(());
    }
    Err(Error::Provider { status: status.as_u16(), body: r.text().await.unwrap_or_default() })
}
