"""Near-Duplicate Corpus Chunk Deduplicator plugin exports."""

from .rag_dedup_chunks import (
    PLUGIN_ID,
    TOOL_SPEC,
    deduplicate_chunks,
    estimate_minhash_similarity,
    find_duplicate_pairs,
    handle_tool_call,
    summarize_corpus_redundancy,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "find_duplicate_pairs",
    "deduplicate_chunks",
    "estimate_minhash_similarity",
    "summarize_corpus_redundancy",
]
