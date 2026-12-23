//! AOS Worker Sidecar — NATS JetStream consumer that coordinates with Python.
#![allow(dead_code)]

mod events;
mod ipc;
mod nats_setup;

use anyhow::Result;
use async_nats::Client;
use async_nats::jetstream::consumer::PullConsumer;
use futures::StreamExt;
use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Instant;
use tracing::{error, info, warn};

/// Worker state shared across tasks.
struct WorkerState {
    worker_id: String,
    client: Client,
    js: async_nats::jetstream::Context,
    kv_tasks: async_nats::jetstream::kv::Store,
    kv_costs: async_nats::jetstream::kv::Store,
    tasks_processed: AtomicU64,
    start_time: Instant,
    ipc_socket: String,
}

#[tokio::main]
async fn main() -> Result<()> {
    tracing_subscriber::fmt()
        .with_env_filter(
            tracing_subscriber::EnvFilter::try_from_default_env()
                .unwrap_or_else(|_| "aos_sidecar=debug".into()),
        )
        .json()
        .init();

    let nats_url =
        std::env::var("NATS_URL").unwrap_or_else(|_| "nats://localhost:4222".to_string());
    let ipc_socket =
        std::env::var("IPC_SOCKET").unwrap_or_else(|_| ipc::DEFAULT_IPC_SOCKET.to_string());
    let worker_id = format!("worker-{}", uuid::Uuid::new_v4().as_hyphenated());

    info!(worker_id = %worker_id, nats_url = %nats_url, "AOS Worker Sidecar starting");

    let client = async_nats::connect(&nats_url).await?;
    info!("Connected to NATS");

    let js = async_nats::jetstream::new(client.clone());

    // Ensure infrastructure exists
    nats_setup::ensure_streams(&js).await?;
    let consumer = nats_setup::ensure_consumer(&js).await?;
    let kv = nats_setup::ensure_kv_buckets(&js).await?;

    // Create cost-accounting KV bucket (no TTL — persistent)
    let kv_costs = nats_setup::get_or_create_kv_bucket(&js, "cost-accounting", None).await?;

    // Store initial config in KV
    kv.config
        .put(
            "worker.active",
            serde_json::json!({"worker_id": worker_id, "status": "ready"})
                .to_string()
                .into(),
        )
        .await?;

    let state = Arc::new(WorkerState {
        worker_id: worker_id.clone(),
        client: client.clone(),
        js: js.clone(),
        kv_tasks: kv.agent_state.clone(),
        kv_costs,
        tasks_processed: AtomicU64::new(0),
        start_time: Instant::now(),
        ipc_socket,
    });

    info!(worker_id = %worker_id, "Sidecar ready — entering worker loop");

    // Spawn heartbeat task
    let hb_state = state.clone();
    let hb_client = client.clone();
    tokio::spawn(async move {
        heartbeat_loop(&hb_client, &hb_state).await;
    });

    // Main worker loop
    tokio::select! {
        result = worker_loop(consumer, state) => {
            if let Err(e) = result {
                error!(error = %e, "Worker loop exited with error");
            }
        }
        _ = tokio::signal::ctrl_c() => {
            info!("Received SIGINT — shutting down");
        }
    }

    // Mark worker as offline in KV
    let _ = kv
        .config
        .put(
            "worker.active",
            serde_json::json!({"worker_id": worker_id, "status": "offline"})
                .to_string()
                .into(),
        )
        .await;

    info!("Sidecar shutdown complete");
    Ok(())
}

