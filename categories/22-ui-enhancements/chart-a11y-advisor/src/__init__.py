"""Public exports for superai-chart-a11y-advisor."""

from .chart_a11y_advisor import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_chart_a11y,
    build_fallback_table_html,
    check_palette_contrast,
    generate_chart_alt_text,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_chart_a11y",
    "build_fallback_table_html",
    "check_palette_contrast",
    "generate_chart_alt_text",
    "handle_tool_call",
]
