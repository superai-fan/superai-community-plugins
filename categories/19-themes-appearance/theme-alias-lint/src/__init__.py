"""Public exports for the theme-alias-lint plugin."""

from .theme_alias_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_layer_summary,
    find_unused_primitives,
    handle_tool_call,
    lint_token_layers,
    main,
    trace_alias_chain,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_layer_summary",
    "find_unused_primitives",
    "handle_tool_call",
    "lint_token_layers",
    "main",
    "trace_alias_chain",
]
