"""Unit tests for memory-decay-sim plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    consolidate_memories,
    handle_tool_call,
    prune_to_budget,
    retrieve_memories,
    simulate_decay,
)
from src.memory_decay_sim import main


def _sample_memories() -> list[dict]:
    return [
        {"id": "m1", "text": "User prefers concise bilingual status reports", "tags": ["preference", "style"], "category": "prefs", "age_days": 1, "stability_days": 10, "importance": 0.9},
        {"id": "m2", "text": "Project release checklist requires regression gate pass", "tags": ["release", "qa"], "category": "workflow", "age_days": 3, "stability_days": 7, "importance": 0.8},
        {"id": "m3", "text": "User prefers concise reports with bullet points", "tags": ["preference", "format"], "category": "prefs", "age_days": 2, "stability_days": 6, "importance": 0.75},
        {"id": "m4", "text": "Old trivia about weather forecast last month", "tags": ["trivia"], "category": "notes", "age_days": 40, "stability_days": 3, "importance": 0.2},
        {"id": "m5", "text": "用户偏好简洁双语周报摘要", "tags": ["preference", "中文"], "category": "prefs", "age_days": 2, "stability_days": 8, "importance": 0.85},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-memory-decay-sim"
    assert {t["name"] for t in TOOL_SPEC} == {
        "simulate_decay",
        "retrieve_memories",
        "consolidate_memories",
        "prune_to_budget",
    }


def test_simulate_decay_exponential_and_power_law():
    mems = _sample_memories()
    exp_res = simulate_decay(mems, horizon_days=5, curve="exponential")
    pow_res = simulate_decay(mems, horizon_days=5, curve="power_law")
    assert exp_res["memory_count"] == 5
    old_exp = next(m for m in exp_res["memories"] if m["id"] == "m4")
    old_pow = next(m for m in pow_res["memories"] if m["id"] == "m4")
    assert old_exp["band"] == "forgotten"
    assert old_pow["retention"] > old_exp["retention"]
    assert "m4" in exp_res["due_for_review"]


def test_simulate_decay_sm2_review_updates():
    mems = [{"id": "r1", "text": "Key architecture rule", "age_days": 6, "stability_days": 6, "importance": 0.8, "sm2": {"repetitions": 1, "interval_days": 1, "easiness_factor": 2.5}}]
    res_good = simulate_decay(mems, reviews=[{"id": "r1", "quality": 5}])
    item_good = res_good["memories"][0]
    assert item_good["sm2"]["repetitions"] == 2
    assert item_good["sm2"]["interval_days"] == 6.0
    assert item_good["age_days"] == 0.0
    assert item_good["retention"] == 1.0

    res_lapse = simulate_decay(mems, reviews=[{"id": "r1", "quality": 1}])
    item_lapse = res_lapse["memories"][0]
    assert item_lapse["sm2"]["repetitions"] == 0
    assert item_lapse["sm2"]["interval_days"] == 1.0
    assert item_lapse["stability_days"] < 6.0


def test_retrieve_memories_hybrid_english_and_cjk():
    mems = _sample_memories()
    res_en = retrieve_memories("concise status reports", mems, top_k=3)
    assert res_en["hits"][0]["id"] == "m1"
    assert set(res_en["hits"][0]["breakdown"].keys()) == {"bm25", "tfidf", "retention", "importance", "recency"}

    res_zh = retrieve_memories("简洁双语周报", mems, top_k=2)
    assert res_zh["hits"][0]["id"] == "m5"


def test_consolidate_memories_clusters_related_episodes():
    mems = _sample_memories()
    res = consolidate_memories(mems, similarity_threshold=0.25, min_cluster_size=2)
    assert res["cluster_count"] == 1
    sem = res["semantic_created"][0]
    assert sem["memory_type"] == "semantic"
    assert set(sem["source_episode_ids"]) == {"m1", "m3"}
    assert "m1" in res["archived_episode_ids"]
    assert "m4" in res["retained_episode_ids"]


def test_consolidate_ignores_existing_semantic_memories():
    mems = [{"id": "s1", "memory_type": "semantic", "text": "Already consolidated rule"}]
    res = consolidate_memories(mems)
    assert res["semantic_created"] == []
    assert res["archived_episode_ids"] == []


def test_prune_to_budget_respects_pinned_and_quotas():
    mems = [
        {"id": "p1", "text": "Pinned invariant rule", "tokens": 10, "category": "policy", "pinned": True, "age_days": 50, "importance": 0.2},
        {"id": "c1", "text": "Workflow step details", "tokens": 12, "category": "workflow", "age_days": 1, "importance": 0.9},
        {"id": "n1", "text": "Note alpha", "tokens": 10, "category": "notes", "age_days": 2, "importance": 0.7},
        {"id": "n2", "text": "Note beta huge verbose dump", "tokens": 40, "category": "notes", "age_days": 10, "importance": 0.5},
    ]
    res = prune_to_budget(mems, token_budget=25, strategy="value_per_token", min_per_category={"workflow": 1})
    kept_ids = {item["id"] for item in res["kept"]}
    assert "p1" in kept_ids
    assert "c1" in kept_ids
    assert "n2" not in kept_ids
    assert res["tokens_used"] <= 25


def test_prune_strategies_recency_and_retention():
    mems = [
        {"id": "fresh", "tokens": 10, "age_days": 0.5, "retention": 0.95, "importance": 0.5},
        {"id": "stale", "tokens": 10, "age_days": 30.0, "retention": 0.1, "importance": 0.5},
    ]
    res_rec = prune_to_budget(mems, token_budget=10, strategy="recency_first")
    assert res_rec["kept"][0]["id"] == "fresh"
    res_ret = prune_to_budget(mems, token_budget=10, strategy="highest_retention")
    assert res_ret["kept"][0]["id"] == "fresh"


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError, match="non-empty"):
        retrieve_memories("   ", _sample_memories())
    res = handle_tool_call("simulate_decay", {"memories": _sample_memories()})
    assert res["memory_count"] == 5


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"query": "release checklist", "memories": _sample_memories(), "top_k": 2})
    assert main(["--tool", "retrieve_memories", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["hits"][0]["id"] == "m2"
