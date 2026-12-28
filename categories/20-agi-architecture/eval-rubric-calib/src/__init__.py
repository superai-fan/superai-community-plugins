"""SuperAI plugin package for eval-rubric-calib."""

from .eval_rubric_calib import (
    PLUGIN_ID,
    TOOL_SPEC,
    calibrate_against_human,
    detect_score_drift,
    handle_tool_call,
    measure_position_bias,
    measure_verbosity_bias,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "calibrate_against_human",
    "detect_score_drift",
    "handle_tool_call",
    "measure_position_bias",
    "measure_verbosity_bias",
]
