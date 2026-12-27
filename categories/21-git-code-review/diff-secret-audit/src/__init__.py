"""Pre-Push Diff Hygiene & Credential Pattern Gate plugin exports."""

from .diff_secret_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_diff_hygiene,
    evaluate_prepush_gate,
    handle_tool_call,
    measure_entropy_strings,
    scan_diff_credentials,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "check_diff_hygiene",
    "evaluate_prepush_gate",
    "handle_tool_call",
    "measure_entropy_strings",
    "scan_diff_credentials",
]
