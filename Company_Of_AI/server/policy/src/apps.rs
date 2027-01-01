//! Runs a tool of a connected app (Gmail, Notion, ...) through Composio, which holds the company's logins.
//! The tenant is Composio's "user", as in client/src/modules/connections/server.ts, so one company can
//! never reach the accounts of another.

use std::time::Duration;

use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use uuid::Uuid;

use crate::error::Error;

pub struct Apps {
    pub http: reqwest::Client,
    pub url: String,
    pub key: String,
}

#[derive(Deserialize)]
struct Reply {
    successful: bool,
    #[serde(default)]
    data: Value,
    error: Option<String>,
}

/// Which apps the company has connected at this moment, by Composio's name for them ("gmail").
#[derive(Debug, Default, Serialize)]
pub struct Linked {
    pub connected: Vec<String>,
    /// Worked before, but the app wants a new login.
    pub expired: Vec<String>,
}

#[derive(Deserialize)]
struct Accounts {
    items: Vec<Account>,
}

#[derive(Deserialize)]
struct Account {
    status: String,
    toolkit: Toolkit,
}

#[derive(Deserialize)]
struct Toolkit {
    slug: String,
}

impl Apps {
    /// The same reading of the accounts as `connectionsFrom` in client/src/modules/connections/apps.ts.
    pub async fn linked(&self, tenant: Uuid) -> Result<Linked, Error> {
        if self.key.is_empty() {
            return Ok(Linked::default()); // without a key nothing can be connected
        }
        let failed = |e: reqwest::Error| Error::Provider(format!("could not look up the connected apps: {}", e.without_url()));
        let accounts: Accounts = self
            .http
            .get(format!("{}/connected_accounts?user_ids={tenant}&limit=100", self.url))
            .header("x-api-key", &self.key)
            .timeout(Duration::from_secs(10))
            .send()
            .await
            .and_then(|reply| reply.error_for_status())
            .map_err(failed)?
            .json()
            .await
            .map_err(failed)?;
        let with = |wanted: &[&str]| -> Vec<String> {
            let mut slugs: Vec<String> =
                accounts.items.iter().filter(|a| wanted.contains(&a.status.as_str())).map(|a| a.toolkit.slug.clone()).collect();
            slugs.sort();
            slugs.dedup();
            slugs
        };
        let connected = with(&["ACTIVE"]);
        let mut expired = with(&["EXPIRED", "INACTIVE"]);
        expired.retain(|slug| !connected.contains(slug));
        Ok(Linked { connected, expired })
    }

    pub async fn run(&self, tenant: Uuid, tool: &str, args: &Value) -> Result<Value, Error> {
        if self.key.is_empty() {
            return Err(Error::Provider("COMPOSIO_API_KEY is not set".into()));
        }
        let failed = |why: String| Error::Provider(format!("the app did not do it: {why}"));
        let unsure = |why: String| Error::Unsure(format!("the app gave no clear answer: {why}"));
        let reply = self
            .http
            .post(format!("{}/tools/execute/{tool}", self.url))
            .header("x-api-key", &self.key)
            .timeout(Duration::from_secs(60))
            .json(&json!({ "user_id": tenant, "arguments": args }))
            .send()
            .await
            // no connection: it never arrived. Anything else, such as a timeout: it may have
            .map_err(|e| if e.is_connect() { failed(e.without_url().to_string()) } else { unsure(e.without_url().to_string()) })?;
        let status = reply.status();
        if !status.is_success() {
            // Composio explains itself here, for example "no connected account": useful for us, too much for a model
            let body = reply.text().await.unwrap_or_default();
            tracing::warn!(tool, %status, body, "composio");
            let why = format!("Composio said {status}. Is the app connected?");
            return Err(if status.is_server_error() { unsure(why) } else { failed(why) });
        }
        let reply: Reply = reply.json().await.map_err(|e| unsure(e.without_url().to_string()))?;
        if !reply.successful {
            let why: String = reply.error.unwrap_or_default().chars().take(600).collect();
            return Err(failed(why));
        }
        if reply.data.get("success") == Some(&Value::Bool(false)) {
            // Composio says "successful" for these: the call arrived, but the app did nothing
            let why = ["error", "message", "summary"].iter().find_map(|name| reply.data.get(*name)?.as_str()).unwrap_or("no reason given");
            return Err(failed(why.chars().take(600).collect()));
        }
        Ok(reply.data)
    }
}
