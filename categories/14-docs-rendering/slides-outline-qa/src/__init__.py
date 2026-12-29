"""Executive Presentation Storyline & Arc QA plugin package."""

from .slides_outline_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_slide_outline,
    check_pacing_budget,
    generate_scqa_outline,
    handle_tool_call,
    render_outline_review_markdown,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_slide_outline",
    "check_pacing_budget",
    "generate_scqa_outline",
    "handle_tool_call",
    "render_outline_review_markdown",
]
