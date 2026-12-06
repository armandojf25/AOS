//! Shared application state for the gateway.
//!
//! TODO: add a connection pool / reconnect logic if NATS drops

use async_nats::jetstream::kv;
use async_nats::Client;
use std::sync::Arc;
use tracing::info;

/// Application state shared across all request handlers.
#[derive(Clone)]
pub struct AppState {
    pub nats: Client,
    pub js: async_nats::jetstream::Context,
    /// KV bucket for per-task state written by the sidecar.
    pub kv_tasks: kv::Store,
    /// KV bucket for cost accounting counters.
    pub kv_costs: kv::Store,
}

impl AppState {
    pub async fn new(nats_url: &str) -> anyhow::Result<Self> {
        let nats = async_nats::connect(nats_url).await?;
        let js = async_nats::jetstream::new(nats.clone());

        let kv_tasks = Self::get_or_create_kv(&js, "agent-state", Some(3600)).await?;
        let kv_costs = Self::get_or_create_kv(&js, "cost-accounting", None).await?;

        Ok(Self {
            nats,
            js,
            kv_tasks,
            kv_costs,
        })
    }

    async fn get_or_create_kv(
        js: &async_nats::jetstream::Context,
        name: &str,
        ttl_secs: Option<u64>,
    ) -> anyhow::Result<kv::Store> {
        match js.get_key_value(name).await {
            Ok(store) => {
                info!(bucket = name, "KV bucket ready");
                Ok(store)
            }
            Err(_) => {
                let mut config = kv::Config {
                    bucket: name.to_string(),
                    history: 5,
                    storage: async_nats::jetstream::stream::StorageType::File,
                    ..Default::default()
                };
                if let Some(ttl) = ttl_secs {
                    config.max_age = std::time::Duration::from_secs(ttl);
                }
                let store = js.create_key_value(config).await?;
                info!(bucket = name, "Created KV bucket");
                Ok(store)
            }
        }
    }
}

/// Type alias for the shared state used in Axum extractors.
pub type SharedState = Arc<AppState>;
