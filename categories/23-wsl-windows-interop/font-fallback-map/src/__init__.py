"""Cross-OS Terminal & Editor Font Fallback Map package exports."""

from .font_fallback_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_font_stack,
    build_fallback_stack,
    compare_os_coverage,
    export_editor_config,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_font_stack",
    "build_fallback_stack",
    "compare_os_coverage",
    "export_editor_config",
    "handle_tool_call",
]
