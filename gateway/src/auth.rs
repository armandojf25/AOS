//! JWT authentication middleware for the AOS gateway.
//!
//! When `AOS_JWT_SECRET` is set, all `/api/v1/*` routes require a valid
//! `Authorization: Bearer <token>` header. When unset, authentication
//! is bypassed (local development mode).
//!
//! Tokens are HMAC-SHA256 signed and must include `sub` (subject/user)
//! and `exp` (expiration) claims.

use axum::{
    Json,
    extract::Request,
    http::{StatusCode, header},
    middleware::Next,
    response::{IntoResponse, Response},
};
use jsonwebtoken::{DecodingKey, EncodingKey, Header, Validation, decode, encode};
use serde::{Deserialize, Serialize};

use crate::error::ApiErrorBody;

/// JWT claims embedded in every token.
#[derive(Debug, Serialize, Deserialize, Clone)]
pub struct Claims {
    /// Subject — user or service identifier.
    pub sub: String,
    /// Expiration time (Unix timestamp).
    pub exp: usize,
    /// Issued-at time (Unix timestamp).
    pub iat: usize,
    /// Audience — always "aos-gateway".
    pub aud: String,
}

/// Read the JWT secret from the environment. Returns `None` when unset,
/// which disables authentication (local dev mode).
fn jwt_secret() -> Option<String> {
    std::env::var("AOS_JWT_SECRET")
        .ok()
        .filter(|s| !s.is_empty())
}

/// Axum middleware: validates JWT on `/api/v1/*` routes.
///
/// Skips validation when `AOS_JWT_SECRET` is not set (dev mode).
/// TODO: per-route auth scopes (read-only vs admin)
pub async fn require_auth(request: Request, next: Next) -> Response {
    let path = request.uri().path();

    // Always allow health, docs, and swagger
    if path == "/health" || path.starts_with("/swagger-ui") || path.starts_with("/api-docs") {
        return next.run(request).await;
    }

    let secret = match jwt_secret() {
        Some(s) => s,
        None => {
            // No secret configured — auth disabled (dev mode)
            return next.run(request).await;
        }
    };

    // Extract Bearer token from Authorization header
    let token = request
        .headers()
        .get(header::AUTHORIZATION)
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.strip_prefix("Bearer "));

    let token = match token {
        Some(t) => t,
        None => {
            return (
                StatusCode::UNAUTHORIZED,
                Json(ApiErrorBody {
                    error: "missing or malformed Authorization header".into(),
                    code: "UNAUTHORIZED",
                    details: Some("expected: Authorization: Bearer <token>".into()),
                }),
            )
                .into_response();
        }
    };

    // Validate the token
    let mut validation = Validation::default();
    validation.set_audience(&["aos-gateway"]);

    match decode::<Claims>(
        token,
        &DecodingKey::from_secret(secret.as_bytes()),
        &validation,
    ) {
        Ok(_token_data) => next.run(request).await,
        Err(e) => (
            StatusCode::UNAUTHORIZED,
            Json(ApiErrorBody {
                error: "invalid token".into(),
                code: "UNAUTHORIZED",
                details: Some(e.to_string()),
            }),
        )
            .into_response(),
    }
}

/// Generate a JWT token for a given subject. Utility for tests and CLI tooling.
pub fn generate_token(sub: &str, secret: &str, ttl_secs: u64) -> Result<String, String> {
    let now = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap()
        .as_secs() as usize;

    let claims = Claims {
        sub: sub.to_string(),
        exp: now + ttl_secs as usize,
        iat: now,
        aud: "aos-gateway".to_string(),
    };

    encode(
        &Header::default(),
        &claims,
        &EncodingKey::from_secret(secret.as_bytes()),
    )
    .map_err(|e| e.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    const TEST_SECRET: &str = "test-secret-key-for-unit-tests-only";

    #[test]
    fn generate_and_validate_token() {
        let token = generate_token("test-user", TEST_SECRET, 3600).unwrap();
        assert!(!token.is_empty());

        let mut validation = Validation::default();
        validation.set_audience(&["aos-gateway"]);

        let data = decode::<Claims>(
            &token,
            &DecodingKey::from_secret(TEST_SECRET.as_bytes()),
            &validation,
        )
        .unwrap();

        assert_eq!(data.claims.sub, "test-user");
        assert_eq!(data.claims.aud, "aos-gateway");
    }

    #[test]
    fn reject_expired_token() {
        let now = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_secs() as usize;

        let claims = Claims {
            sub: "expired-user".into(),
            exp: now - 100, // already expired
            iat: now - 200,
            aud: "aos-gateway".into(),
        };

        let token = encode(
            &Header::default(),
            &claims,
            &EncodingKey::from_secret(TEST_SECRET.as_bytes()),
        )
        .unwrap();

        let mut validation = Validation::default();
        validation.set_audience(&["aos-gateway"]);

        let result = decode::<Claims>(
            &token,
            &DecodingKey::from_secret(TEST_SECRET.as_bytes()),
            &validation,
        );
        assert!(result.is_err());
    }

    #[test]
    fn reject_wrong_audience() {
        let now = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_secs() as usize;

        let claims = Claims {
            sub: "user".into(),
            exp: now + 3600,
            iat: now,
            aud: "wrong-audience".into(),
        };

        let token = encode(
            &Header::default(),
            &claims,
            &EncodingKey::from_secret(TEST_SECRET.as_bytes()),
        )
        .unwrap();

        let mut validation = Validation::default();
        validation.set_audience(&["aos-gateway"]);

        let result = decode::<Claims>(
            &token,
            &DecodingKey::from_secret(TEST_SECRET.as_bytes()),
            &validation,
        );
        assert!(result.is_err());
    }

    #[test]
    fn reject_wrong_secret() {
        let token = generate_token("user", TEST_SECRET, 3600).unwrap();

        let mut validation = Validation::default();
        validation.set_audience(&["aos-gateway"]);

        let result = decode::<Claims>(
            &token,
            &DecodingKey::from_secret(b"wrong-secret"),
            &validation,
        );
        assert!(result.is_err());
    }
}
