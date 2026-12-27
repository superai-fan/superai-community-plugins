"""Public package exports for superai-css-anim-budget."""

from .css_anim_budget import (
    COMPOSITOR_PROPS,
    LAYOUT_PROPS,
    PAINT_PROPS,
    PLUGIN_ID,
    TOOL_SPEC,
    audit_animation_css,
    classify_css_property,
    evaluate_frame_budget,
    handle_tool_call,
    suggest_reduced_motion_patch,
)

__all__ = [
    "COMPOSITOR_PROPS",
    "LAYOUT_PROPS",
    "PAINT_PROPS",
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_animation_css",
    "classify_css_property",
    "evaluate_frame_budget",
    "handle_tool_call",
    "suggest_reduced_motion_patch",
]
