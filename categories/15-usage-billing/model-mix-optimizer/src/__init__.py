"""SuperAI plugin package for Multi-Model Portfolio Cost-Quality Solver."""

from .model_mix_optimizer import (
    PLUGIN_ID,
    TOOL_SPEC,
    evaluate_portfolio,
    handle_tool_call,
    recommend_model_downgrades,
    solve_model_portfolio,
    sweep_budget_quality_curve,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "evaluate_portfolio",
    "handle_tool_call",
    "recommend_model_downgrades",
    "solve_model_portfolio",
    "sweep_budget_quality_curve",
]
