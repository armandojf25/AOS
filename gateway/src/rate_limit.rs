//! Rate limiting middleware using the token-bucket algorithm.
//!
//! Applies a global rate limit to all API requests. The limit is configured
//! via `AOS_RATE_LIMIT_RPS` (default: 50 requests/second) and
//! `AOS_RATE_LIMIT_BURST` (default: 100 requests burst).
//!
//! Uses the `governor` crate for a lock-free, atomic rate limiter.

use axum::{
    extract::Request,
    http::StatusCode,
    middleware::Next,
    response::{IntoResponse, Response},
    Json,
};
use governor::{
    clock::DefaultClock,
    state::{InMemoryState, NotKeyed},
    Quota, RateLimiter,
};
use std::num::NonZeroU32;
use std::sync::Arc;

use crate::error::ApiErrorBody;

/// Type alias for the governor rate limiter.
pub type GlobalLimiter = Arc<RateLimiter<NotKeyed, InMemoryState, DefaultClock>>;

/// Create a new rate limiter from environment configuration.
///
/// Defaults: 50 requests/second with burst of 100.
pub fn create_limiter() -> GlobalLimiter {
    let rps: u32 = std::env::var("AOS_RATE_LIMIT_RPS")
        .ok()
        .and_then(|s| s.parse().ok())
        .unwrap_or(50);

    let burst: u32 = std::env::var("AOS_RATE_LIMIT_BURST")
        .ok()
        .and_then(|s| s.parse().ok())
        .unwrap_or(100);

    let quota = Quota::per_second(NonZeroU32::new(rps).unwrap_or(NonZeroU32::new(50).unwrap()))
        .allow_burst(NonZeroU32::new(burst).unwrap_or(NonZeroU32::new(100).unwrap()));

    Arc::new(RateLimiter::direct(quota))
}

/// Axum middleware: enforces the global rate limit.
///
/// Returns 429 Too Many Requests when the limit is exceeded.
/// Health and docs endpoints are exempt.
pub async fn rate_limit_middleware(request: Request, next: Next) -> Response {
    let path = request.uri().path();

    // Exempt health, docs, and swagger from rate limiting
    if path == "/health"
        || path.starts_with("/swagger-ui")
        || path.starts_with("/api-docs")
    {
        return next.run(request).await;
    }

    // Extract the limiter from request extensions
    let limiter = request
        .extensions()
        .get::<GlobalLimiter>()
        .cloned();

    if let Some(limiter) = limiter {
        if limiter.check().is_err() {
            return (
                StatusCode::TOO_MANY_REQUESTS,
                Json(ApiErrorBody {
                    error: "rate limit exceeded".into(),
                    code: "RATE_LIMITED",
                    details: Some("too many requests — please retry after a short delay".into()),
                }),
            )
                .into_response();
        }
    }

    next.run(request).await
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn limiter_allows_requests_within_quota() {
        let limiter = create_limiter();
        // Should allow at least `burst` requests immediately
        for _ in 0..100 {
            assert!(limiter.check().is_ok());
        }
    }

    #[test]
    fn limiter_rejects_after_burst_exhausted() {
        // Tiny limiter: 1 req/sec, burst of 1
        let quota = Quota::per_second(NonZeroU32::new(1).unwrap())
            .allow_burst(NonZeroU32::new(1).unwrap());
        let limiter = RateLimiter::direct(quota);

        // First request succeeds
        assert!(limiter.check().is_ok());
        // Second should be rate-limited
        assert!(limiter.check().is_err());
    }
}
