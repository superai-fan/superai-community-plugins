"""Tests for perf-triage-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import perf_triage_skill as mod

EXPECTED_MANIFEST_KEYS = {
    "id",
    "slug",
    "name_en",
    "name_zh",
    "version",
    "category",
    "execution_mode",
    "compat",
    "license",
    "intent_tags",
    "summary_en",
    "summary_zh",
    "homepage",
    "zero_trust_verified",
}


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-perf-triage-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: perf-triage-skill" in skill
    assert "RED" in skill and "USE" in skill


def test_build_use_red_checklist() -> None:
    res = mod.build_use_red_checklist("tail_spikes")
    assert len(res["red_checks"]) == 3
    assert len(res["use_checks"]) == 3
    assert len(res["targeted_checks"]) >= 2


def test_rank_hypotheses_orders_by_score() -> None:
    res = mod.rank_hypotheses([
        {"title": "Rewrite parser in Rust", "confidence": "low", "impact": "high", "ease": "low"},
        {"title": "Missing DB index on orders.user_id", "confidence": "high", "impact": "high", "ease": "high"},
    ])
    assert res["ranked"][0]["title"] == "Missing DB index on orders.user_id"


def test_evaluate_benchmark_delta_verdicts() -> None:
    imp = mod.evaluate_benchmark_delta(
        {"p95_ms": 220, "rps": 1000},
        {"p95_ms": 140, "rps": 1400},
    )
    assert imp["verdict"] == "improved"

    reg = mod.evaluate_benchmark_delta(
        {"p99_ms": 300, "error_rate_pct": 0.1},
        {"p99_ms": 500, "error_rate_pct": 0.4},
    )
    assert reg["verdict"] == "regressed"

    mixed = mod.evaluate_benchmark_delta(
        {"p95_ms": 200, "rps": 1000},
        {"p95_ms": 140, "rps": 800},
    )
    assert mixed["verdict"] == "mixed"


def test_score_triage_completeness() -> None:
    full = mod.score_triage_completeness({
        "service": "search-api",
        "symptom": "latency",
        "baseline": {"p95_ms": 310},
        "hypotheses": [{"title": "slow join"}],
        "profiling_plan": "Run CPU flamegraph + EXPLAIN",
        "target_metric": "p95_ms <= 150",
    })
    assert full["score"] == 100
    assert full["grade"] == "A"

    empty = mod.score_triage_completeness({})
    assert empty["score"] == 0
    assert len(empty["missing"]) == 5


def test_render_triage_memo_envelope() -> None:
    out = mod.handle_tool(
        "render_triage_memo",
        {
            "triage": {
                "service": "search-api",
                "symptom": "tail_spikes",
                "baseline": {"p99_ms": 600, "rps": 500},
                "candidate": {"p99_ms": 320, "rps": 650},
                "hypotheses": [{"title": "GC pauses", "confidence": "high", "impact": "high", "ease": "medium"}],
                "profiling_plan": "Enable GC log timings",
                "target_metric": "p99_ms <= 350",
            }
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_triage_memo"
    assert "# Performance Triage Memo: search-api" in out["result"]["markdown"]
    assert "## Benchmark Delta (`improved`)" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_use_red_checklist", {"symptom": "vibes"})["ok"] is False
    assert mod.handle_tool("rank_hypotheses", {"hypotheses": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "build_use_red_checklist", "--args", json.dumps({"symptom": "memory"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["symptom"] == "memory"
