//! Checks the short-lived token Better Auth gives the browser (contract: shared/auth-token.schema.json).
//!
//! Better Auth signs with a private key. We only fetch the matching public keys, so the gateway can
//! check a token without calling the web app or the database, and can never create one.

use std::time::{Duration, Instant};

use axum::extract::FromRequestParts;
use axum::http::{header::AUTHORIZATION, request::Parts};
use jsonwebtoken::{Algorithm, DecodingKey, Validation, decode, decode_header, jwk::JwkSet};
use serde::{Deserialize, Serialize};
use tokio::sync::Mutex;
use uuid::Uuid;

use crate::{error::Error, routes::App};

const AUDIENCE: &str = "aikya-gateway";
/// A token signed by a key we don't know makes us fetch the keys again, but not more often than this.
const REFETCH_AFTER: Duration = Duration::from_secs(30);

/// Who is calling. A handler that takes a `User` can only be reached with a valid token.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct User {
    #[serde(rename(deserialize = "sub"))]
    pub id: Uuid,
    pub tenant_id: Uuid,
    pub guest: bool,
}

pub struct TokenChecker {
    keys_url: String,
    issuer: String,
    keys: Mutex<Option<CachedKeys>>,
}

struct CachedKeys {
    set: JwkSet,
    fetched: Instant,
}

impl TokenChecker {
    /// `issuer`: the web app's public address, which it writes into every token.
    /// `keys_url`: where we fetch its public keys.
    pub fn new(issuer: String, keys_url: String) -> Self {
        Self { issuer, keys_url, keys: Mutex::new(None) }
    }

    pub async fn check(&self, token: &str) -> Result<User, Error> {
        let key_id = decode_header(token)?.kid.ok_or(Error::Unauthorized)?;
        let key = self.public_key(&key_id).await?;

        let mut rules = Validation::new(Algorithm::EdDSA);
        rules.set_audience(&[AUDIENCE]);
        rules.set_issuer(&[&self.issuer]);
        rules.set_required_spec_claims(&["exp", "aud", "iss", "sub"]);
        Ok(decode::<User>(token, &key, &rules)?.claims)
    }

    async fn public_key(&self, key_id: &str) -> Result<DecodingKey, Error> {
        let mut keys = self.keys.lock().await;

        let refetch = match keys.as_ref() {
            None => true,
            Some(cached) => cached.set.find(key_id).is_none() && cached.fetched.elapsed() > REFETCH_AFTER,
        };
        if refetch {
            let set = reqwest::get(&self.keys_url).await?.error_for_status()?.json().await?;
            *keys = Some(CachedKeys { set, fetched: Instant::now() });
        }

        let key = keys.as_ref().and_then(|cached| cached.set.find(key_id)).ok_or(Error::Unauthorized)?;
        Ok(DecodingKey::from_jwk(key)?)
    }
}

/// Lets handlers ask for a `User` like any other argument.
impl FromRequestParts<App> for User {
    type Rejection = Error;

    async fn from_request_parts(parts: &mut Parts, app: &App) -> Result<Self, Error> {
        let header = parts.headers.get(AUTHORIZATION).ok_or(Error::Unauthorized)?;
        let token = header.to_str().ok().and_then(|h| h.strip_prefix("Bearer ")).ok_or(Error::Unauthorized)?;
        app.tokens.check(token).await
    }
}
