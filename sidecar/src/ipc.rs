//! IPC layer: talks to the Python adapter over a Unix socket using MsgPack.
//!
//! Protocol is dead simple: 4-byte big-endian length prefix, then msgpack payload.
//! Might switch to Cap'n Proto if the serialization overhead ever matters.

use anyhow::{Context, Result};
use serde::{Deserialize, Serialize};
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::UnixStream;
use tracing::{debug, error, info};

/// Default UDS path for sidecar ↔ Python adapter IPC.
pub const DEFAULT_IPC_SOCKET: &str = "/tmp/aos-sidecar.sock";

/// A task sent from the Rust sidecar to the Python adapter.
#[derive(Debug, Serialize, Deserialize)]
pub struct IpcTaskRequest {
    pub task_id: String,
    pub query: String,
    pub agents: Vec<String>,
    pub metadata: serde_json::Value,
}

/// The result returned from the Python adapter.
#[derive(Debug, Serialize, Deserialize)]
pub struct IpcTaskResponse {
    pub task_id: String,
    pub success: bool,
    pub output: String,
    pub error: Option<String>,
    pub metadata: serde_json::Value,
}

/// Send a task to the Python adapter via UDS + MsgPack and receive the result.
pub async fn send_task(socket_path: &str, request: &IpcTaskRequest) -> Result<IpcTaskResponse> {
    debug!(task_id = %request.task_id, socket = socket_path, "Connecting to Python adapter");

    let mut stream = UnixStream::connect(socket_path)
        .await
        .context("Failed to connect to Python adapter socket")?;

    // Serialize request as MsgPack
    let payload = rmp_serde::to_vec(request).context("Failed to serialize task request")?;

    // Length-prefixed protocol: 4-byte big-endian length + payload
    let len_bytes = (payload.len() as u32).to_be_bytes();
    stream.write_all(&len_bytes).await?;
    stream.write_all(&payload).await?;
    stream.flush().await?;

    debug!(task_id = %request.task_id, bytes = payload.len(), "Sent task to Python adapter");

    // Read response: 4-byte length + MsgPack payload
    let mut len_buf = [0u8; 4];
    stream.read_exact(&mut len_buf).await?;
    let resp_len = u32::from_be_bytes(len_buf) as usize;

    let mut resp_buf = vec![0u8; resp_len];
    stream.read_exact(&mut resp_buf).await?;

    let response: IpcTaskResponse =
        rmp_serde::from_slice(&resp_buf).context("Failed to deserialize task response")?;

    if response.success {
        info!(task_id = %response.task_id, "Python adapter returned success");
    } else {
        error!(
            task_id = %response.task_id,
            error = ?response.error,
            "Python adapter returned failure"
        );
    }

    Ok(response)
}

/// Compute idempotency key for Nats-Msg-Id header.
pub fn idempotency_key(session_id: &str, step_idx: u32, input: &str) -> String {
    use sha2::{Digest, Sha256};
    let mut hasher = Sha256::new();
    hasher.update(session_id.as_bytes());
    hasher.update(step_idx.to_be_bytes());
    hasher.update(input.as_bytes());
    let hash = hasher.finalize();
    format!("{}-{}-{}", session_id, step_idx, hex::encode(&hash[..8]))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_idempotency_key_deterministic() {
        let k1 = idempotency_key("session-1", 0, "hello");
        let k2 = idempotency_key("session-1", 0, "hello");
        assert_eq!(k1, k2);
    }

    #[test]
    fn test_idempotency_key_varies() {
        let k1 = idempotency_key("session-1", 0, "hello");
        let k2 = idempotency_key("session-1", 1, "hello");
        assert_ne!(k1, k2);

        let k3 = idempotency_key("session-1", 0, "world");
        assert_ne!(k1, k3);
    }

    #[test]
    fn test_ipc_task_request_serialization() {
        let req = IpcTaskRequest {
            task_id: "test-1".into(),
            query: "hello".into(),
            agents: vec!["researcher".into()],
            metadata: serde_json::json!({}),
        };
        let bytes = rmp_serde::to_vec(&req).unwrap();
        let decoded: IpcTaskRequest = rmp_serde::from_slice(&bytes).unwrap();
        assert_eq!(decoded.task_id, "test-1");
        assert_eq!(decoded.agents, vec!["researcher"]);
    }

    #[test]
    fn test_ipc_task_response_serialization() {
        let resp = IpcTaskResponse {
            task_id: "test-1".into(),
            success: true,
            output: "result".into(),
            error: None,
            metadata: serde_json::json!({"tokens": 42}),
        };
        let bytes = rmp_serde::to_vec(&resp).unwrap();
        let decoded: IpcTaskResponse = rmp_serde::from_slice(&bytes).unwrap();
        assert_eq!(decoded.task_id, "test-1");
        assert!(decoded.success);
    }
}
