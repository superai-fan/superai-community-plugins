"""Public package exports for chess-pgn-stats."""

from .chess_pgn_stats import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_opening_stats,
    compute_player_report,
    handle_tool_call,
    parse_pgn_collection,
    render_stats_markdown,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_opening_stats",
    "compute_player_report",
    "handle_tool_call",
    "parse_pgn_collection",
    "render_stats_markdown",
]
