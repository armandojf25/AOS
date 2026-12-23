//! NATS infrastructure setup: JetStream streams, consumers, and KV buckets.

use anyhow::Result;
use async_nats::jetstream;
use async_nats::jetstream::kv;
use tracing::info;

/// Stream name for agent task queue.
pub const STREAM_AGENT_TASKS: &str = "AGENT_TASKS";

/// Consumer name for the worker pool.
pub const CONSUMER_AGENT_WORKERS: &str = "agent-workers";

/// Subject for publishing agent tasks.
pub const SUBJECT_TASKS: &str = "agent.tasks.>";

/// Subject pattern for real-time events (Pub/Sub).
pub const SUBJECT_EVENTS: &str = "events.>";

/// KV bucket names.
pub const KV_AGENT_STATE: &str = "agent-state";
pub const KV_SESSIONS: &str = "sessions";
pub const KV_CONFIG: &str = "config";

/// Ensure all required JetStream streams exist.
pub async fn ensure_streams(js: &jetstream::Context) -> Result<()> {
    // AGENT_TASKS — WorkQueue retention: messages deleted once acked.
    let stream_config = jetstream::stream::Config {
        name: STREAM_AGENT_TASKS.to_string(),
        subjects: vec!["agent.tasks.>".to_string()],
        retention: jetstream::stream::RetentionPolicy::WorkQueue,
        storage: jetstream::stream::StorageType::File,
        max_messages: 100_000,
        discard: jetstream::stream::DiscardPolicy::Old,
        duplicate_window: std::time::Duration::from_secs(120),
        ..Default::default()
    };

    match js.get_stream(STREAM_AGENT_TASKS).await {
        Ok(existing) => {
            info!(
                stream = STREAM_AGENT_TASKS,
                msgs = existing.cached_info().state.messages,
                "Stream already exists"
            );
        }
        Err(_) => {
            js.create_stream(stream_config).await?;
            info!(stream = STREAM_AGENT_TASKS, "Created JetStream stream");
        }
    }

    Ok(())
}

/// Ensure the durable pull consumer exists on the AGENT_TASKS stream.
pub async fn ensure_consumer(js: &jetstream::Context) -> Result<jetstream::consumer::PullConsumer> {
    let stream = js.get_stream(STREAM_AGENT_TASKS).await?;

    let consumer_config = jetstream::consumer::pull::Config {
        durable_name: Some(CONSUMER_AGENT_WORKERS.to_string()),
        ack_policy: jetstream::consumer::AckPolicy::Explicit,
        ack_wait: std::time::Duration::from_secs(60),
        max_deliver: 3,
        filter_subject: "agent.tasks.>".to_string(),
        ..Default::default()
    };

    let consumer = stream
        .get_or_create_consumer(CONSUMER_AGENT_WORKERS, consumer_config)
        .await?;

    info!(
        consumer = CONSUMER_AGENT_WORKERS,
        "Durable pull consumer ready"
    );

    Ok(consumer)
}

/// Ensure all required KV buckets exist.
pub async fn ensure_kv_buckets(js: &jetstream::Context) -> Result<KvBuckets> {
    let agent_state = get_or_create_kv_bucket(js, KV_AGENT_STATE, Some(3600)).await?;
    let sessions = get_or_create_kv_bucket(js, KV_SESSIONS, Some(86400)).await?;
    let config = get_or_create_kv_bucket(js, KV_CONFIG, None).await?;

    info!("All KV buckets ready");
    Ok(KvBuckets {
        agent_state,
        sessions,
        config,
    })
}

/// Container for all KV bucket handles.
pub struct KvBuckets {
    pub agent_state: kv::Store,
    pub sessions: kv::Store,
    pub config: kv::Store,
}

/// Create or open a KV bucket. Public so the main module can create
/// additional buckets (e.g. `cost-accounting`).
pub async fn get_or_create_kv_bucket(
    js: &jetstream::Context,
    name: &str,
    ttl_secs: Option<u64>,
) -> Result<kv::Store> {
    match js.get_key_value(name).await {
        Ok(store) => {
            info!(bucket = name, "KV bucket exists");
            Ok(store)
        }
        Err(_) => {
            let mut config = kv::Config {
                bucket: name.to_string(),
                history: 5,
                storage: jetstream::stream::StorageType::File,
                ..Default::default()
            };
            if let Some(ttl) = ttl_secs {
                config.max_age = std::time::Duration::from_secs(ttl);
            }
            let store = js.create_key_value(config).await?;
            info!(bucket = name, ttl_secs = ?ttl_secs, "Created KV bucket");
            Ok(store)
        }
    }
}
