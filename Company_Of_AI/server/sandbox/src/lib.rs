//! Sandbox controller: the only place that creates or destroys agent computers.
//!
//! It is a thin wrapper around E2B (no VMs here). What it adds on top of E2B:
//! - tenant isolation: every sandbox is tagged with `tenant_id`; a caller can only see or touch
//!   sandboxes of the tenant it names (CLAUDE.md rule 1);
//! - budgets enforced before acting: max running sandboxes per tenant, max running seconds per
//!   lease across pause/resume (rule 6);
//! - idempotent leases: same key -> same sandbox (rule 5);
//! - a reaper that kills sandboxes past their budget.
//!
//! Contract: `shared/sandbox.schema.json`. Types below mirror it by hand until codegen exists.

pub mod e2b;
pub mod http;

use std::collections::HashMap;
use std::time::{SystemTime, UNIX_EPOCH};

use serde::{Deserialize, Serialize};

pub use e2b::{E2b, Sbx};

pub const MANAGED_BY: &str = "ai-company-sandbox";

#[derive(Debug, thiserror::Error)]
pub enum Error {
    #[error("bad request: {0}")]
    BadRequest(String),
    #[error("not found")]
    NotFound,
    #[error("budget exceeded: {0}")]
    Budget(String),
    #[error("provider error {status}: {body}")]
    Provider { status: u16, body: String },
    #[error("http: {0}")]
    Http(#[from] reqwest::Error),
}

#[derive(Debug, Clone)]
pub struct Config {
    pub template: String,
    pub max_running_per_tenant: usize,
    /// Upper bound on a lease's total running time (across pauses).
    pub max_lease_seconds: u64,
    pub default_lease_seconds: u64,
    /// Longest single E2B timeout. Hobby plan: 1 h continuous runtime.
    pub provider_max_timeout: u64,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            template: "ai-company-agent-desktop".into(),
            max_running_per_tenant: 3,
            max_lease_seconds: 8 * 3600,
            default_lease_seconds: 3600,
            provider_max_timeout: 3600,
        }
    }
}

