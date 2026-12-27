"""Public package exports for superai-css-var-migrator."""

from .css_var_migrator import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_custom_props,
    extract_literals,
    handle_tool_call,
    migrate_css_tokens,
    prune_unused_vars,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_custom_props",
    "extract_literals",
    "handle_tool_call",
    "migrate_css_tokens",
    "prune_unused_vars",
]
