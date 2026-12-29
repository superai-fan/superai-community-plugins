"""SuperAI plugin exports for voice-script-diff."""

from .voice_script_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_pickup_sheet,
    diff_voice_scripts,
    estimate_pickup_cost,
    handle_tool_call,
    verify_take_coverage,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_pickup_sheet",
    "diff_voice_scripts",
    "estimate_pickup_cost",
    "handle_tool_call",
    "verify_take_coverage",
]
