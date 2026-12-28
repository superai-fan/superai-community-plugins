"""Golden Reference Version Diff & Drift QA plugin exports."""

from .eval_golden_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_golden_sets,
    handle_tool_call,
    measure_label_drift,
    render_changelog_md,
    score_comparability,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "diff_golden_sets",
    "measure_label_drift",
    "score_comparability",
    "render_changelog_md",
]
