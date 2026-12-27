"""Multi-Class Classification & Calibration QA plugin exports."""

from .eval_conf_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    classification_report,
    handle_tool_call,
    measure_calibration,
    sweep_binary_threshold,
    top_confusion_pairs,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "classification_report",
    "measure_calibration",
    "sweep_binary_threshold",
    "top_confusion_pairs",
]
