"""Multi-Annotator Agreement & Golden-Set QA plugin exports."""

from .eval_human_kappa import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_confusion_matrix,
    compute_fleiss_kappa,
    handle_tool_call,
    pairwise_cohen_kappa,
    triage_disagreements,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "pairwise_cohen_kappa",
    "compute_fleiss_kappa",
    "build_confusion_matrix",
    "triage_disagreements",
]