// ----- contract types (shared/sandbox.schema.json) -----
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct LeaseRequest {
    pub tenant_id: String,
    pub agent_id: String,
    pub idempotency_key: String,
    pub max_seconds: Option<u64>,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct TenantRef {
    pub tenant_id: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Lease {
    pub sandbox_id: String,
    pub tenant_id: String,
    pub agent_id: String,
    pub template: String,
    pub state: String,
    pub max_until: u64,
}

pub fn now() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

fn valid_id(s: &str) -> bool {
    !s.is_empty() && s.len() <= 64 && s.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
}

fn valid_key(s: &str) -> bool {
    !s.is_empty() && s.len() <= 255 && s.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-')
}

fn to_lease(s: &Sbx, state_override: Option<&str>) -> Lease {
    let m = |k: &str| s.metadata.get(k).cloned().unwrap_or_default();
    Lease {
        sandbox_id: s.sandbox_id.clone(),
        tenant_id: m("tenant_id"),
        agent_id: m("agent_id"),
        template: s.template_id.clone(),
        state: state_override.map(str::to_string).or_else(|| s.state.clone()).unwrap_or_else(|| "running".into()),
        max_until: m("max_until").parse().unwrap_or(0),
    }
}

pub struct Controller {
    pub e2b: E2b,
    pub cfg: Config,
}

impl Controller {
    pub fn new(e2b: E2b, cfg: Config) -> Self {
        Self { e2b, cfg }
    }

    async fn tenant_sandboxes(&self, tenant: &str) -> Result<Vec<Sbx>, Error> {
        self.e2b.list(&[("managed_by", MANAGED_BY), ("tenant_id", tenant)]).await
    }

    /// Fetch a sandbox only if it belongs to `tenant`. Another tenant's sandbox looks like 404.
    async fn owned(&self, tenant: &str, id: &str) -> Result<Sbx, Error> {
        if !valid_id(tenant) || !valid_id(id) {
            return Err(Error::BadRequest("invalid tenant_id or sandbox id".into()));
        }
        match self.e2b.get(id).await? {
            Some(s)
                if s.metadata.get("tenant_id").map(String::as_str) == Some(tenant)
                    && s.metadata.get("managed_by").map(String::as_str) == Some(MANAGED_BY) =>
            {
                Ok(s)
            }
            _ => Err(Error::NotFound),
        }
    }

    pub async fn lease(&self, req: LeaseRequest) -> Result<Lease, Error> {
        if !valid_id(&req.tenant_id) || !valid_id(&req.agent_id) {
            return Err(Error::BadRequest("tenant_id/agent_id: 1-64 of [A-Za-z0-9_-]".into()));
        }
        if !valid_key(&req.idempotency_key) {
            return Err(Error::BadRequest("idempotency_key: 1-255 of [a-z0-9-]".into()));
        }
        let existing = self.tenant_sandboxes(&req.tenant_id).await?;
        // Idempotent retry: same key already produced a sandbox -> return it, don't count it twice.
        if let Some(s) = existing.iter().find(|s| s.metadata.get("lease_key") == Some(&req.idempotency_key)) {
            return Ok(to_lease(s, None));
        }
        let running = existing.iter().filter(|s| s.state.as_deref() != Some("paused")).count();
        if running >= self.cfg.max_running_per_tenant {
            return Err(Error::Budget(format!(
                "tenant has {running} running sandboxes (max {})",
                self.cfg.max_running_per_tenant
            )));
        }
        let secs = req.max_seconds.unwrap_or(self.cfg.default_lease_seconds).clamp(60, self.cfg.max_lease_seconds);
        let max_until = now() + secs;
        let metadata = HashMap::from([
            ("managed_by".to_string(), MANAGED_BY.to_string()),
            ("tenant_id".to_string(), req.tenant_id.clone()),
            ("agent_id".to_string(), req.agent_id.clone()),
            ("lease_key".to_string(), req.idempotency_key.clone()),
            ("max_until".to_string(), max_until.to_string()),
        ]);
        let timeout = secs.min(self.cfg.provider_max_timeout);
        let s = self.e2b.create(&self.cfg.template, timeout, &metadata, &req.idempotency_key).await?;
        tracing::info!(tenant = %req.tenant_id, agent = %req.agent_id, sandbox = %s.sandbox_id, secs, "leased");
        let mut lease = to_lease(&s, Some("running"));
        // Create responses may omit metadata; we know what we sent.
        lease.tenant_id = req.tenant_id;
        lease.agent_id = req.agent_id;
        lease.max_until = max_until;
        Ok(lease)
    }

    pub async fn list(&self, tenant: &str) -> Result<Vec<Lease>, Error> {
        if !valid_id(tenant) {
            return Err(Error::BadRequest("invalid tenant_id".into()));
        }
        Ok(self.tenant_sandboxes(tenant).await?.iter().map(|s| to_lease(s, None)).collect())
    }

    pub async fn pause(&self, tenant: &str, id: &str) -> Result<Lease, Error> {
        let s = self.owned(tenant, id).await?;
        self.e2b.pause(id).await?;
        tracing::info!(tenant, sandbox = id, "paused");
        Ok(to_lease(&s, Some("paused")))
    }

    /// Resume only within the lease's remaining budget; a lease past its budget is killed instead.
    pub async fn resume(&self, tenant: &str, id: &str) -> Result<Lease, Error> {
        let s = self.owned(tenant, id).await?;
        let lease = to_lease(&s, None);
        let left = lease.max_until.saturating_sub(now());
        if left < 30 {
            self.e2b.kill(id).await?;
            tracing::warn!(tenant, sandbox = id, "resume refused: lease budget used up; killed");
            return Err(Error::Budget("lease running-time budget used up; sandbox killed".into()));
        }
        if s.state.as_deref() == Some("paused") {
            let running = self
                .tenant_sandboxes(tenant)
                .await?
                .iter()
                .filter(|x| x.state.as_deref() != Some("paused"))
                .count();
            if running >= self.cfg.max_running_per_tenant {
                return Err(Error::Budget(format!("tenant has {running} running sandboxes")));
            }
        }
        self.e2b.connect(id, left.min(self.cfg.provider_max_timeout)).await?;
        tracing::info!(tenant, sandbox = id, left, "resumed");
        Ok(Lease { state: "running".into(), ..lease })
    }

    pub async fn kill(&self, tenant: &str, id: &str) -> Result<Lease, Error> {
        let s = self.owned(tenant, id).await?;
        self.e2b.kill(id).await?;
        tracing::info!(tenant, sandbox = id, "killed");
        Ok(to_lease(&s, Some("killed")))
    }

    /// Kill every managed sandbox (running or paused) whose lease budget has run out.
    pub async fn reap(&self) -> Result<Vec<String>, Error> {
        let t = now();
        let mut killed = Vec::new();
        for s in self.e2b.list(&[("managed_by", MANAGED_BY)]).await? {
            let until: u64 = s.metadata.get("max_until").and_then(|v| v.parse().ok()).unwrap_or(0);
            if until <= t {
                self.e2b.kill(&s.sandbox_id).await?;
                tracing::info!(sandbox = %s.sandbox_id, "reaped: past max_until");
                killed.push(s.sandbox_id);
            }
        }
        Ok(killed)
    }
}
