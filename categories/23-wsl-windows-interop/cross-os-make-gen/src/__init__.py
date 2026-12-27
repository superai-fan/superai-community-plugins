"""SuperAI plugin package for cross-os-make-gen."""

from .cross_os_make_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    plan_execution_order,
    render_makefile,
    render_posix_runner,
    validate_task_graph,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "main",
    "plan_execution_order",
    "render_makefile",
    "render_posix_runner",
    "validate_task_graph",
]
