"""Large Tool-Result Truncator & Summarizer plugin exports."""

from .tool_output_trim import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    trim_auto,
    trim_json_payload,
    trim_log_output,
    trim_markdown_table,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "trim_json_payload",
    "trim_log_output",
    "trim_markdown_table",
    "trim_auto",
]
