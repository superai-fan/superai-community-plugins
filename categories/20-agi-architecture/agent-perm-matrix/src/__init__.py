"""SuperAI plugin package for agent-perm-matrix."""

from .agent_perm_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_matrix,
    check_access,
    diff_matrices,
    handle_tool_call,
    render_matrix_md,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_matrix",
    "check_access",
    "diff_matrices",
    "handle_tool_call",
    "render_matrix_md",
]
