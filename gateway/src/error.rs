//! Gateway error types. Maps domain errors to HTTP status codes.

use axum::{
    http::StatusCode,
    response::{IntoResponse, Response},
    Json,
};
use serde::Serialize;
use utoipa::ToSchema;

/// Structured error response returned to API clients.
#[derive(Debug, Serialize, ToSchema)]
pub struct ApiErrorBody {
    pub error: String,
    pub code: &'static str,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub details: Option<String>,
}

/// All possible errors the gateway can produce.
#[derive(Debug, thiserror::Error)]
pub enum ApiError {
    /// NATS publish or subscribe failed.
    #[error("messaging error: {0}")]
    Nats(String),

    /// A NATS KV lookup found no entry.
    #[error("task {0} not found")]
    TaskNotFound(String),

    /// Request body failed validation.
    #[error("invalid request: {0}")]
    BadRequest(String),

    /// A JetStream ack was not confirmed.
    #[error("enqueue failed: {0}")]
    EnqueueFailed(String),

    /// Catch-all for unexpected internal errors.
    #[error("internal error: {0}")]
    Internal(String),
}

impl IntoResponse for ApiError {
    fn into_response(self) -> Response {
        let (status, code) = match &self {
            ApiError::Nats(_) => (StatusCode::BAD_GATEWAY, "NATS_ERROR"),
            ApiError::TaskNotFound(_) => (StatusCode::NOT_FOUND, "TASK_NOT_FOUND"),
            ApiError::BadRequest(_) => (StatusCode::BAD_REQUEST, "BAD_REQUEST"),
            ApiError::EnqueueFailed(_) => (StatusCode::INTERNAL_SERVER_ERROR, "ENQUEUE_FAILED"),
            ApiError::Internal(_) => (StatusCode::INTERNAL_SERVER_ERROR, "INTERNAL_ERROR"),
        };

        let body = ApiErrorBody {
            error: self.to_string(),
            code,
            details: None,
        };

        (status, Json(body)).into_response()
    }
}

/// Convert from `async_nats::Error` (the type returned by most NATS ops).
impl From<async_nats::Error> for ApiError {
    fn from(e: async_nats::Error) -> Self {
        ApiError::Nats(e.to_string())
    }
}

/// Blanket conversion from anyhow — not ideal but keeps things simple for now
impl From<anyhow::Error> for ApiError {
    fn from(e: anyhow::Error) -> Self {
        ApiError::Internal(e.to_string())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn error_display_messages() {
        let e = ApiError::TaskNotFound("abc-123".into());
        assert_eq!(e.to_string(), "task abc-123 not found");

        let e = ApiError::Nats("connection refused".into());
        assert_eq!(e.to_string(), "messaging error: connection refused");

        let e = ApiError::BadRequest("missing query field".into());
        assert_eq!(e.to_string(), "invalid request: missing query field");
    }

    #[test]
    fn error_serializes_to_json() {
        let body = ApiErrorBody {
            error: "task xyz not found".into(),
            code: "TASK_NOT_FOUND",
            details: None,
        };
        let json = serde_json::to_value(&body).unwrap();
        assert_eq!(json["code"], "TASK_NOT_FOUND");
        assert_eq!(json["error"], "task xyz not found");
        // `details: None` is omitted by skip_serializing_if
        assert!(json.get("details").is_none());
    }

    #[test]
    fn error_includes_details_when_present() {
        let body = ApiErrorBody {
            error: "bad request".into(),
            code: "BAD_REQUEST",
            details: Some("missing field: query".into()),
        };
        let json = serde_json::to_value(&body).unwrap();
        assert_eq!(json["details"], "missing field: query");
    }
}
