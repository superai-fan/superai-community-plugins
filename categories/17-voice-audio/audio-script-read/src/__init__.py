"""Pure-Python Multilingual Narration Timing & Budgeter plugin."""

from .audio_script_read import (
    PLUGIN_ID,
    TOOL_SPEC,
    budget_script_sections,
    compare_language_runtimes,
    estimate_narration_time,
    handle_tool_call,
    suggest_script_trims,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "budget_script_sections",
    "compare_language_runtimes",
    "estimate_narration_time",
    "handle_tool_call",
    "suggest_script_trims",
]
