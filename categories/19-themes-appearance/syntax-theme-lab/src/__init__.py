"""Public package exports for superai-syntax-theme-lab."""

from .syntax_theme_lab import (
    PLUGIN_ID,
    SYNTAX_PRESETS,
    TOOL_SPEC,
    audit_syntax_theme,
    export_syntax_theme,
    get_syntax_preset,
    handle_tool_call,
    tune_comment_contrast,
)

__all__ = [
    "PLUGIN_ID",
    "SYNTAX_PRESETS",
    "TOOL_SPEC",
    "audit_syntax_theme",
    "export_syntax_theme",
    "get_syntax_preset",
    "handle_tool_call",
    "tune_comment_contrast",
]
