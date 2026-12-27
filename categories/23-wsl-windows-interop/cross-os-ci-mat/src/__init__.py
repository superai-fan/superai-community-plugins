"""SuperAI plugin package for cross-os-ci-mat."""

from .cross_os_ci_mat import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_matrix_coverage,
    estimate_matrix_cost,
    handle_tool_call,
    main,
    optimize_ci_matrix,
    render_matrix_yaml,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_matrix_coverage",
    "estimate_matrix_cost",
    "handle_tool_call",
    "main",
    "optimize_ci_matrix",
    "render_matrix_yaml",
]
