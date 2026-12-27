"""SuperAI plugin package for eval-ci-gatekeeper."""

from .eval_ci_gatekeeper import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_slices,
    handle_tool_call,
    render_ci_report_md,
    run_release_gate,
    validate_gate_policy,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_slices",
    "handle_tool_call",
    "render_ci_report_md",
    "run_release_gate",
    "validate_gate_policy",
]
