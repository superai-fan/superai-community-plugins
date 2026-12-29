"""Prompt Clarity, Contradiction & Bloat QA plugin exports."""

from .prompt_lint_rules import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_output_spec,
    detect_contradictions,
    find_duplicate_sentences,
    handle_tool_call,
    lint_prompt,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "lint_prompt",
    "detect_contradictions",
    "find_duplicate_sentences",
    "check_output_spec",
]
