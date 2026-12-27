"""MCP Tool Description Ambiguity Linter plugin exports."""

from .agent_tool_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_tool_catalog,
    audit_tool_spec,
    check_param_depth,
    handle_tool_call,
    suggest_description_fixes,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "audit_tool_spec",
    "audit_tool_catalog",
    "check_param_depth",
    "suggest_description_fixes",
]
