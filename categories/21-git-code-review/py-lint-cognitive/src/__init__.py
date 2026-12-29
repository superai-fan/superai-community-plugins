"""py-lint-cognitive package exports."""

from .py_lint_cognitive import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_class_cohesion,
    analyze_function_coupling,
    handle_tool_call,
    render_architecture_report,
    suggest_class_splits,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "analyze_class_cohesion",
    "analyze_function_coupling",
    "suggest_class_splits",
    "render_architecture_report",
]
