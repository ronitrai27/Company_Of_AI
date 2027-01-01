//! What the caller gets when a call does not work. `message` is safe to show to a model: it never holds a key.

use axum::Json;
use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};
use serde_json::json;

#[derive(Debug, thiserror::Error)]
pub enum Error {
    #[error("{0}")]
    BadRequest(String),
    #[error("bad token")]
    Unauthorized,
    #[error("{0}")]
    Refused(String),
    #[error("{0}")]
    OverBudget(String),
    /// The founder has to accept it first. It waits for at most this long.
    #[error("this waits for the founder to accept it")]
    NeedsApproval { seconds: f64 },
    #[error("this call is still running")]
    InProgress,
    #[error("{0}")]
    Provider(String),
    /// The app was asked to change something and gave no clear answer. It may have happened.
    #[error("{0}")]
    Unsure(String),
    /// The provider did its work and charged us, but what came back is no use.
    #[error("{why}")]
    Paid { usd: f64, why: Box<Error> },
    #[error("database: {0}")]
    Database(#[from] sqlx::Error),
    #[error("internal: {0}")]
    Internal(String),
}

impl Error {
    pub fn paid(usd: f64, why: Error) -> Self {
        Error::Paid { usd, why: Box::new(why) }
    }

    /// What the failed call still cost. Mostly nothing.
    pub fn usd(&self) -> f64 {
        if let Error::Paid { usd, .. } = self { *usd } else { 0.0 }
    }

    fn status_and_name(&self) -> (StatusCode, &'static str) {
        match self {
            Error::BadRequest(_) => (StatusCode::BAD_REQUEST, "bad_request"),
            Error::Unauthorized => (StatusCode::UNAUTHORIZED, "unauthorized"),
            Error::Refused(_) => (StatusCode::FORBIDDEN, "refused"),
            Error::OverBudget(_) => (StatusCode::TOO_MANY_REQUESTS, "over_budget"),
            Error::NeedsApproval { .. } => (StatusCode::CONFLICT, "needs_approval"),
            Error::InProgress => (StatusCode::CONFLICT, "in_progress"),
            Error::Provider(_) | Error::Unsure(_) => (StatusCode::BAD_GATEWAY, "provider_error"),
            Error::Paid { why, .. } => why.status_and_name(),
            Error::Database(_) | Error::Internal(_) => (StatusCode::INTERNAL_SERVER_ERROR, "internal"),
        }
    }
}

impl IntoResponse for Error {
    fn into_response(self) -> Response {
        let (status, name) = self.status_and_name();
        let message = if name == "internal" {
            tracing::error!(error = %self, "call failed");
            "something went wrong on our side".into()
        } else {
            self.to_string()
        };
        let mut body = json!({ "error": name, "message": message });
        if let Error::NeedsApproval { seconds } = self {
            body["wait_seconds"] = json!(seconds);
        }
        (status, Json(body)).into_response()
    }
}
