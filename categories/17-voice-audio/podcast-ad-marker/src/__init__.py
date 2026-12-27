"""SuperAI plugin exports for podcast-ad-marker."""

from .podcast_ad_marker import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_ad_placement,
    export_ad_cue_sheet,
    find_ad_markers,
    handle_tool_call,
    score_candidate_breaks,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_ad_placement",
    "export_ad_cue_sheet",
    "find_ad_markers",
    "handle_tool_call",
    "score_candidate_breaks",
]
