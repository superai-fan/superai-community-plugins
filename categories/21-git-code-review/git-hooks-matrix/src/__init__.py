"""git-hooks-matrix package exports."""

from .git_hooks_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_slow_hooks,
    compare_hook_ci_parity,
    handle_tool_call,
    render_parity_matrix,
    score_parity_maturity,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "compare_hook_ci_parity",
    "audit_slow_hooks",
    "score_parity_maturity",
    "render_parity_matrix",
]
