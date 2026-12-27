"""Public exports for superai-aria-dialog-lint."""

from .aria_dialog_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_aria_components,
    audit_combobox_accordion,
    audit_dialog_pattern,
    audit_tabs_pattern,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_aria_components",
    "audit_combobox_accordion",
    "audit_dialog_pattern",
    "audit_tabs_pattern",
    "handle_tool_call",
]
