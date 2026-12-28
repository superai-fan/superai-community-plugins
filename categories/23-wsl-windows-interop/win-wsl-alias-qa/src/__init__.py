"""SuperAI plugin package for win-wsl-alias-qa."""

from .win_wsl_alias_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_alias_map,
    detect_alias_cycles,
    diff_alias_maps,
    handle_tool_call,
    main,
    parse_alias_lines,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_alias_map",
    "detect_alias_cycles",
    "diff_alias_maps",
    "handle_tool_call",
    "main",
    "parse_alias_lines",
]
