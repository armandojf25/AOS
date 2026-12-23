//! OTel tracing setup. Exports spans via OTLP when configured.
//!
//! Set `OTEL_EXPORTER_OTLP_ENDPOINT` to enable (e.g. http://localhost:4317).
//! Works with Datadog Agent, Dynatrace, Jaeger, Grafana Tempo — anything OTLP.
//! When the env var is absent, falls back to stdout JSON logs only.

use tracing_subscriber::{layer::SubscriberExt, util::SubscriberInitExt, EnvFilter};

/// Initialise tracing. Call once at startup.
pub fn init() {
    let env_filter = EnvFilter::try_from_default_env()
        .unwrap_or_else(|_| "aos_gateway=debug,tower_http=debug".into());

    let otlp_endpoint = std::env::var("OTEL_EXPORTER_OTLP_ENDPOINT").ok();

    if let Some(ref endpoint) = otlp_endpoint {
        let otlp_filter = EnvFilter::try_from_default_env()
            .unwrap_or_else(|_| "aos_gateway=debug,tower_http=debug".into());
        match try_init_otlp(otlp_filter) {
            Ok(()) => {
                tracing::info!(endpoint = %endpoint, "OTel tracing → OTLP");
                return;
            }
            Err(e) => {
                eprintln!("OTLP init failed ({e}), falling back to stdout");
            }
        }
    }

    // Fallback: JSON to stdout only
    tracing_subscriber::registry()
        .with(env_filter)
        .with(tracing_subscriber::fmt::layer().json())
        .init();
}

fn try_init_otlp(env_filter: EnvFilter) -> Result<(), Box<dyn std::error::Error>> {
    use opentelemetry::KeyValue;
    use opentelemetry::trace::TracerProvider as _;
    use opentelemetry_otlp::SpanExporter;
    use opentelemetry_sdk::trace::TracerProvider;
    use opentelemetry_sdk::runtime::Tokio;
    use opentelemetry_sdk::Resource;
    use tracing_opentelemetry::OpenTelemetryLayer;

    let service_name = std::env::var("OTEL_SERVICE_NAME")
        .unwrap_or_else(|_| "aos-gateway".into());

    let resource = Resource::new(vec![
        KeyValue::new("service.name", service_name),
    ]);

    let exporter = SpanExporter::builder()
        .with_tonic()
        .build()?;

    let provider = TracerProvider::builder()
        .with_resource(resource)
        .with_batch_exporter(exporter, Tokio)
        .build();

    let tracer = provider.tracer("aos-gateway");

    tracing_subscriber::registry()
        .with(env_filter)
        .with(tracing_subscriber::fmt::layer().json())
        .with(OpenTelemetryLayer::new(tracer))
        .init();

    // Keep provider alive for shutdown
    opentelemetry::global::set_tracer_provider(provider);

    Ok(())
}

/// Flush pending spans. Call before process exit.
pub fn shutdown() {
    opentelemetry::global::shutdown_tracer_provider();
}
