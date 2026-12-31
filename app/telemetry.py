"""OpenTelemetry setup with Langfuse traces and Prometheus metrics."""

import logging
import os
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI
from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider

from app.config import Settings

logger = logging.getLogger("runbookcopilot")


@dataclass
class TelemetryRuntime:
    """Providers that must flush and stop during application shutdown."""

    tracer_provider: TracerProvider
    meter_provider: MeterProvider
    langfuse_client: Any | None = None

    def shutdown(self) -> None:
        if self.langfuse_client is not None:
            self.langfuse_client.shutdown()
        self.tracer_provider.force_flush(timeout_millis=5_000)
        self.meter_provider.force_flush(timeout_millis=5_000)
        self.tracer_provider.shutdown()
        self.meter_provider.shutdown()


def _should_export_span(span: ReadableSpan) -> bool:
    """Export chat/RAG app spans and their request roots, not DB/cache noise."""

    attributes = span.attributes or {}
    if any(key.startswith("gen_ai.") for key in attributes):
        return True

    scope_name = span.instrumentation_scope.name
    if scope_name in {
        "app.api.routes.chat",
        "app.graph.workflow",
        "app.services.embeddings",
        "app.services.retrieval",
    }:
        return True

    if scope_name.startswith("opentelemetry.instrumentation.fastapi"):
        return attributes.get("http.route") in {"/chat", "/chat/stream"}

    return False


def setup_telemetry(app: FastAPI, settings: Settings) -> TelemetryRuntime | None:
    """Configure OTel once; traces go to Langfuse and metrics to Prometheus."""

    if settings.otel_sdk_disabled:
        logger.info("telemetry.disabled reason=otel_sdk_disabled")
        return None

    resource = Resource.create(
        {
            "service.name": "runbook-copilot",
            "deployment.environment.name": settings.app_env,
        }
    )
    tracer_provider = TracerProvider(resource=resource)

    public_key = (
        settings.langfuse_public_key.get_secret_value().strip()
        if settings.langfuse_public_key
        else ""
    )
    secret_key = (
        settings.langfuse_secret_key.get_secret_value().strip()
        if settings.langfuse_secret_key
        else ""
    )
    langfuse_client = None
    if public_key and secret_key:
        try:
            from langfuse import Langfuse

            langfuse_client = Langfuse(
                public_key=public_key,
                secret_key=secret_key,
                base_url=settings.langfuse_base_url,
                environment=settings.app_env,
                tracer_provider=tracer_provider,
                should_export_span=_should_export_span,
            )
        except Exception as exc:
            logger.warning("langfuse.exporter_unavailable error_type=%s", type(exc).__name__)
        else:
            logger.info("langfuse.exporter_enabled base_url=%s", settings.langfuse_base_url)
    else:
        logger.info("langfuse.exporter_disabled reason=missing_credentials")

    trace.set_tracer_provider(tracer_provider)

    metrics_endpoint = os.getenv(
        "OTEL_EXPORTER_OTLP_METRICS_ENDPOINT",
        "http://localhost:9090/api/v1/otlp/v1/metrics",
    )
    metric_reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(endpoint=metrics_endpoint),
        export_interval_millis=10_000,
    )
    meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
    metrics.set_meter_provider(meter_provider)

    FastAPIInstrumentor.instrument_app(
        app,
        excluded_urls="health",
        exclude_spans=["receive", "send"],
    )
    RedisInstrumentor().instrument()

    return TelemetryRuntime(tracer_provider, meter_provider, langfuse_client)
