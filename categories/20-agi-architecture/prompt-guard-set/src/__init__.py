"""SuperAI plugin package for prompt-guard-set."""

from .prompt_guard_set import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_suite_coverage,
    diff_suite_runs,
    generate_guard_suite,
    handle_tool_call,
    score_suite_responses,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_suite_coverage",
    "diff_suite_runs",
    "generate_guard_suite",
    "handle_tool_call",
    "score_suite_responses",
]
