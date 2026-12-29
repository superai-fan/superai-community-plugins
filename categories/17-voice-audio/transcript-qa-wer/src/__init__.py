"""Pure-Python ASR Transcript WER, CER & Diff Evaluator plugin."""

from .transcript_qa_wer import (
    PLUGIN_ID,
    TOOL_SPEC,
    aligned_transcript_diff,
    compute_cer,
    compute_wer,
    evaluate_asr_batch,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "aligned_transcript_diff",
    "compute_cer",
    "compute_wer",
    "evaluate_asr_batch",
    "handle_tool_call",
]
