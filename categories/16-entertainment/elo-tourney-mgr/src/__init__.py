"""Public package exports for elo-tourney-mgr."""

from .elo_tourney_mgr import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_standings,
    generate_round_robin,
    generate_swiss_pairings,
    handle_tool_call,
    update_elo_ratings,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compute_standings",
    "generate_round_robin",
    "generate_swiss_pairings",
    "handle_tool_call",
    "update_elo_ratings",
]
