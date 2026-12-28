"""SuperAI plugin exports for subtitle-sync-qa."""

from .subtitle_sync_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_multilang_pack,
    compare_track_sync,
    detect_orphan_flashes,
    estimate_track_drift,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_multilang_pack",
    "compare_track_sync",
    "detect_orphan_flashes",
    "estimate_track_drift",
    "handle_tool_call",
]
