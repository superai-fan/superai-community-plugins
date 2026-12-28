"""SuperAI plugin exports for offline-sync-diff."""

from .offline_sync_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_json_patch,
    canonical_snapshot_hash,
    compute_json_patch,
    handle_tool_call,
    main,
    reconcile_three_way,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compute_json_patch",
    "apply_json_patch",
    "reconcile_three_way",
    "canonical_snapshot_hash",
    "handle_tool_call",
    "main",
]
