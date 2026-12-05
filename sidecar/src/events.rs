//! Real-time event publishing via NATS Core Pub/Sub.

use anyhow::Result;
use async_nats::Client;
use chrono::Utc;
use serde::Serialize;
use tracing::debug;

/// Event types published to `events.*` subjects.
#[derive(Debug, Serialize)]
#[serde(tag = "type")]
pub enum AgentEvent {
    #[serde(rename = "task.created")]
    TaskCreated {
        task_id: String,
        query: String,
        timestamp: String,
    },
    #[serde(rename = "task.started")]
    TaskStarted {
        task_id: String,
        worker_id: String,
        timestamp: String,
    },
    #[serde(rename = "agent.started")]
    AgentStarted {
        task_id: String,
        agent: String,
        timestamp: String,
    },
    #[serde(rename = "agent.completed")]
    AgentCompleted {
        task_id: String,
        agent: String,
        success: bool,
        timestamp: String,
    },
    #[serde(rename = "task.completed")]
    TaskCompleted {
        task_id: String,
        success: bool,
        output_preview: String,
        timestamp: String,
    },
    #[serde(rename = "task.failed")]
    TaskFailed {
        task_id: String,
        error: String,
        timestamp: String,
    },
    #[serde(rename = "worker.heartbeat")]
    WorkerHeartbeat {
        worker_id: String,
        tasks_processed: u64,
        uptime_secs: u64,
        timestamp: String,
    },
}

impl AgentEvent {
    fn subject(&self) -> String {
        match self {
            AgentEvent::TaskCreated { .. } => "events.task.created".into(),
            AgentEvent::TaskStarted { .. } => "events.task.started".into(),
            AgentEvent::AgentStarted { .. } => "events.agent.started".into(),
            AgentEvent::AgentCompleted { .. } => "events.agent.completed".into(),
            AgentEvent::TaskCompleted { .. } => "events.task.completed".into(),
            AgentEvent::TaskFailed { .. } => "events.task.failed".into(),
            AgentEvent::WorkerHeartbeat { .. } => "events.worker.heartbeat".into(),
        }
    }
}

/// Publish an event to the NATS event bus.
pub async fn publish_event(client: &Client, event: &AgentEvent) -> Result<()> {
    let subject = event.subject();
    let payload = serde_json::to_vec(event)?;
    client
        .publish(subject.clone(), payload.into())
        .await?;
    debug!(subject = %subject, "Published event");
    Ok(())
}

/// Create a TaskCreated event with the current timestamp.
pub fn task_created(task_id: &str, query: &str) -> AgentEvent {
    AgentEvent::TaskCreated {
        task_id: task_id.into(),
        query: query.into(),
        timestamp: Utc::now().to_rfc3339(),
    }
}

/// Create a TaskCompleted event.
pub fn task_completed(task_id: &str, success: bool, output: &str) -> AgentEvent {
    AgentEvent::TaskCompleted {
        task_id: task_id.into(),
        success,
        output_preview: output.chars().take(200).collect(),
        timestamp: Utc::now().to_rfc3339(),
    }
}

/// Create a WorkerHeartbeat event.
pub fn worker_heartbeat(worker_id: &str, tasks_processed: u64, uptime_secs: u64) -> AgentEvent {
    AgentEvent::WorkerHeartbeat {
        worker_id: worker_id.into(),
        tasks_processed,
        uptime_secs,
        timestamp: Utc::now().to_rfc3339(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_event_subject_routing() {
        let e = task_created("t1", "hello");
        assert_eq!(e.subject(), "events.task.created");

        let e = task_completed("t1", true, "output");
        assert_eq!(e.subject(), "events.task.completed");
    }

    #[test]
    fn test_event_serialization() {
        let e = task_created("t1", "test query");
        let json = serde_json::to_string(&e).unwrap();
        assert!(json.contains("task.created"));
        assert!(json.contains("test query"));
    }

    #[test]
    fn test_heartbeat_event() {
        let e = worker_heartbeat("w1", 42, 300);
        let json = serde_json::to_string(&e).unwrap();
        assert!(json.contains("worker.heartbeat"));
        assert!(json.contains("42"));
    }
}
