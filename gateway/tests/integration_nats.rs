//! Integration tests that require a running NATS server.
//!
//! These tests connect to a real NATS server and exercise the full
//! gateway → NATS JetStream → KV flow. They are automatically skipped
//! when NATS is not reachable at the configured URL.
//!
//! Run manually with:
//!   make infra && cargo test -p aos-gateway --test integration_nats
//!
//! In CI, these run after `docker compose up -d` starts the infra services.

use std::time::Duration;

/// NATS URL for integration tests.
fn nats_url() -> String {
    std::env::var("NATS_URL").unwrap_or_else(|_| "nats://localhost:4222".to_string())
}

/// Try to connect to NATS. Returns None if the server is unreachable,
/// allowing tests to be skipped gracefully.
async fn try_connect() -> Option<async_nats::Client> {
    tokio::time::timeout(Duration::from_secs(2), async_nats::connect(&nats_url()))
        .await
        .ok()?
        .ok()
}

/// Helper macro: skip the test if NATS is not reachable.
macro_rules! require_nats {
    () => {
        match try_connect().await {
            Some(client) => client,
            None => {
                eprintln!("NATS not reachable at {} — skipping test", nats_url());
                return;
            }
        }
    };
}

// ── JetStream Stream + Consumer ────────────────────────────────

#[tokio::test]
async fn nats_jetstream_stream_exists_or_is_created() {
    let client = require_nats!();
    let js = async_nats::jetstream::new(client);

    // Create the stream if it doesn't exist
    let config = async_nats::jetstream::stream::Config {
        name: "AGENT_TASKS_TEST".to_string(),
        subjects: vec!["test.agent.tasks.>".to_string()],
        retention: async_nats::jetstream::stream::RetentionPolicy::WorkQueue,
        ..Default::default()
    };

    let stream = js.get_or_create_stream(config).await;
    assert!(stream.is_ok(), "Failed to create/get JetStream stream");

    // Cleanup
    let _ = js.delete_stream("AGENT_TASKS_TEST").await;
}

#[tokio::test]
async fn nats_publish_and_consume_via_jetstream() {
    let client = require_nats!();
    let js = async_nats::jetstream::new(client);

    let stream_name = "INTEGRATION_TEST_PUBLISH";
    let subject = "inttest.tasks.123";

    // Setup stream
    let _ = js.delete_stream(stream_name).await;
    let stream = js
        .create_stream(async_nats::jetstream::stream::Config {
            name: stream_name.to_string(),
            subjects: vec!["inttest.tasks.>".to_string()],
            retention: async_nats::jetstream::stream::RetentionPolicy::WorkQueue,
            ..Default::default()
        })
        .await
        .expect("create stream");

    // Publish a message
    let payload = serde_json::json!({
        "task_id": "test-task-001",
        "query": "integration test query",
    });
    let ack = js
        .publish(subject, serde_json::to_vec(&payload).unwrap().into())
        .await
        .expect("publish");
    ack.await.expect("ack");

    // Create consumer and pull
    let consumer = stream
        .get_or_create_consumer(
            "inttest-consumer",
            async_nats::jetstream::consumer::pull::Config {
                durable_name: Some("inttest-consumer".to_string()),
                filter_subject: "inttest.tasks.>".to_string(),
                ..Default::default()
            },
        )
        .await
        .expect("create consumer");

    use futures::StreamExt;
    let mut messages = consumer.messages().await.expect("messages");

    let msg = tokio::time::timeout(Duration::from_secs(5), messages.next())
        .await
        .expect("timeout")
        .expect("message")
        .expect("msg result");

    let received: serde_json::Value = serde_json::from_slice(&msg.payload).expect("parse payload");
    assert_eq!(received["task_id"], "test-task-001");
    assert_eq!(received["query"], "integration test query");

    msg.ack().await.expect("ack consumed");

    // Cleanup
    let _ = js.delete_stream(stream_name).await;
}

// ── KV Bucket Operations ───────────────────────────────────────

