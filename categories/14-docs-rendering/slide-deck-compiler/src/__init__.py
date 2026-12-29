"""Markdown Slide Deck Compiler plugin package."""

from .slide_deck_compiler import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_html_deck,
    estimate_talk_time,
    handle_tool_call,
    lint_deck_density,
    parse_deck,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_html_deck",
    "estimate_talk_time",
    "handle_tool_call",
    "lint_deck_density",
    "parse_deck",
]