/// Main worker loop: pull messages from JetStream and dispatch to Python.
///
/// XXX: should add a configurable batch size instead of pulling one at a time.
/// Not a problem at current throughput but would matter at scale.
async fn worker_loop(consumer: PullConsumer, state: Arc<WorkerState>) -> Result<()> {
    let mut messages = consumer.messages().await?;

    while let Some(msg_result) = messages.next().await {
        let msg = match msg_result {
            Ok(m) => m,
            Err(e) => {
                warn!(error = %e, "Error pulling message, continuing");
                continue;
            }
        };

        let task_id = msg
            .headers
            .as_ref()
            .and_then(|h| h.get("Nats-Msg-Id"))
            .map(|v| v.to_string())
            .unwrap_or_else(|| uuid::Uuid::new_v4().to_string());

        info!(task_id = %task_id, subject = %msg.subject, "Received task");
        let now = chrono::Utc::now().to_rfc3339();

        // Update KV: task is now running on this worker
        let _ = state
            .kv_tasks
            .put(
                format!("task.{task_id}").as_str(),
                serde_json::json!({
                    "task_id": task_id,
                    "status": "running",
                    "worker_id": state.worker_id,
                    "updated_at": now,
                })
                .to_string()
                .into(),
            )
            .await;

        // Publish task.started event
        let _ = events::publish_event(
            &state.client,
            &events::AgentEvent::TaskStarted {
                task_id: task_id.clone(),
                worker_id: state.worker_id.clone(),
                timestamp: now.clone(),
            },
        )
        .await;

        // Parse task payload
        let payload: serde_json::Value = match serde_json::from_slice(&msg.payload) {
            Ok(v) => v,
            Err(e) => {
                error!(task_id = %task_id, error = %e, "Failed to parse task payload");
                msg.ack().await.map_err(|e| anyhow::anyhow!("{e}"))?;
                continue;
            }
        };

        // Build IPC request
        let ipc_request = ipc::IpcTaskRequest {
            task_id: task_id.clone(),
            query: payload["query"].as_str().unwrap_or("").to_string(),
            agents: payload["agents"]
                .as_array()
                .map(|a| {
                    a.iter()
                        .filter_map(|v| v.as_str().map(String::from))
                        .collect()
                })
                .unwrap_or_default(),
            metadata: payload
                .get("metadata")
                .cloned()
                .unwrap_or(serde_json::json!({})),
        };

        // Try to send to Python adapter
        match ipc::send_task(&state.ipc_socket, &ipc_request).await {
            Ok(response) => {
                let completed_at = chrono::Utc::now().to_rfc3339();

                // Update KV: task completed with output
                let _ = state
                    .kv_tasks
                    .put(
                        format!("task.{task_id}").as_str(),
                        serde_json::json!({
                            "task_id": task_id,
                            "status": if response.success { "completed" } else { "failed" },
                            "output": response.output,
                            "error": response.error,
                            "worker_id": state.worker_id,
                            "updated_at": completed_at,
                        })
                        .to_string()
                        .into(),
                    )
                    .await;

                // Accumulate cost data from the Python response metadata
                if let Some(cost_data) = response.metadata.get("cost") {
                    let _ = accumulate_cost(&state, &task_id, cost_data).await;
                }

                // Publish completion event
                let _ = events::publish_event(
                    &state.client,
                    &events::task_completed(&task_id, response.success, &response.output),
                )
                .await;

                // ACK the message — task completed successfully
                msg.ack().await.map_err(|e| anyhow::anyhow!("{e}"))?;
                state.tasks_processed.fetch_add(1, Ordering::Relaxed);
                info!(task_id = %task_id, success = response.success, "Task completed and ACKed");
            }
            Err(e) => {
                // NAK — let NATS redeliver to another worker
                error!(task_id = %task_id, error = %e, "IPC failed, NAKing for redelivery");

                let _ = state
                    .kv_tasks
                    .put(
                        format!("task.{task_id}").as_str(),
                        serde_json::json!({
                            "task_id": task_id,
                            "status": "failed",
                            "error": e.to_string(),
                            "worker_id": state.worker_id,
                            "updated_at": chrono::Utc::now().to_rfc3339(),
                        })
                        .to_string()
                        .into(),
                    )
                    .await;

                let _ = events::publish_event(
                    &state.client,
                    &events::AgentEvent::TaskFailed {
                        task_id: task_id.clone(),
                        error: e.to_string(),
                        timestamp: chrono::Utc::now().to_rfc3339(),
                    },
                )
                .await;
                msg.ack_with(async_nats::jetstream::AckKind::Nak(None))
                    .await
                    .map_err(|e| anyhow::anyhow!("{e}"))?;
            }
        }
    }

    Ok(())
}

