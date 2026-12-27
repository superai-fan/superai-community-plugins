"""Python AST Dead-Symbol & Unused-Import Auditor plugin exports."""

from .dead_code_finder import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dead_code,
    find_dead_private_symbols,
    find_unreachable_code,
    find_unused_imports,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_dead_code",
    "find_dead_private_symbols",
    "find_unreachable_code",
    "find_unused_imports",
    "handle_tool_call",
]
