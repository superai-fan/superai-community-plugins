"""Public exports for superai-color-token-lint."""

from .color_token_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_theme_readiness,
    handle_tool_call,
    map_colors_to_tokens,
    rewrite_colors_to_tokens,
    scan_hardcoded_colors,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_theme_readiness",
    "handle_tool_call",
    "map_colors_to_tokens",
    "rewrite_colors_to_tokens",
    "scan_hardcoded_colors",
]
