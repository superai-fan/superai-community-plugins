"""SuperAI plugin package for schema-align-eval."""

from .schema_align_eval import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_models,
    grade_conformance,
    handle_tool_call,
    profile_field_errors,
    summarize_schema_strictness,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_models",
    "grade_conformance",
    "handle_tool_call",
    "profile_field_errors",
    "summarize_schema_strictness",
]
