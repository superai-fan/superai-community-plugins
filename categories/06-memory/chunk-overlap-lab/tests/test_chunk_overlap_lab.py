"""Tests for chunk-overlap-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chunk_overlap_lab as mod

SAMPLE_MD = """# Memory Architecture
Long term memory systems store concise facts across sessions. Clean document chunking keeps related ideas intact during retrieval.

## Chunking Strategies
Fixed token windows guarantee strict budgets. However, sentence boundary splitting prevents awkward mid-clause breaks.

## Evaluation Metrics
Track size distribution, boundary quality, and overlap redundancy. 中文段落也应当被正确切分并保留上下文。
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-chunk-overlap-lab"
    assert manifest["slug"] == "chunk-overlap-lab"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_chunk_fixed_token_overlap() -> None:
    out = mod.chunk_document(SAMPLE_MD, strategy="fixed_token", chunk_size=20, overlap=5)
    assert out["metrics"]["chunk_count"] >= 3
    assert out["chunks"][1]["overlap_prefix_chars"] > 0
    assert out["metrics"]["overlap_redundancy_ratio"] > 0


def test_chunk_sentence_and_cjk() -> None:
    out = mod.chunk_document(SAMPLE_MD, strategy="sentence", chunk_size=25, overlap=5)
    assert out["metrics"]["chunk_count"] >= 3
    assert out["metrics"]["boundary_quality_score"] >= 0.7


def test_chunk_markdown_header_preserves_breadcrumbs() -> None:
    out = mod.chunk_document(SAMPLE_MD, strategy="markdown_header", chunk_size=16, overlap=4, prepend_heading=True)
    assert out["metrics"]["heading_preservation_ratio"] == 1.0
    assert any("Chunking Strategies" in c["heading_path"] for c in out["chunks"])
    assert any("[Memory Architecture > Chunking Strategies]" in c["text"] for c in out["chunks"])


def test_chunk_recursive_strategy() -> None:
    out = mod.chunk_document(SAMPLE_MD, strategy="recursive", chunk_size=30, overlap=6)
    assert out["metrics"]["chunk_count"] >= 2
    assert out["metrics"]["size_distribution"]["max"] <= 40


def test_compare_strategies_ranks_all() -> None:
    out = mod.compare_strategies(SAMPLE_MD, chunk_size=30, overlap=6)
    assert len(out["comparison"]) == 4
    assert out["recommended_strategy"] == out["comparison"][0]["strategy"]
    scores = [row["composite_score"] for row in out["comparison"]]
    assert scores == sorted(scores, reverse=True)


def test_optimize_overlap_sweep() -> None:
    out = mod.optimize_overlap(
        SAMPLE_MD,
        strategy="markdown_header",
        chunk_sizes=[25, 45],
        overlap_ratios=[0.0, 0.15],
        max_redundancy=0.35,
    )
    assert out["evaluated"] == 4
    assert out["best"]["chunk_size"] in (25, 45)
    assert len(out["top_candidates"]) == 4


def test_inspect_boundaries_and_audit() -> None:
    b = mod.inspect_boundaries(SAMPLE_MD, strategy="fixed_token", chunk_size=20, overlap=4, limit=3)
    assert len(b["transitions"]) <= 3
    assert sum(b["boundary_type_counts"].values()) == b["chunk_count"] - 1

    audit = mod.audit_chunk_set(
        ["tiny", "duplicate chunk text with enough tokens here", "duplicate chunk text with enough tokens here", ""],
        min_size=5,
        max_size=20,
    )
    assert audit["empty_indices"] == [3]
    assert audit["tiny_indices"] == [0]
    assert len(audit["duplicates"]) == 1
    assert audit["health"] == "poor"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("chunk_document", {"text": "abc", "strategy": "invalid"})["ok"] is False
    assert mod.handle_tool("chunk_document", {"text": "abc", "chunk_size": 10, "overlap": 10})["ok"] is False
    assert mod.handle_tool("audit_chunk_set", {"chunks": [123]})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "chunk_document", "--args", json.dumps({"text": SAMPLE_MD, "strategy": "sentence", "chunk_size": 30, "overlap": 4})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["metrics"]["chunk_count"] >= 2
