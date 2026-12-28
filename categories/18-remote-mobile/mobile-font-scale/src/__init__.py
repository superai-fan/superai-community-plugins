"""SuperAI plugin exports for mobile-font-scale."""

from .mobile_font_scale import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_font_scale_matrix,
    compute_text_wrap_metrics,
    handle_tool_call,
    main,
    render_font_scale_report_md,
    suggest_container_bounds,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_font_scale_matrix",
    "compute_text_wrap_metrics",
    "suggest_container_bounds",
    "render_font_scale_report_md",
    "handle_tool_call",
    "main",
]
