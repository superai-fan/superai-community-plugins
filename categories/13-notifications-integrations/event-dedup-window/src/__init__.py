"""Idempotent Event Stream & Outbox Simulator plugin exports."""

from .event_dedup_window import (
    PLUGIN_ID,
    TOOL_SPEC,
    evaluate_watermark_lag,
    handle_tool_call,
    main,
    plan_dlq_replay,
    simulate_dedup_stream,
    simulate_outbox_relay,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "simulate_dedup_stream",
    "simulate_outbox_relay",
    "evaluate_watermark_lag",
    "plan_dlq_replay",
    "handle_tool_call",
    "main",
]
