"""SuperAI plugin package for guardrail-rule-sim."""

from .guardrail_rule_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_rules,
    handle_tool_call,
    reorder_for_latency,
    simulate_latency_budget,
    simulate_pipeline,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_rules",
    "handle_tool_call",
    "reorder_for_latency",
    "simulate_latency_budget",
    "simulate_pipeline",
]
