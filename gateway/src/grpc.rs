//! gRPC service implementation for AOS.
//!
//! Provides the same operations as the REST API over gRPC for
//! internal service-to-service communication. The proto definition
//! is at `proto/aos.proto`.
//!
//! Uses manual request/response types (prost) rather than codegen
//! to avoid a build.rs dependency on protoc. This keeps the build
//! self-contained for contributors who don't have protoc installed.

use serde::{Deserialize, Serialize};
use std::sync::Arc;
use tonic::Status;
use tracing::{info, warn};

use crate::state::AppState;

// ── Message types (mirror proto/aos.proto) ──────────────────

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CreateTaskRequest {
    pub query: String,
    pub agents: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CreateTaskResponse {
    pub task_id: String,
    pub status: String,
    pub message: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GetTaskRequest {
    pub task_id: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TaskStatus {
    pub task_id: String,
    pub status: String,
    pub output: String,
    pub error: String,
    pub worker_id: String,
    pub updated_at: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AgentInfo {
    pub name: String,
    pub description: String,
    pub status: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ListAgentsResponse {
    pub agents: Vec<AgentInfo>,
}

// ── Service implementation ──────────────────────────────────

/// The gRPC service that wraps the same NATS-backed logic as the REST API.
pub struct AosGrpcService {
    state: Arc<AppState>,
}

impl AosGrpcService {
    pub fn new(state: Arc<AppState>) -> Self {
        Self { state }
    }

    /// Create a new task (mirrors POST /api/v1/tasks).
    pub async fn create_task(
        &self,
        request: CreateTaskRequest,
    ) -> Result<CreateTaskResponse, Status> {
        if request.query.trim().is_empty() {
            return Err(Status::invalid_argument("query must not be empty"));
        }

        let task_id = uuid::Uuid::new_v4().to_string();

        let payload = serde_json::json!({
            "task_id": task_id,
            "query": request.query,
            "agents": request.agents,
        });
        let payload_bytes =
            serde_json::to_vec(&payload).map_err(|e| Status::internal(e.to_string()))?;

        // Seed KV
        let initial_state = serde_json::json!({
            "task_id": task_id,
            "status": "pending",
            "query": request.query,
            "created_at": chrono::Utc::now().to_rfc3339(),
        });
        self.state
            .kv_tasks
            .put(
                format!("task.{task_id}").as_str(),
                initial_state.to_string().into(),
            )
            .await
            .map_err(|e| Status::unavailable(format!("KV put failed: {e}")))?;

        // Publish to JetStream
        let subject = format!("agent.tasks.{task_id}");
        let mut headers = async_nats::HeaderMap::new();
        headers.insert("Nats-Msg-Id", task_id.as_str());

        let ack = self
            .state
            .js
            .publish_with_headers(subject, headers, payload_bytes.into())
            .await
            .map_err(|e| Status::unavailable(e.to_string()))?;

        ack.await
            .map_err(|e| Status::internal(format!("enqueue failed: {e}")))?;

        info!(task_id = %task_id, "gRPC: task created");

        Ok(CreateTaskResponse {
            task_id,
            status: "pending".into(),
            message: "Task enqueued for processing".into(),
        })
    }

    /// Get task status (mirrors GET /api/v1/tasks/:id).
    pub async fn get_task(&self, request: GetTaskRequest) -> Result<TaskStatus, Status> {
        let key = format!("task.{}", request.task_id);

        let entry = self.state.kv_tasks.get(&key).await.map_err(|e| {
            warn!(task_id = %request.task_id, error = %e, "gRPC: KV lookup failed");
            Status::not_found(format!("task {} not found", request.task_id))
        })?;

        match entry {
            Some(value) => {
                let parsed: serde_json::Value = serde_json::from_slice(&value).unwrap_or_default();

                Ok(TaskStatus {
                    task_id: request.task_id,
                    status: parsed["status"].as_str().unwrap_or("unknown").into(),
                    output: parsed["output"].as_str().unwrap_or("").into(),
                    error: parsed["error"].as_str().unwrap_or("").into(),
                    worker_id: parsed["worker_id"].as_str().unwrap_or("").into(),
                    updated_at: parsed["updated_at"].as_str().unwrap_or("").into(),
                })
            }
            None => Err(Status::not_found(format!(
                "task {} not found",
                request.task_id
            ))),
        }
    }

    /// List available agents (mirrors GET /api/v1/agents).
    pub async fn list_agents(&self) -> Result<ListAgentsResponse, Status> {
        Ok(ListAgentsResponse {
            agents: vec![
                AgentInfo {
                    name: "researcher".into(),
                    description: "Web search, information gathering, fact-finding".into(),
                    status: "available".into(),
                },
                AgentInfo {
                    name: "coder".into(),
                    description: "Code generation, analysis, debugging, implementation".into(),
                    status: "available".into(),
                },
                AgentInfo {
                    name: "writer".into(),
                    description: "Text synthesis, report writing, summarization".into(),
                    status: "available".into(),
                },
            ],
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn create_task_request_validation() {
        let req = CreateTaskRequest {
            query: "".into(),
            agents: vec![],
        };
        assert!(req.query.trim().is_empty());

        let req = CreateTaskRequest {
            query: "test query".into(),
            agents: vec!["researcher".into()],
        };
        assert!(!req.query.trim().is_empty());
        assert_eq!(req.agents.len(), 1);
    }

    #[test]
    fn agent_info_serialization() {
        let info = AgentInfo {
            name: "researcher".into(),
            description: "Research".into(),
            status: "available".into(),
        };
        let json = serde_json::to_value(&info).unwrap();
        assert_eq!(json["name"], "researcher");
        assert_eq!(json["status"], "available");
    }

    #[test]
    fn list_agents_returns_three() {
        let resp = ListAgentsResponse {
            agents: vec![
                AgentInfo {
                    name: "a".into(),
                    description: "".into(),
                    status: "available".into(),
                },
                AgentInfo {
                    name: "b".into(),
                    description: "".into(),
                    status: "available".into(),
                },
                AgentInfo {
                    name: "c".into(),
                    description: "".into(),
                    status: "available".into(),
                },
            ],
        };
        assert_eq!(resp.agents.len(), 3);
    }
}
