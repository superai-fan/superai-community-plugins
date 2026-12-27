"""Public exports for the css-font-metric plugin."""

from .css_font_metric import (
    PLUGIN_ID,
    TOOL_SPEC,
    calc_font_overrides,
    estimate_cls_risk,
    generate_font_stack_css,
    handle_tool_call,
    list_fallback_profiles,
    main,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "calc_font_overrides",
    "estimate_cls_risk",
    "generate_font_stack_css",
    "handle_tool_call",
    "list_fallback_profiles",
    "main",
]
