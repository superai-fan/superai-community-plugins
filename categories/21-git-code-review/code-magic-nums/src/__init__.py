"""code-magic-nums package exports."""

from .code_magic_nums import (
    PLUGIN_ID,
    TOOL_SPEC,
    group_repeated_literals,
    handle_tool_call,
    render_magic_report,
    scan_magic_numbers,
    suggest_named_constants,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "scan_magic_numbers",
    "group_repeated_literals",
    "suggest_named_constants",
    "render_magic_report",
]