/// Accumulate cost data into the NATS KV `cost-accounting` bucket.
///
/// Uses an atomic read-modify-write pattern on the KV store. Each task's
/// cost is recorded individually, and a running total is updated.
/// The cost data is expected as:
/// ```json
/// { "total_cost_usd": 0.001, "input_tokens": 150, "output_tokens": 50,
///   "agents": {"researcher": 0.0005}, "models": {"gpt-4o": 0.001} }
/// ```
async fn accumulate_cost(
    state: &WorkerState,
    task_id: &str,
    cost_data: &serde_json::Value,
) -> anyhow::Result<()> {
    // Store per-task cost record
    state
        .kv_costs
        .put(
            format!("task.{task_id}").as_str(),
            serde_json::to_string(cost_data)?.into(),
        )
        .await?;

    // Atomic update of running totals via revision-based CAS
    let cost_usd = cost_data["total_cost_usd"].as_f64().unwrap_or(0.0);
    let input_tokens = cost_data["input_tokens"].as_u64().unwrap_or(0);
    let output_tokens = cost_data["output_tokens"].as_u64().unwrap_or(0);

    // Atomic update of running totals via revision-based CAS.
    // We read-modify-write in a retry loop to handle concurrent updates.
    for attempt in 0u64..5 {
        let (totals, revision) = match state.kv_costs.get("totals").await {
            Ok(Some(bytes)) => {
                // We need the entry with revision — use entry() for that
                match state.kv_costs.entry("totals").await {
                    Ok(Some(entry)) => {
                        let parsed: serde_json::Value = serde_json::from_slice(&entry.value)
                            .unwrap_or(serde_json::json!({
                                "total_cost_usd": 0.0,
                                "total_input_tokens": 0,
                                "total_output_tokens": 0,
                                "task_count": 0,
                            }));
                        (parsed, Some(entry.revision))
                    }
                    _ => {
                        let parsed: serde_json::Value =
                            serde_json::from_slice(&bytes).unwrap_or_default();
                        (parsed, None)
                    }
                }
            }
            _ => (
                serde_json::json!({
                    "total_cost_usd": 0.0,
                    "total_input_tokens": 0,
                    "total_output_tokens": 0,
                    "task_count": 0,
                }),
                None,
            ),
        };

        let updated = serde_json::json!({
            "total_cost_usd": totals["total_cost_usd"].as_f64().unwrap_or(0.0) + cost_usd,
            "total_input_tokens": totals["total_input_tokens"].as_u64().unwrap_or(0) + input_tokens,
            "total_output_tokens": totals["total_output_tokens"].as_u64().unwrap_or(0) + output_tokens,
            "task_count": totals["task_count"].as_u64().unwrap_or(0) + 1,
        });

        let ok = match revision {
            Some(rev) => state
                .kv_costs
                .update("totals", updated.to_string().into(), rev)
                .await
                .is_ok(),
            None => state
                .kv_costs
                .create("totals", updated.to_string().into())
                .await
                .is_ok(),
        };

        if ok {
            info!(task_id = %task_id, cost_usd = cost_usd, "Cost accumulated");
            return Ok(());
        }

        if attempt < 4 {
            warn!(attempt = attempt, "CAS conflict on cost totals, retrying");
            tokio::time::sleep(std::time::Duration::from_millis(10 * (attempt + 1))).await;
        } else {
            error!("Failed to accumulate cost after retries");
            return Err(anyhow::anyhow!(
                "cost accumulation CAS failed after 5 attempts"
            ));
        }
    }

    Ok(())
}

/// Periodic heartbeat published via NATS Pub/Sub.
async fn heartbeat_loop(client: &Client, state: &WorkerState) {
    let mut interval = tokio::time::interval(std::time::Duration::from_secs(15));

    loop {
        interval.tick().await;
        let uptime = state.start_time.elapsed().as_secs();
        let processed = state.tasks_processed.load(Ordering::Relaxed);

        let _ = events::publish_event(
            client,
            &events::worker_heartbeat(&state.worker_id, processed, uptime),
        )
        .await;
    }
}
