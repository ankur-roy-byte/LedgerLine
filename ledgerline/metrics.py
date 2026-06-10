"""Prometheus metrics (Phase 9).

``prometheus-flask-exporter`` auto-instruments every route (latency, status
codes) and exposes ``/metrics``. We add a few domain-specific counters that the
command handlers and projectors increment directly.
"""
from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram
from prometheus_flask_exporter import PrometheusMetrics

# Domain counters — incremented from application/infrastructure code.
commands_total = Counter(
    "ledgerline_commands_total", "Commands dispatched", ["command", "outcome"]
)
events_appended_total = Counter(
    "ledgerline_events_appended_total", "Events appended to the store", ["event_type"]
)
projection_lag = Histogram(
    "ledgerline_projection_apply_seconds", "Time to apply one event in a projector", ["projector"]
)
concurrency_conflicts_total = Counter(
    "ledgerline_concurrency_conflicts_total", "Optimistic concurrency rejections"
)
saga_transitions_total = Counter(
    "ledgerline_saga_transitions_total", "Transfer saga state transitions", ["to_state"]
)

# Outbox health (updated by the publisher worker once per polling cycle).
outbox_unpublished_count = Gauge(
    "ledgerline_outbox_unpublished_count", "Outbox rows awaiting publication"
)
outbox_oldest_unpublished_seconds = Gauge(
    "ledgerline_outbox_oldest_unpublished_seconds", "Age of the oldest unpublished outbox row"
)
outbox_publish_attempts_total = Counter(
    "ledgerline_outbox_publish_attempts_total", "Outbox publish attempts", ["outcome"]
)


def init_metrics(app) -> PrometheusMetrics:
    metrics = PrometheusMetrics(app, group_by="endpoint")
    metrics.info("ledgerline_app_info", "Application info", version="0.1.0")
    return metrics
