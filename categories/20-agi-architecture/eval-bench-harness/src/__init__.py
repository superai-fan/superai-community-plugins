"""SuperAI plugin package for eval-bench-harness."""

from .eval_bench_harness import (
    PLUGIN_ID,
    TOOL_SPEC,
    agreement_and_regression,
    estimate_pass_at_k,
    handle_tool_call,
    rank_pairwise,
    score_responses,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "agreement_and_regression",
    "estimate_pass_at_k",
    "handle_tool_call",
    "rank_pairwise",
    "score_responses",
]
