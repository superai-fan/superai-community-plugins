"""SuperAI plugin package for mcp-schema-fuzzer."""

from .mcp_schema_fuzzer import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_token_bloat,
    audit_tool_specs,
    generate_boundary_cases,
    handle_tool_call,
    validate_payload,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_token_bloat",
    "audit_tool_specs",
    "generate_boundary_cases",
    "handle_tool_call",
    "validate_payload",
]
