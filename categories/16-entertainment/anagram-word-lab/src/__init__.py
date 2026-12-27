"""SuperAI Bilingual Wordplay, Palindrome & Rhymes plugin package."""

from .anagram_word_lab import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_palindrome,
    check_word_constraints,
    find_anagrams,
    generate_word_puzzle,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "check_palindrome",
    "find_anagrams",
    "check_word_constraints",
    "generate_word_puzzle",
    "handle_tool_call",
]
