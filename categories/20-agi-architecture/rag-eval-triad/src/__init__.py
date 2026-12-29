"""SuperAI plugin package for rag-eval-triad."""

from .rag_eval_triad import (
    PLUGIN_ID,
    TOOL_SPEC,
    batch_score_triad,
    diagnose_failure_mode,
    find_evidence_spans,
    handle_tool_call,
    score_rag_triad,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "batch_score_triad",
    "diagnose_failure_mode",
    "find_evidence_spans",
    "handle_tool_call",
    "score_rag_triad",
]
