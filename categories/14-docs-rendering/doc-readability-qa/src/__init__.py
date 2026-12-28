"""Bilingual Tech-Doc Readability & Style QA plugin package."""

from .doc_readability_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_readability_metrics,
    handle_tool_call,
    lint_tech_doc_style,
    render_qa_report_markdown,
    score_doc_quality,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compute_readability_metrics",
    "handle_tool_call",
    "lint_tech_doc_style",
    "render_qa_report_markdown",
    "score_doc_quality",
]
