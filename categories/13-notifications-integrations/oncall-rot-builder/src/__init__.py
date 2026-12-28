"""Fair On-Call Rotation & Override Planner plugin exports."""

from .oncall_rot_builder import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_rotation_overrides,
    export_rotation_ics,
    generate_rotation_schedule,
    handle_tool_call,
    main,
    score_rotation_fairness,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "generate_rotation_schedule",
    "apply_rotation_overrides",
    "score_rotation_fairness",
    "export_rotation_ics",
    "handle_tool_call",
    "main",
]
