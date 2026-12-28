"""Tests for memory-decay-prune plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import memory_decay_prune as mod

SAMPLE_MEMORIES = [
    {
        "id": "m1",
        "text": "Core system architecture decision record for memory pipeline",
        "source": "adr",
        "tags": ["arch", "memory"],
        "importance": 0.9,
        "access_count": 12,
        "pinned": True,
        "timestamp": "2026-08-01T00:00:00Z",
        "tokens": 60,
    },
    {
        "id": "m2",
        "text": "Recent release checklist verification steps for deploy gate",
        "source": "ops",
        "tags": ["release", "ops"],
        "importance": 0.8,
        "access_count": 6,
        "timestamp": "2026-12-20T00:00:00Z",
        "tokens": 50,
    },
    {
        "id": "m3",
        "text": "Release checklist verification steps for staging deploy gate",
        "source": "ops",
        "tags": ["release", "ops"],
        "importance": 0.65,
        "access_count": 2,
        "timestamp": "2026-12-01T00:00:00Z",
        "tokens": 45,
    },
    {
        "id": "m4",
        "text": "Old scratch calculation from summer meeting notes",
        "source": "notes",
        "tags": ["temp"],
        "importance": 0.15,
        "access_count": 0,
        "timestamp": "2026-04-01T00:00:00Z",
        "tokens": 40,
    },
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-memory-decay-prune"
    assert manifest["slug"] == "memory-decay-prune"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_score_memories_pin_and_order() -> None:
    out = mod.score_memories(SAMPLE_MEMORIES, reference_time="2026-12-26T00:00:00Z", curve="ebbinghaus")
    assert out["total_memories"] == 4
    by_id = {x["id"]: x for x in out["scored"]}
    assert by_id["m1"]["retention_score"] == 1.0
    assert by_id["m1"]["action"] == "keep"
    assert by_id["m2"]["retention_score"] > by_id["m4"]["retention_score"]
    assert by_id["m4"]["action"] == "prune"


def test_score_memories_curves_differ() -> None:
    exp_out = mod.score_memories(SAMPLE_MEMORIES, reference_time="2026-12-26T00:00:00Z", curve="exponential")
    pow_out = mod.score_memories(SAMPLE_MEMORIES, reference_time="2026-12-26T00:00:00Z", curve="power_law")
    exp_m4 = next(x for x in exp_out["scored"] if x["id"] == "m4")
    pow_m4 = next(x for x in pow_out["scored"] if x["id"] == "m4")
    assert pow_m4["decay_factor"] != exp_m4["decay_factor"]


def test_plan_prune_respects_pin_and_budgets() -> None:
    plan = mod.plan_prune(
        SAMPLE_MEMORIES,
        max_items=2,
        reference_time="2026-12-26T00:00:00Z",
        merge_similarity=0.5,
    )
    assert plan["summary"]["keep_count"] == 2
    assert any(x["id"] == "m1" for x in plan["keep"])
    assert plan["summary"]["prune_count"] == 1
    assert plan["summary"]["merge_candidate_pairs"] >= 1


def test_plan_prune_token_budget() -> None:
    plan = mod.plan_prune(SAMPLE_MEMORIES, max_tokens=70, reference_time="2026-12-26T00:00:00Z")
    assert plan["summary"]["kept_tokens"] <= 70
    assert any(x["id"] == "m1" for x in plan["keep"])


def test_simulate_retention_checkpoints() -> None:
    sim = mod.simulate_retention(
        SAMPLE_MEMORIES,
        days=90,
        step_days=30,
        daily_new_items=1,
        max_items=10,
        reference_time="2026-12-26T00:00:00Z",
    )
    days = [p["day"] for p in sim["timeline"]]
    assert days == [0, 30, 60, 90]
    assert all(p["active_count"] <= 10 for p in sim["timeline"])
    assert sim["timeline"][-1]["pool_before_prune"] > sim["timeline"][0]["pool_before_prune"]


def test_find_merge_candidates_overlap() -> None:
    res = mod.find_merge_candidates(SAMPLE_MEMORIES, min_similarity=0.5, same_source_only=True)
    assert res["candidate_count"] == 1
    assert res["candidates"][0]["pair"] == ["m2", "m3"]
    assert res["potential_saved_tokens"] == 45


def test_explain_score_breakdown() -> None:
    exp = mod.explain_score(SAMPLE_MEMORIES, "m2", reference_time="2026-12-26T00:00:00Z")
    assert exp["memory_id"] == "m2"
    assert exp["explanation"]["decay_factor"] > 0
    assert "gap_to_archive" in exp["thresholds"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("score_memories", {"memories": [], "curve": "linear"})["ok"] is False
    assert mod.handle_tool("score_memories", {"memories": [], "archive_threshold": 0.2, "prune_threshold": 0.5})["ok"] is False
    assert mod.handle_tool("explain_score", {"memories": SAMPLE_MEMORIES, "memory_id": "missing"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"memories": SAMPLE_MEMORIES, "reference_time": "2026-12-26T00:00:00Z"}
    assert mod.main(["--tool", "score_memories", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["total_memories"] == 4
