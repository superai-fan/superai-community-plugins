"""SuperAI plugin package for react-trace-score."""

from .react_trace_score import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_grounding,
    compare_trace_batch,
    grade_react_trace,
    handle_tool_call,
    parse_react_text,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "check_grounding",
    "compare_trace_batch",
    "grade_react_trace",
    "handle_tool_call",
    "parse_react_text",
]
