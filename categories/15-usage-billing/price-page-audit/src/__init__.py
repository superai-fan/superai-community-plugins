"""SuperAI plugin package for SaaS Pricing Tier Coherence & Margin QA."""

from .price_page_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_tier_coherence,
    audit_tier_margins,
    check_annual_discount_parity,
    handle_tool_call,
    score_pricing_page,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_tier_coherence",
    "audit_tier_margins",
    "check_annual_discount_parity",
    "handle_tool_call",
    "score_pricing_page",
]
