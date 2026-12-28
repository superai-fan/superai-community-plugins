"""SuperAI plugin package for Token-Budget Batch Job Slicer & Cost Pack."""

from .llm_batch_chunker import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_retry_manifest,
    estimate_batch_pack_cost,
    handle_tool_call,
    slice_batch_jobs,
    validate_shard_limits,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_retry_manifest",
    "estimate_batch_pack_cost",
    "handle_tool_call",
    "slice_batch_jobs",
    "validate_shard_limits",
]
