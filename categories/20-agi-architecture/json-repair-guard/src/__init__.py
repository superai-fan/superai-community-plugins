"""SuperAI plugin package for json-repair-guard."""

from .json_repair_guard import (
    PLUGIN_ID,
    TOOL_SPEC,
    diagnose_json_errors,
    extract_json_blocks,
    handle_tool_call,
    repair_and_validate,
    repair_json,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "diagnose_json_errors",
    "extract_json_blocks",
    "handle_tool_call",
    "repair_and_validate",
    "repair_json",
]
