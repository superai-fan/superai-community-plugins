"""Tests for db-perf-audit-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import db_perf_audit_skill as mod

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
    assert manifest["id"] == mod.PLUGIN_ID == "superai-db-perf-audit-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: db-perf-audit-skill" in skill
    assert "N+1" in skill and "OFFSET" in skill


def test_build_perf_checklist_by_engine() -> None:
    pg = mod.build_perf_checklist(engine="postgres", workload="oltp")
    sq = mod.build_perf_checklist(engine="sqlite", workload="oltp")
    assert pg["total_items"] > sq["total_items"]
    assert "vacuum_bloat" in pg["domain_counts"]
    assert "vacuum_bloat" not in sq["domain_counts"]


def test_audit_query_hygiene_clean_and_antipatterns() -> None:
    clean = mod.audit_query_hygiene(["SELECT id, total FROM orders WHERE user_id = 42 ORDER BY id DESC LIMIT 20;"])
    assert clean["hygiene_score"] == 100
    assert clean["findings"] == []

    dirty = mod.audit_query_hygiene([
        "SELECT * FROM users WHERE LOWER(email) = 'a@example.com' OFFSET 20000;",
        "SELECT id FROM orders WHERE name LIKE '%widget%' AND id NOT IN (SELECT id FROM blocked);",
    ])
    rules = {f["rule"] for f in dirty["findings"]}
    assert "select_star" in rules
    assert "func_wrapped_predicate" in rules
    assert "deep_offset" in rules
    assert "leading_wildcard_like" in rules
    assert "not_in_subquery" in rules
    assert dirty["hygiene_score"] < 50


def test_score_checklist_compliance() -> None:
    pg = mod.build_perf_checklist(engine="postgres", workload="oltp")
    all_pass = [{"id": item["id"], "status": "pass"} for item in pg["items"]]
    res = mod.score_checklist_compliance(all_pass, engine="postgres", workload="oltp")
    assert res["overall_score"] == 100
    assert res["grade"] == "A"
    assert res["gaps"] == []

    partial = mod.score_checklist_compliance([{"id": "IDX-01", "status": "pass"}], engine="sqlite", workload="oltp")
    assert partial["overall_score"] < 50
    assert len(partial["gaps"]) >= 1


def test_prioritize_bottlenecks_roi_buckets() -> None:
    res = mod.prioritize_bottlenecks([
        {"title": "Add index on orders.user_id", "impact": "high", "effort": "low", "latency_ms_saved": 180},
        {"title": "Shard event archive table", "impact": "critical", "effort": "high", "latency_ms_saved": 90},
        {"title": "Trim unused helper column", "impact": "low", "effort": "low", "latency_ms_saved": 5},
    ])
    assert res["buckets"]["quick_wins"] == ["Add index on orders.user_id"]
    assert res["buckets"]["major_projects"] == ["Shard event archive table"]
    assert res["ranked"][0]["title"] == "Add index on orders.user_id"


def test_render_action_plan_envelope() -> None:
    out = mod.handle_tool(
        "render_action_plan",
        {
            "service": "orders-db",
            "engine": "postgres",
            "queries": ["SELECT * FROM orders;"],
            "statuses": [{"id": "IDX-01", "status": "pass"}],
            "bottlenecks": [{"title": "Add composite index", "impact": "high", "effort": "low", "latency_ms_saved": 120}],
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_action_plan"
    assert "# DB Performance Action Plan: orders-db" in out["result"]["markdown"]
    assert "## Prioritized Optimization Plan" in out["result"]["markdown"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_perf_checklist", {"engine": "oracle"})["ok"] is False
    assert mod.handle_tool("audit_query_hygiene", {"queries": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "audit_query_hygiene", "--args", json.dumps({"queries": ["SELECT * FROM t LIMIT 5;"]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["findings"][0]["rule"] == "select_star"


def test_n_plus_one_hint_flagged() -> None:
    res = mod.audit_query_hygiene(["for user in users: SELECT id FROM orders WHERE user_id = 1 LIMIT 5"])
    assert any(f["rule"] == "n_plus_one_hint" for f in res["findings"])
