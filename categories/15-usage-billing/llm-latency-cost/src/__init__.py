"""SuperAI plugin package for Cost-vs-Latency Pareto Frontier Analyzer."""

from .llm_latency_cost import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_e2e_latency,
    compute_pareto_models,
    handle_tool_call,
    recommend_under_constraints,
    render_pareto_svg,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_e2e_latency",
    "compute_pareto_models",
    "handle_tool_call",
    "recommend_under_constraints",
    "render_pareto_svg",
]