#[tokio::test]
async fn nats_kv_put_get_delete() {
    let client = require_nats!();
    let js = async_nats::jetstream::new(client);

    let bucket_name = "inttest-kv-basic";

    // Cleanup from previous runs
    let _ = js.delete_key_value(bucket_name).await;

    // Create bucket
    let kv = js
        .create_key_value(async_nats::jetstream::kv::Config {
            bucket: bucket_name.to_string(),
            ..Default::default()
        })
        .await
        .expect("create kv");

    // Put a value
    let data = serde_json::json!({"status": "pending", "task_id": "kv-test"});
    kv.put("task.kv-test", data.to_string().into())
        .await
        .expect("put");

    // Get it back
    let entry = kv.get("task.kv-test").await.expect("get");
    assert!(entry.is_some());
    let value: serde_json::Value = serde_json::from_slice(&entry.unwrap()).expect("parse");
    assert_eq!(value["status"], "pending");

    // Update
    let updated = serde_json::json!({"status": "completed", "task_id": "kv-test"});
    kv.put("task.kv-test", updated.to_string().into())
        .await
        .expect("update");

    let entry = kv.get("task.kv-test").await.expect("get after update");
    let value: serde_json::Value = serde_json::from_slice(&entry.unwrap()).expect("parse");
    assert_eq!(value["status"], "completed");

    // Delete
    kv.delete("task.kv-test").await.expect("delete");
    let entry = kv.get("task.kv-test").await.expect("get after delete");
    assert!(entry.is_none());

    // Cleanup
    let _ = js.delete_key_value(bucket_name).await;
}

#[tokio::test]
async fn nats_kv_revision_based_cas() {
    let client = require_nats!();
    let js = async_nats::jetstream::new(client);

    let bucket_name = "inttest-kv-cas";
    let _ = js.delete_key_value(bucket_name).await;

    let kv = js
        .create_key_value(async_nats::jetstream::kv::Config {
            bucket: bucket_name.to_string(),
            history: 5,
            ..Default::default()
        })
        .await
        .expect("create kv");

    // Create initial value
    let rev = kv
        .create("counter", b"0".to_vec().into())
        .await
        .expect("create");
    assert!(rev > 0);

    // CAS update with correct revision succeeds
    let new_rev = kv.update("counter", b"1".to_vec().into(), rev).await;
    assert!(new_rev.is_ok());

    // CAS update with stale revision fails
    let stale_result = kv.update("counter", b"2".to_vec().into(), rev).await;
    assert!(stale_result.is_err(), "stale revision should fail CAS");

    // Cleanup
    let _ = js.delete_key_value(bucket_name).await;
}

// ── Pub/Sub Events ─────────────────────────────────────────────

#[tokio::test]
async fn nats_pubsub_event_routing() {
    let client = require_nats!();
    let sub_client = client.clone();

    // Subscribe to events
    let mut sub = sub_client
        .subscribe("events.test.>")
        .await
        .expect("subscribe");

    // Publish an event
    let event = serde_json::json!({
        "type": "task.created",
        "task_id": "pubsub-test",
        "timestamp": "2026-12-21T00:00:00Z",
    });
    client
        .publish(
            "events.test.created",
            serde_json::to_vec(&event).unwrap().into(),
        )
        .await
        .expect("publish");

    use futures::StreamExt;
    let msg = tokio::time::timeout(Duration::from_secs(5), sub.next())
        .await
        .expect("timeout")
        .expect("message");

    let received: serde_json::Value = serde_json::from_slice(&msg.payload).expect("parse");
    assert_eq!(received["task_id"], "pubsub-test");
    assert_eq!(received["type"], "task.created");
}

// ── Full AppState Initialization ───────────────────────────────

#[tokio::test]
async fn app_state_connects_and_creates_buckets() {
    let _ = require_nats!();

    let result = aos_gateway::state::AppState::new(&nats_url()).await;
    assert!(
        result.is_ok(),
        "AppState::new should succeed with live NATS"
    );

    let state = result.unwrap();

    // Verify KV buckets are accessible
    let put_result = state
        .kv_tasks
        .put("inttest.probe", b"ok".to_vec().into())
        .await;
    assert!(put_result.is_ok());

    // Cleanup
    let _ = state.kv_tasks.delete("inttest.probe").await;
}
