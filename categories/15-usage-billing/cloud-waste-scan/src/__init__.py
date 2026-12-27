"""Public exports for the cloud-waste-scan plugin."""

from .cloud_waste_scan import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_cleanup_plan,
    handle_tool_call,
    scan_orphan_resources,
    score_hygiene_index,
    summarize_waste_by_category,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "generate_cleanup_plan",
    "handle_tool_call",
    "scan_orphan_resources",
    "score_hygiene_index",
    "summarize_waste_by_category",
]
