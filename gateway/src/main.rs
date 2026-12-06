//! AOS Gateway — high-performance Rust API gateway.
//!
//! Features:
//! - REST API (Axum) with OpenAPI/Swagger
//! - gRPC service (Tonic) for internal service-to-service calls
//! - JWT authentication (opt-in via `AOS_JWT_SECRET`)
//! - Rate limiting (governor, token-bucket)
//! - NATS JetStream + KV integration
//! - SSE real-time event streaming

use aos_gateway::auth;
use aos_gateway::error;
use aos_gateway::rate_limit;
use aos_gateway::routes::{agents, costs, health, tasks};
use aos_gateway::state::AppState;

use axum::{
    middleware,
    routing::{get, post},
    Extension, Router,
};
use std::net::SocketAddr;
use std::sync::Arc;
use tower_http::cors::CorsLayer;
use tower_http::trace::TraceLayer;
use utoipa::OpenApi;
use utoipa_swagger_ui::SwaggerUi;

#[derive(OpenApi)]
#[openapi(
    info(
        title = "AOS — Agent Orchestration System",
        version = "0.1.0",
        description = "High-performance multi-agent orchestration API. \
            Rust gateway backed by NATS JetStream, LangGraph Python agents, \
            and real-time SSE event streaming.",
        license(name = "MIT"),
    ),
    paths(
        health::health,
        tasks::create_task,
        tasks::get_task,
        agents::list_agents,
        costs::get_costs,
    ),
    components(schemas(
        health::HealthResponse,
        tasks::CreateTaskRequest,
        tasks::CreateTaskResponse,
        tasks::TaskStatusResponse,
        agents::AgentInfo,
        agents::AgentsListResponse,
        costs::CostSummary,
        costs::AgentCost,
        costs::ModelCost,
        error::ApiErrorBody,
    )),
    tags(
        (name = "system", description = "Health and readiness"),
        (name = "tasks", description = "Task lifecycle: create, monitor, stream"),
        (name = "agents", description = "Agent discovery and status"),
        (name = "costs", description = "Token usage and cost accounting"),
    ),
)]
struct ApiDoc;

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    tracing_subscriber::fmt()
        .with_env_filter(
            tracing_subscriber::EnvFilter::try_from_default_env()
                .unwrap_or_else(|_| "aos_gateway=debug,tower_http=debug".into()),
        )
        .json()
        .init();

    let nats_url =
        std::env::var("NATS_URL").unwrap_or_else(|_| "nats://localhost:4222".to_string());
    let port: u16 = std::env::var("PORT")
        .unwrap_or_else(|_| "8080".into())
        .parse()?;

    tracing::info!(nats_url = %nats_url, "Connecting to NATS");
    let app_state = Arc::new(AppState::new(&nats_url).await?);
    tracing::info!("Connected to NATS");

    // Rate limiter (shared across all requests)
    let limiter = rate_limit::create_limiter();

    let app = Router::new()
        // Health
        .route("/health", get(health::health))
        // API v1
        .route("/api/v1/tasks", post(tasks::create_task))
        .route("/api/v1/tasks/{id}", get(tasks::get_task))
        .route("/api/v1/tasks/{id}/stream", get(tasks::stream_task_events))
        .route("/api/v1/agents", get(agents::list_agents))
        .route("/api/v1/costs", get(costs::get_costs))
        // OpenAPI + Swagger UI
        .merge(SwaggerUi::new("/swagger-ui").url("/api-docs/openapi.json", ApiDoc::openapi()))
        // Middleware: rate limiting → JWT auth → tracing → CORS
        .layer(middleware::from_fn(rate_limit::rate_limit_middleware))
        .layer(middleware::from_fn(auth::require_auth))
        .layer(Extension(limiter))
        .layer(CorsLayer::permissive())
        .layer(TraceLayer::new_for_http())
        .with_state(app_state);

    let addr = SocketAddr::from(([0, 0, 0, 0], port));
    tracing::info!("AOS Gateway listening on {addr}");
    tracing::info!(
        "  Swagger UI: http://{addr}/swagger-ui",
    );
    tracing::info!(
        "  Auth: {}",
        if std::env::var("AOS_JWT_SECRET").is_ok() { "JWT enabled" } else { "disabled (set AOS_JWT_SECRET to enable)" }
    );

    let listener = tokio::net::TcpListener::bind(addr).await?;
    axum::serve(listener, app).await?;

    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::{Request, StatusCode};
    use tower::ServiceExt;

    fn test_router() -> Router {
        Router::new().route("/health", get(health::health))
    }

    #[tokio::test]
    async fn health_returns_ok() {
        let app = test_router();
        let response = app
            .oneshot(
                Request::builder()
                    .uri("/health")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::OK);

        let body = axum::body::to_bytes(response.into_body(), 1024)
            .await
            .unwrap();
        let json: serde_json::Value = serde_json::from_slice(&body).unwrap();
        assert_eq!(json["status"], "healthy");
        assert_eq!(json["service"], "aos-gateway");
    }

    #[tokio::test]
    async fn health_returns_correct_version() {
        let app = test_router();
        let response = app
            .oneshot(
                Request::builder()
                    .uri("/health")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        let body = axum::body::to_bytes(response.into_body(), 1024)
            .await
            .unwrap();
        let json: serde_json::Value = serde_json::from_slice(&body).unwrap();
        assert_eq!(json["version"], env!("CARGO_PKG_VERSION"));
    }

    // ── Error type unit tests ──────────────────────────────────

    #[test]
    fn error_type_display() {
        use error::ApiError;
        let e = ApiError::TaskNotFound("abc".into());
        assert_eq!(e.to_string(), "task abc not found");

        let e = ApiError::BadRequest("empty query".into());
        assert_eq!(e.to_string(), "invalid request: empty query");
    }

    #[test]
    fn error_type_serialization() {
        use error::ApiErrorBody;
        let body = ApiErrorBody {
            error: "not found".into(),
            code: "TASK_NOT_FOUND",
            details: None,
        };
        let json = serde_json::to_value(&body).unwrap();
        assert_eq!(json["code"], "TASK_NOT_FOUND");
        assert_eq!(json["error"], "not found");
    }

    // ── Agents endpoint (stateless — no NATS needed) ───────────

    #[tokio::test]
    async fn agents_list_returns_known_agents() {
        let app = Router::new().route(
            "/api/v1/agents",
            get(agents::list_agents),
        );
        let response = app
            .oneshot(
                Request::builder()
                    .uri("/api/v1/agents")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::OK);

        let body = axum::body::to_bytes(response.into_body(), 4096)
            .await
            .unwrap();
        let json: serde_json::Value = serde_json::from_slice(&body).unwrap();
        let agents = json["agents"].as_array().unwrap();
        assert_eq!(agents.len(), 3);

        let names: Vec<&str> = agents
            .iter()
            .map(|a| a["name"].as_str().unwrap())
            .collect();
        assert!(names.contains(&"researcher"));
        assert!(names.contains(&"coder"));
        assert!(names.contains(&"writer"));
    }

    #[tokio::test]
    async fn agents_all_have_available_status() {
        let app = Router::new().route(
            "/api/v1/agents",
            get(agents::list_agents),
        );
        let response = app
            .oneshot(
                Request::builder()
                    .uri("/api/v1/agents")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        let body = axum::body::to_bytes(response.into_body(), 4096)
            .await
            .unwrap();
        let json: serde_json::Value = serde_json::from_slice(&body).unwrap();
        for agent in json["agents"].as_array().unwrap() {
            assert_eq!(agent["status"], "available");
        }
    }
}
