"""Tests for vector-db-skill."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-vector-db-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: vector-db-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_vector_index_params() -> None:
    good = handle_tool("audit_vector_index_params", {
        "index_type": "hnsw",
        "metric": "cosine",
        "dimensions": 768,
        "top_k": 20,
        "hnsw_m": 16,
        "ef_construction": 200,
        "ef_search": 64,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_vector_index_params", {
        "index_type": "hnsw",
        "metric": "manhattan",
        "dimensions": 768,
        "top_k": 50,
        "ef_search": 10,
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 2


def test_audit_hybrid_prefilter() -> None:
    good = handle_tool("audit_hybrid_prefilter", {
        "filter_mode": "pre_filter",
        "filter_fields_indexed": True,
        "tenant_filter_enforced": True,
        "hybrid_lexical_fusion": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_hybrid_prefilter", {
        "filter_mode": "post_filter",
        "high_selectivity_filters": True,
        "tenant_filter_enforced": False,
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_estimate_vector_memory() -> None:
    res = handle_tool("estimate_vector_memory", {"vector_count": 1_000_000, "dimensions": 768, "quantization": "int8", "hnsw_m": 16})
    assert res["ok"] is True
    assert res["result"]["savings_vs_fp32_pct"] > 60.0
    assert res["result"]["recommended_memory_gb"] > res["result"]["raw_memory_gb"]


def test_audit_reindex_sla() -> None:
    good = handle_tool("audit_reindex_sla", {
        "embedding_version_tagged": True,
        "shadow_index_build": True,
        "atomic_alias_swap": True,
        "recall_eval_before_swap": True,
        "estimated_reindex_hours": 4,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_reindex_sla", {"embedding_version_tagged": False, "shadow_index_build": False, "atomic_alias_swap": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_render_vector_db_review() -> None:
    rep = handle_tool("render_vector_db_review", {
        "collection_name": "docs-v3",
        "index_cfg": {"index_type": "hnsw", "metric": "cosine", "dimensions": 768, "top_k": 10, "hnsw_m": 16, "ef_construction": 200, "ef_search": 40},
        "prefilter_cfg": {"filter_mode": "pre_filter", "filter_fields_indexed": True, "tenant_filter_enforced": True, "hybrid_lexical_fusion": True},
        "memory_cfg": {"vector_count": 100000, "dimensions": 768, "quantization": "int8"},
        "reindex_cfg": {"embedding_version_tagged": True, "shadow_index_build": True, "atomic_alias_swap": True, "recall_eval_before_swap": True, "estimated_reindex_hours": 2},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_vector_index_params", {"index_type": "bad", "dimensions": 128})["ok"] is False
    assert handle_tool("estimate_vector_memory", {"vector_count": 0, "dimensions": 128})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"vector_count": 100000, "dimensions": 512, "quantization": "int8"})
    assert main(["--tool", "estimate_vector_memory", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["recommended_memory_gb"] > 0
    assert main(["--tool", "estimate_vector_memory", "--args", "{bad"]) == 2
