"""Public exports for the pwa-manifest-audit plugin."""

from .pwa_manifest_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_icon_matrix,
    audit_pwa_manifest,
    check_scope_alignment,
    generate_sw_cache_plan,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "audit_pwa_manifest",
    "analyze_icon_matrix",
    "check_scope_alignment",
    "generate_sw_cache_plan",
]
