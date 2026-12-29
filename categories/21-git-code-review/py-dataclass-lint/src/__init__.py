"""py-dataclass-lint package exports."""

from .py_dataclass_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dataclass_issues,
    handle_tool_call,
    inspect_dataclasses,
    render_dataclass_report,
    suggest_dataclass_fixes,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "inspect_dataclasses",
    "audit_dataclass_issues",
    "suggest_dataclass_fixes",
    "render_dataclass_report",
]
