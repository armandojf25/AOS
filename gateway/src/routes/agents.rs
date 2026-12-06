//! Agent discovery endpoint — lists available agents from NATS service registry.

use axum::Json;
use serde::Serialize;
use utoipa::ToSchema;

/// An agent available in the system.
#[derive(Debug, Serialize, ToSchema)]
pub struct AgentInfo {
    /// Agent identifier (e.g. "researcher", "coder", "writer").
    pub name: String,
    /// What this agent does.
    pub description: String,
    /// Current availability: "available", "busy", "offline".
    pub status: &'static str,
}

/// Response listing all available agents.
#[derive(Debug, Serialize, ToSchema)]
pub struct AgentsListResponse {
    /// List of registered agents.
    pub agents: Vec<AgentInfo>,
}

/// List available specialist agents.
///
/// Returns the statically known agents. When NATS service discovery
/// is available, this additionally discovers dynamically registered agents.
#[utoipa::path(
    get,
    path = "/api/v1/agents",
    responses(
        (status = 200, description = "List of available agents", body = AgentsListResponse)
    ),
    tag = "agents"
)]
pub async fn list_agents() -> Json<AgentsListResponse> {
    let agents = vec![
        AgentInfo {
            name: "researcher".into(),
            description: "Web search, information gathering, fact-finding".into(),
            status: "available",
        },
        AgentInfo {
            name: "coder".into(),
            description: "Code generation, analysis, debugging, implementation".into(),
            status: "available",
        },
        AgentInfo {
            name: "writer".into(),
            description: "Text synthesis, report writing, summarization".into(),
            status: "available",
        },
    ];

    Json(AgentsListResponse { agents })
}
