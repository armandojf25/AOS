//! Task management endpoints: create, get status, stream events.

use axum::{
    extract::{Path, State},
    http::StatusCode,
    response::{
        sse::{Event, KeepAlive, Sse},
        IntoResponse,
    },
    Json,
};
use futures::stream::Stream;
use serde::{Deserialize, Serialize};
use std::convert::Infallible;
use std::sync::Arc;
use tracing::{info, warn};
use utoipa::ToSchema;

use crate::error::ApiError;
use crate::state::AppState;

/// Request body for creating a new task.
#[derive(Debug, Deserialize, ToSchema)]
pub struct CreateTaskRequest {
    /// The query or instruction for the agent orchestration pipeline.
    pub query: String,
    /// Optional list of specific agents to assign (e.g. ["researcher", "writer"]).
    #[serde(default)]
    pub agents: Vec<String>,
    /// Arbitrary metadata to attach to the task.
    #[serde(default)]
    pub metadata: serde_json::Value,
}

/// Response after creating a task.
#[derive(Debug, Serialize, ToSchema)]
pub struct CreateTaskResponse {
    /// UUID of the created task.
    pub task_id: String,
    /// Initial status (always "pending" on creation).
    pub status: &'static str,
    /// Human-readable message.
    pub message: String,
}

/// Task status response — populated from NATS KV `agent-state` bucket.
#[derive(Debug, Serialize, ToSchema)]
pub struct TaskStatusResponse {
    /// UUID of the task.
    pub task_id: String,
    /// Current status: "pending", "running", "completed", "failed".
    pub status: String,
    /// Final output text (populated on completion).
    pub output: Option<String>,
    /// Error message (populated on failure).
    pub error: Option<String>,
    /// ID of the worker that processed this task.
    pub worker_id: Option<String>,
    /// ISO-8601 timestamp of the last status update.
    pub updated_at: Option<String>,
}

/// Create a new orchestration task.
///
/// Publishes the task payload to JetStream for worker consumption and
/// seeds an initial entry in the NATS KV `agent-state` bucket so that
/// GET /tasks/:id can return status immediately.
#[utoipa::path(
    post,
    path = "/api/v1/tasks",
    request_body = CreateTaskRequest,
    responses(
        (status = 202, description = "Task accepted and enqueued", body = CreateTaskResponse),
        (status = 400, description = "Invalid request"),
        (status = 502, description = "NATS unavailable"),
    ),
    tag = "tasks"
)]
pub async fn create_task(
    State(state): State<Arc<AppState>>,
    Json(body): Json<CreateTaskRequest>,
) -> Result<impl IntoResponse, ApiError> {
    if body.query.trim().is_empty() {
        return Err(ApiError::BadRequest("query must not be empty".into()));
    }

    let task_id = uuid::Uuid::new_v4().to_string();

    let payload = serde_json::json!({
        "task_id": task_id,
        "query": body.query,
        "agents": body.agents,
        "metadata": body.metadata,
    });

    let payload_bytes = serde_json::to_vec(&payload).map_err(|e| ApiError::Internal(e.to_string()))?;

    // Seed initial task state in NATS KV so GET can find it immediately
    let initial_state = serde_json::json!({
        "task_id": task_id,
        "status": "pending",
        "query": body.query,
        "created_at": chrono::Utc::now().to_rfc3339(),
    });
    state
        .kv_tasks
        .put(
            format!("task.{task_id}").as_str(),
            initial_state.to_string().into(),
        )
        .await
        .map_err(|e| ApiError::Nats(format!("KV put failed: {e}")))?;

    // Publish to JetStream for worker processing
    let subject = format!("agent.tasks.{task_id}");
    let mut headers = async_nats::HeaderMap::new();
    headers.insert("Nats-Msg-Id", task_id.as_str());

    let ack = state
        .js
        .publish_with_headers(subject, headers, payload_bytes.into())
        .await
        .map_err(|e| ApiError::Nats(e.to_string()))?;

    ack.await
        .map_err(|e| ApiError::EnqueueFailed(e.to_string()))?;

    info!(task_id = %task_id, query = %body.query, "Task created and enqueued");

    Ok((
        StatusCode::ACCEPTED,
        Json(CreateTaskResponse {
            task_id,
            status: "pending",
            message: "Task enqueued for processing".into(),
        }),
    ))
}

/// Get task status from NATS KV.
///
/// Reads the `task.<id>` key from the `agent-state` KV bucket.
/// The sidecar updates this key as the task progresses through
/// started → running → completed/failed states.
#[utoipa::path(
    get,
    path = "/api/v1/tasks/{id}",
    params(("id" = String, Path, description = "Task UUID")),
    responses(
        (status = 200, description = "Task status", body = TaskStatusResponse),
        (status = 404, description = "Task not found"),
    ),
    tag = "tasks"
)]
pub async fn get_task(
    State(state): State<Arc<AppState>>,
    Path(task_id): Path<String>,
) -> Result<Json<TaskStatusResponse>, ApiError> {
    let key = format!("task.{task_id}");

    let entry = state
        .kv_tasks
        .get(&key)
        .await
        .map_err(|e| {
            warn!(task_id = %task_id, error = %e, "KV lookup failed");
            ApiError::TaskNotFound(task_id.clone())
        })?;

    match entry {
        Some(value) => {
            let parsed: serde_json::Value =
                serde_json::from_slice(&value).unwrap_or(serde_json::json!({}));

            Ok(Json(TaskStatusResponse {
                task_id,
                status: parsed["status"]
                    .as_str()
                    .unwrap_or("unknown")
                    .to_string(),
                output: parsed["output"].as_str().map(String::from),
                error: parsed["error"].as_str().map(String::from),
                worker_id: parsed["worker_id"].as_str().map(String::from),
                updated_at: parsed["updated_at"].as_str().map(String::from),
            }))
        }
        None => Err(ApiError::TaskNotFound(task_id)),
    }
}

/// GET /api/v1/tasks/:id/stream — SSE stream of real-time task events.
///
/// Subscribes to `events.>` on NATS Core Pub/Sub and forwards events
/// that mention this task_id to the client. The subscription is properly
/// cleaned up when the client disconnects (the stream is dropped).
pub async fn stream_task_events(
    State(state): State<Arc<AppState>>,
    Path(task_id): Path<String>,
) -> Sse<impl Stream<Item = Result<Event, Infallible>>> {
    let client = state.nats.clone();

    let stream = async_stream::try_stream! {
        use futures::StreamExt;

        let events_subject = "events.>";
        let mut sub = match client.subscribe(events_subject).await {
            Ok(s) => s,
            Err(e) => {
                yield Event::default().data(format!(r#"{{"error":"subscription failed: {e}"}}"#));
                return;
            }
        };

        yield Event::default()
            .event("connected")
            .data(format!(r#"{{"task_id":"{task_id}","status":"streaming"}}"#));

        while let Some(msg) = sub.next().await {
            let payload = String::from_utf8_lossy(&msg.payload);
            if payload.contains(&task_id) {
                yield Event::default()
                    .event("task_event")
                    .data(payload.into_owned());
            }
        }

        // When this stream is dropped (client disconnects), the `sub`
        // variable goes out of scope and async-nats automatically
        // unsubscribes from the NATS server, freeing resources.
    };

    Sse::new(stream).keep_alive(KeepAlive::default())
}
