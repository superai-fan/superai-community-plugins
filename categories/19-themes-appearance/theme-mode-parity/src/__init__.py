"""Public exports for the theme-mode-parity plugin."""

from .theme_mode_parity import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_mode_parity,
    diff_theme_modes,
    export_tri_mode_css,
    handle_tool_call,
    main,
    synthesize_high_contrast,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_mode_parity",
    "diff_theme_modes",
    "export_tri_mode_css",
    "handle_tool_call",
    "main",
    "synthesize_high_contrast",
]
