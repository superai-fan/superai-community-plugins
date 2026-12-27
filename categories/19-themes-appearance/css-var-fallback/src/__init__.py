"""Public exports for the css-var-fallback plugin."""

from .css_var_fallback import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_css_vars,
    build_var_graph,
    handle_tool_call,
    inject_safe_fallbacks,
    main,
    resolve_var_value,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_css_vars",
    "build_var_graph",
    "handle_tool_call",
    "inject_safe_fallbacks",
    "main",
    "resolve_var_value",
]
