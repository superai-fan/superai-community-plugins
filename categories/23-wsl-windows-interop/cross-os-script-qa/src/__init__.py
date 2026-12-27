"""SuperAI plugin package for cross-os-script-qa."""

from .cross_os_script_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_scripts_map,
    audit_single_script,
    explain_script_rules,
    handle_tool_call,
    main,
    suggest_portable_rewrites,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_scripts_map",
    "audit_single_script",
    "explain_script_rules",
    "handle_tool_call",
    "main",
    "suggest_portable_rewrites",
]
