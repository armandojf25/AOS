//! Cost accounting endpoint — reads accumulated cost data from NATS KV.

use axum::{extract::State, Json};
use serde::Serialize;
use std::sync::Arc;
use tracing::warn;
use utoipa::ToSchema;

use crate::error::ApiError;
use crate::state::AppState;

/// Cost summary response.
#[derive(Debug, Serialize, ToSchema)]
pub struct CostSummary {
    /// Total cost across all tasks (USD).
    pub total_cost_usd: f64,
    /// Total input tokens consumed.
    pub total_input_tokens: u64,
    /// Total output tokens generated.
    pub total_output_tokens: u64,
    /// Number of tasks completed.
    pub task_count: u64,
    /// Cost breakdown by agent.
    pub by_agent: Vec<AgentCost>,
    /// Cost breakdown by model.
    pub by_model: Vec<ModelCost>,
}

/// Cost attributed to a single agent.
#[derive(Debug, Serialize, ToSchema)]
pub struct AgentCost {
    pub agent: String,
    pub cost_usd: f64,
    pub input_tokens: u64,
    pub output_tokens: u64,
}

/// Cost attributed to a single model.
#[derive(Debug, Serialize, ToSchema)]
pub struct ModelCost {
    pub model: String,
    pub cost_usd: f64,
    pub calls: u64,
}

/// Get cost summary from NATS KV.
///
/// Reads the `totals` key from the `cost-accounting` KV bucket for
/// aggregate numbers. Per-agent and per-model breakdowns are computed
/// by scanning `task.*` keys and aggregating their cost metadata.
#[utoipa::path(
    get,
    path = "/api/v1/costs",
    responses(
        (status = 200, description = "Accumulated cost summary", body = CostSummary)
    ),
    tag = "costs"
)]
pub async fn get_costs(
    State(state): State<Arc<AppState>>,
) -> Result<Json<CostSummary>, ApiError> {
    // Read aggregate totals
    let (total_cost, total_input, total_output, task_count) =
        match state.kv_costs.get("totals").await {
            Ok(Some(entry)) => {
                let v: serde_json::Value =
                    serde_json::from_slice(&entry).unwrap_or_default();
                (
                    v["total_cost_usd"].as_f64().unwrap_or(0.0),
                    v["total_input_tokens"].as_u64().unwrap_or(0),
                    v["total_output_tokens"].as_u64().unwrap_or(0),
                    v["task_count"].as_u64().unwrap_or(0),
                )
            }
            Ok(None) => (0.0, 0, 0, 0),
            Err(e) => {
                warn!(error = %e, "Failed to read cost totals from KV");
                (0.0, 0, 0, 0)
            }
        };

    // Scan task cost records for per-agent and per-model breakdowns
    let mut agent_costs: std::collections::HashMap<String, (f64, u64, u64)> =
        std::collections::HashMap::new();
    let mut model_costs: std::collections::HashMap<String, (f64, u64)> =
        std::collections::HashMap::new();

    if let Ok(mut keys) = state.kv_costs.keys().await {
        use futures::StreamExt;
        while let Some(key_result) = keys.next().await {
            let key = match key_result {
                Ok(k) => k,
                Err(_) => continue,
            };
            if !key.starts_with("task.") {
                continue;
            }
            if let Ok(Some(entry)) = state.kv_costs.get(key).await {
                let v: serde_json::Value =
                    serde_json::from_slice(&entry).unwrap_or_default();

                // Per-agent breakdown
                if let Some(agents) = v.get("agents").and_then(|a| a.as_object()) {
                    for (agent, cost) in agents {
                        let entry = agent_costs.entry(agent.clone()).or_insert((0.0, 0, 0));
                        entry.0 += cost.as_f64().unwrap_or(0.0);
                    }
                }

                // Per-model breakdown
                if let Some(models) = v.get("models").and_then(|m| m.as_object()) {
                    for (model, cost) in models {
                        let entry = model_costs.entry(model.clone()).or_insert((0.0, 0));
                        entry.0 += cost.as_f64().unwrap_or(0.0);
                        entry.1 += 1;
                    }
                }
            }
        }
    }

    let by_agent: Vec<AgentCost> = agent_costs
        .into_iter()
        .map(|(agent, (cost_usd, input_tokens, output_tokens))| AgentCost {
            agent,
            cost_usd,
            input_tokens,
            output_tokens,
        })
        .collect();

    let by_model: Vec<ModelCost> = model_costs
        .into_iter()
        .map(|(model, (cost_usd, calls))| ModelCost {
            model,
            cost_usd,
            calls,
        })
        .collect();

    Ok(Json(CostSummary {
        total_cost_usd: total_cost,
        total_input_tokens: total_input,
        total_output_tokens: total_output,
        task_count,
        by_agent,
        by_model,
    }))
}
