"""SuperAI plugin package for cross-os-test-qa."""

from .cross_os_test_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_encoding_calls,
    audit_python_portability,
    batch_audit_sources,
    explain_portability_rule,
    handle_tool_call,
    main,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_encoding_calls",
    "audit_python_portability",
    "batch_audit_sources",
    "explain_portability_rule",
    "handle_tool_call",
    "main",
]
