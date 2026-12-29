"""Tests for search-rank-skill."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-search-rank-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: search-rank-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_ranking_funnel() -> None:
    good = handle_tool("audit_ranking_funnel", {
        "recall_at_k": 0.92,
        "precision_at_k": 0.45,
        "zero_result_rate_pct": 1.5,
        "stages": [{"name": "recall", "candidates": 1000}, {"name": "l1", "candidates": 100}, {"name": "l2", "candidates": 20}],
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_ranking_funnel", {
        "recall_at_k": 0.65,
        "precision_at_k": 0.15,
        "zero_result_rate_pct": 9.0,
        "stages": [{"name": "recall", "candidates": 100}, {"name": "l1", "candidates": 150}],
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_audit_query_and_coldstart() -> None:
    bad = handle_tool("audit_query_and_coldstart", {"rewrite_fallback_to_raw": False, "coldstart_default_prior": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"

    good = handle_tool("audit_query_and_coldstart", {
        "rewrite_fallback_to_raw": True,
        "protects_exact_ids": True,
        "synonym_review_owner": "search-relevance",
        "coldstart_default_prior": True,
        "exploration_budget_pct": 5.0,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"


def test_audit_latency_budget() -> None:
    good = handle_tool("audit_latency_budget", {
        "e2e_budget_ms": 200,
        "stages": [
            {"name": "parse", "p95_ms": 10, "has_timeout": True, "has_fallback": True},
            {"name": "recall", "p95_ms": 60, "has_timeout": True, "has_fallback": True},
            {"name": "rerank", "p95_ms": 50, "has_timeout": True, "has_fallback": True},
        ],
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"
    assert good["result"]["headroom_ms"] == 80.0

    bad = handle_tool("audit_latency_budget", {
        "e2e_budget_ms": 100,
        "stages": [{"name": "rerank", "p95_ms": 120, "has_timeout": False, "has_fallback": False}],
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_evaluate_interleaving_readiness() -> None:
    bad = handle_tool("evaluate_interleaving_readiness", {"method": "team_draft", "bot_filtering": False, "min_days": 3})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"

    good = handle_tool("evaluate_interleaving_readiness", {
        "method": "team_draft",
        "bot_filtering": True,
        "guardrail_metrics": ["p95_latency", "zero_result_rate"],
        "auto_rollback": True,
        "min_days": 14,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"


def test_render_search_rank_review() -> None:
    rep = handle_tool("render_search_rank_review", {
        "system_name": "catalog-search",
        "funnel": {"recall_at_k": 0.9, "precision_at_k": 0.4, "stages": [{"name": "r", "candidates": 500}]},
        "query_coldstart": {"rewrite_fallback_to_raw": True, "protects_exact_ids": True, "synonym_review_owner": "rel", "coldstart_default_prior": True, "exploration_budget_pct": 5},
        "latency": {"e2e_budget_ms": 200, "stages": [{"name": "r", "p95_ms": 50, "has_timeout": True, "has_fallback": True}]},
        "experiment": {"method": "probabilistic", "bot_filtering": True, "guardrail_metrics": ["lat", "zrr"], "auto_rollback": True, "min_days": 14},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_ranking_funnel", {"recall_at_k": 1.5, "stages": []})["ok"] is False
    assert handle_tool("evaluate_interleaving_readiness", {"method": "random"})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"e2e_budget_ms": 150, "stages": [{"name": "s", "p95_ms": 40, "has_timeout": True, "has_fallback": True}]})
    assert main(["--tool", "audit_latency_budget", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "READY"
    assert main(["--tool", "audit_latency_budget", "--args", "{bad"]) == 2
