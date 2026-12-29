"""SuperAI Bilingual & Diagonal Word-Search Forge plugin package."""

from .word_search_multi import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_word_search,
    handle_tool_call,
    render_puzzle,
    solve_word_search,
    verify_puzzle,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "generate_word_search",
    "solve_word_search",
    "verify_puzzle",
    "render_puzzle",
    "handle_tool_call",
]
