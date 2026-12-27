"""SuperAI plugin package for consensus-vote-eng."""

from .consensus_vote_eng import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    measure_calibration,
    ranked_choice_consensus,
    self_consistency_cluster,
    weighted_majority_vote,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "measure_calibration",
    "ranked_choice_consensus",
    "self_consistency_cluster",
    "weighted_majority_vote",
]
