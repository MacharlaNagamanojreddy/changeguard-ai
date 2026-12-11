"""OpenTelemetry tracing. Off unless OTEL_EXPORTER is set; then spans are no longer no-ops.

Spans carry ids, counts and timings only, never repository content.
"""

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

from app.config import get_settings

tracer = trace.get_tracer("changeguard")


def setup_tracing(service: str, app: FastAPI | None = None) -> None:
    settings = get_settings()
    if settings.otel_exporter == "none":
        return
    provider = TracerProvider(resource=Resource.create({"service.name": service}))
    exporter = (
        ConsoleSpanExporter()
        if settings.otel_exporter == "console"
        else OTLPSpanExporter(endpoint=f"{settings.otel_endpoint.rstrip('/')}/v1/traces")
    )
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    if app is not None:
        FastAPIInstrumentor.instrument_app(app)
