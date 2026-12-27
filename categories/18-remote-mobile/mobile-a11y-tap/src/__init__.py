"""Public exports for the mobile-a11y-tap plugin."""

from .mobile_a11y_tap import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_touch_targets,
    check_target_spacing,
    handle_tool_call,
    render_touch_heatmap_svg,
    score_thumb_zones,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "audit_touch_targets",
    "score_thumb_zones",
    "check_target_spacing",
    "render_touch_heatmap_svg",
]
