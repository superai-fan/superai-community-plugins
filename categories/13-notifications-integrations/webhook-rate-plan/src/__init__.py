"""Outbound Webhook Concurrency & Queue Planner plugin exports."""

from .webhook_rate_plan import (
    PLUGIN_ID,
    TOOL_SPEC,
    allocate_tenant_concurrency,
    handle_tool_call,
    main,
    plan_burst_backoff,
    simulate_outbound_queue,
    size_worker_pool,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "size_worker_pool",
    "allocate_tenant_concurrency",
    "simulate_outbound_queue",
    "plan_burst_backoff",
    "handle_tool_call",
    "main",
]
