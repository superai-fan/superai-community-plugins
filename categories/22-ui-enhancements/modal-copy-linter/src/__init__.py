"""Public exports for superai-modal-copy-linter."""

from .modal_copy_linter import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_confirmation_dialog,
    check_button_separation,
    handle_tool_call,
    render_dialog_preview_html,
    suggest_safe_copy,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_confirmation_dialog",
    "check_button_separation",
    "handle_tool_call",
    "render_dialog_preview_html",
    "suggest_safe_copy",
]
