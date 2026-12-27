"""SuperAI plugin package for Billing Anomaly Threshold & Alert Tuner."""

from .cost_alert_tuning import (
    PLUGIN_ID,
    TOOL_SPEC,
    backtest_alert_rule,
    compare_rule_families,
    handle_tool_call,
    recommend_alert_config,
    sweep_optimal_threshold,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "backtest_alert_rule",
    "compare_rule_families",
    "handle_tool_call",
    "recommend_alert_config",
    "sweep_optimal_threshold",
]
