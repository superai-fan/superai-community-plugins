"""Email Quote-Stripper & Thread Normalizer plugin exports."""

from .email_thread_clean import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    normalize_email_thread,
    strip_email_quotes,
    strip_legal_footers,
    summarize_thread_compression,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "strip_email_quotes",
    "strip_legal_footers",
    "normalize_email_thread",
    "summarize_thread_compression",
    "handle_tool_call",
    "main",
]
