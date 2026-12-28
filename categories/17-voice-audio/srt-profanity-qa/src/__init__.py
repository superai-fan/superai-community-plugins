"""Pure-Python Broadcast Subtitle Compliance & Masking plugin."""

from .srt_profanity_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_compliance_report,
    handle_tool_call,
    mask_subtitle_terms,
    scan_subtitle_terms,
    summarize_term_hits,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_compliance_report",
    "handle_tool_call",
    "mask_subtitle_terms",
    "scan_subtitle_terms",
    "summarize_term_hits",
]
