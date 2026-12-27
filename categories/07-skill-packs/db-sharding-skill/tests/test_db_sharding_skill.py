"""Tests for db-sharding-skill."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-db-sharding-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: db-sharding-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_evaluate_shard_key_good_and_bad() -> None:
    good = handle_tool("evaluate_shard_key", {
        "key_name": "tenant_id",
        "cardinality": 50000,
        "shard_count": 32,
        "strategy": "hash",
        "query_coverage_pct": 95.0,
    })
    assert good["ok"] is True
    assert good["result"]["status"] == "READY"
    assert good["result"]["score"] == 100

    bad = handle_tool("evaluate_shard_key", {
        "key_name": "created_at",
        "cardinality": 1000,
        "shard_count": 16,
        "strategy": "range",
        "is_monotonic": True,
        "is_mutable": True,
        "nullable": True,
        "query_coverage_pct": 40.0,
        "tenant_max_share_pct": 35.0,
    })
    assert bad["ok"] is True
    assert bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 5


def test_detect_hot_shard_risk_balanced_vs_skewed() -> None:
    balanced = handle_tool("detect_hot_shard_risk", {
        "shards": [{"id": "s0", "load": 100}, {"id": "s1", "load": 105}, {"id": "s2", "load": 98}, {"id": "s3", "load": 102}]
    })
    assert balanced["ok"] is True and balanced["result"]["status"] == "READY"

    skewed = handle_tool("detect_hot_shard_risk", {
        "shards": [{"id": "s0", "load": 50}, {"id": "s1", "load": 50}, {"id": "s2", "load": 50}, {"id": "s3", "load": 450}]
    })
    assert skewed["ok"] is True
    assert skewed["result"]["status"] == "BLOCKED"
    assert skewed["result"]["hottest_shard"] == "s3"
    assert skewed["result"]["max_to_avg_ratio"] == 3.0


def test_audit_cross_shard_queries() -> None:
    res = handle_tool("audit_cross_shard_queries", {
        "queries": [
            {"name": "get_order", "qps": 900, "includes_shard_key": True},
            {"name": "admin_report", "qps": 100, "includes_shard_key": False, "cross_shard_join": True},
            {"name": "transfer", "qps": 20, "includes_shard_key": True, "distributed_txn": True},
        ],
        "max_scatter_qps_pct": 8.0,
    })
    assert res["ok"] is True
    assert res["result"]["status"] == "BLOCKED"
    assert len(res["result"]["blockers"]) == 2


def test_plan_resharding_readiness() -> None:
    ready = handle_tool("plan_resharding_readiness", {
        "current_shards": 8,
        "target_shards": 16,
        "controls": {
            "virtual_shards": True,
            "dual_write_supported": True,
            "online_backfill": True,
            "reconciliation_check": True,
            "routing_map_versioned": True,
            "rollback_plan": True,
            "idempotent_writes": True,
        },
    })
    assert ready["ok"] is True and ready["result"]["status"] == "READY"
    assert ready["result"]["clean_multiple_resize"] is True

    blocked = handle_tool("plan_resharding_readiness", {
        "current_shards": 4,
        "target_shards": 6,
        "controls": {"virtual_shards": True},
    })
    assert blocked["ok"] is True and blocked["result"]["status"] == "BLOCKED"
    assert blocked["result"]["clean_multiple_resize"] is False


def test_render_sharding_review() -> None:
    rep = handle_tool("render_sharding_review", {
        "table_name": "events",
        "shard_key": {"key_name": "org_id", "cardinality": 10000, "shard_count": 16, "strategy": "hash"},
        "hot_shards": [{"id": "s0", "load": 100}, {"id": "s1", "load": 102}],
        "queries": [{"name": "list_events", "qps": 500, "includes_shard_key": True}],
        "resharding_controls": {
            "virtual_shards": True, "dual_write_supported": True, "online_backfill": True,
            "reconciliation_check": True, "routing_map_versioned": True, "rollback_plan": True,
            "idempotent_writes": True,
        },
    })
    assert rep["ok"] is True
    assert rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("detect_hot_shard_risk", {"shards": [{"id": "only1", "load": 10}]})["ok"] is False
    assert handle_tool("evaluate_shard_key", {"key_name": "k", "cardinality": 0, "shard_count": 4})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"shards": [{"id": "s0", "load": 50}, {"id": "s1", "load": 50}]})
    assert main(["--tool", "detect_hot_shard_risk", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "READY"
    assert main(["--tool", "detect_hot_shard_risk", "--args", "{bad"]) == 2
