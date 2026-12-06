//! Health and readiness endpoints.

use axum::Json;
use serde::Serialize;
use utoipa::ToSchema;

#[derive(Serialize, ToSchema)]
pub struct HealthResponse {
    /// Service health status.
    pub status: &'static str,
    /// Service name.
    pub service: &'static str,
    /// Semantic version of the binary.
    pub version: &'static str,
}

/// Health check — returns 200 if the gateway is running.
#[utoipa::path(
    get,
    path = "/health",
    responses(
        (status = 200, description = "Service is healthy", body = HealthResponse)
    ),
    tag = "system"
)]
pub async fn health() -> Json<HealthResponse> {
    Json(HealthResponse {
        status: "healthy",
        service: "aos-gateway",
        version: env!("CARGO_PKG_VERSION"),
    })
}
