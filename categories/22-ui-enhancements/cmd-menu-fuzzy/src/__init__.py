"""Public exports for superai-cmd-menu-fuzzy."""

from .cmd_menu_fuzzy import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_command_catalog,
    fuzzy_rank_commands,
    group_command_results,
    handle_tool_call,
    highlight_match_html,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_command_catalog",
    "fuzzy_rank_commands",
    "group_command_results",
    "handle_tool_call",
    "highlight_match_html",
]
