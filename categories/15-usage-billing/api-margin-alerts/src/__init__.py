"""Public exports for the api-margin-alerts plugin."""

from .api_margin_alerts import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_whale_concentration,
    evaluate_tenant_margins,
    handle_tool_call,
    recommend_pricing_fixes,
    simulate_portfolio_repricing,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "detect_whale_concentration",
    "evaluate_tenant_margins",
    "handle_tool_call",
    "recommend_pricing_fixes",
    "simulate_portfolio_repricing",
]
