"""Engineering Design Doc & RFC Quality Scorer plugin package."""

from .tech_spec_scorer import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_spec_revisions,
    generate_spec_template,
    handle_tool_call,
    render_scorecard_markdown,
    score_tech_spec,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_spec_revisions",
    "generate_spec_template",
    "handle_tool_call",
    "render_scorecard_markdown",
    "score_tech_spec",
]
