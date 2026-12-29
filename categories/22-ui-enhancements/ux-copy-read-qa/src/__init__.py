"""Public exports for superai-ux-copy-read-qa."""

from .ux_copy_read_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_ui_strings,
    check_casing_consistency,
    compute_readability_grade,
    handle_tool_call,
    suggest_plain_language,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_ui_strings",
    "check_casing_consistency",
    "compute_readability_grade",
    "handle_tool_call",
    "suggest_plain_language",
]
