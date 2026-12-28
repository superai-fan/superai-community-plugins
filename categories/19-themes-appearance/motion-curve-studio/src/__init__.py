"""Public package exports for superai-motion-curve-studio."""

from .motion_curve_studio import (
    BEZIER_PRESETS,
    PLUGIN_ID,
    SPRING_PRESETS,
    TOOL_SPEC,
    bezier_value_at,
    emit_css_motion,
    export_motion_tokens,
    handle_tool_call,
    sample_bezier,
    solve_spring,
    spring_from_duration_bounce,
)

__all__ = [
    "BEZIER_PRESETS",
    "PLUGIN_ID",
    "SPRING_PRESETS",
    "TOOL_SPEC",
    "bezier_value_at",
    "emit_css_motion",
    "export_motion_tokens",
    "handle_tool_call",
    "sample_bezier",
    "solve_spring",
    "spring_from_duration_bounce",
]
