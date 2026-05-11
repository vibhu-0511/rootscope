"""OpenTelemetry initialisation — call once at application startup.

Gracefully no-ops when OTEL_ENDPOINT is unset or the SDK is missing.
"""

from __future__ import annotations

import structlog

log = structlog.get_logger(__name__)


def configure_telemetry() -> None:
    """Wire up OTel TracerProvider + FastAPI/SQLAlchemy instrumentation."""
    try:
        from app.config import get_settings

        settings = get_settings()
        if not settings.otel_endpoint:
            log.debug("telemetry.skipped", reason="OTEL_ENDPOINT not set")
            return

        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import SERVICE_NAME, Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        resource = Resource(attributes={SERVICE_NAME: "rootscope-backend"})
        provider = TracerProvider(resource=resource)
        exporter = OTLPSpanExporter(endpoint=settings.otel_endpoint, insecure=True)
        provider.add_span_processor(BatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)

        _try_instrument_fastapi()
        _try_instrument_sqlalchemy()

        log.info("telemetry.configured", endpoint=settings.otel_endpoint)
    except Exception as exc:
        log.warning("telemetry.setup_failed", error=str(exc))


def _try_instrument_fastapi() -> None:
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor().instrument()
    except Exception as exc:
        log.debug("telemetry.fastapi_instrument_failed", error=str(exc))


def _try_instrument_sqlalchemy() -> None:
    try:
        from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

        SQLAlchemyInstrumentor().instrument()
    except Exception as exc:
        log.debug("telemetry.sqlalchemy_instrument_failed", error=str(exc))
