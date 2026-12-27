"""Tests for data-quality-kit."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-data-quality-kit"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: data-quality-kit" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_dq_monitors() -> None:
    good = handle_tool("audit_dq_monitors", {
        "datasets": [{"name": "mart.rev", "tier": "tier0", "monitors": ["freshness", "volume", "distribution", "schema"]}]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"
    assert good["result"]["coverage_pct"] == 100.0

    bad = handle_tool("audit_dq_monitors", {
        "datasets": [{"name": "mart.rev", "tier": "tier0", "monitors": ["freshness"]}]
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert bad["result"]["coverage_pct"] == 25.0


def test_evaluate_dq_sla() -> None:
    good = handle_tool("evaluate_dq_sla", {
        "dataset": "dwh.orders",
        "freshness_lag_min": 20,
        "freshness_sla_min": 60,
        "completeness_pct": 99.9,
        "uniqueness_pct": 100.0,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("evaluate_dq_sla", {
        "dataset": "dwh.orders",
        "freshness_lag_min": 90,
        "freshness_sla_min": 60,
        "completeness_pct": 98.0,
        "uniqueness_pct": 99.0,
        "schema_breaks_30d": 2,
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 4


def test_audit_backfill_contract() -> None:
    bad = handle_tool("audit_backfill_contract", {
        "pipelines": [{"name": "etl_orders", "idempotent": False, "partition_scoped": False}]
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"

    good = handle_tool("audit_backfill_contract", {
        "pipelines": [{"name": "etl_orders", "idempotent": True, "partition_scoped": True, "supports_dry_run": True, "notifies_downstream": True, "rollback_tested": True}]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"


def test_audit_dq_ownership() -> None:
    bad = handle_tool("audit_dq_ownership", {
        "datasets": [{"name": "mart.users", "owner": "", "alert_channel": "", "runbook_url": "bad"}]
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 2

    good = handle_tool("audit_dq_ownership", {
        "datasets": [{"name": "mart.users", "owner": "data-eng", "alert_channel": "dq-alerts", "runbook_url": "https://example.com/rb/users", "dedup_minutes": 15}]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"


def test_render_dq_review() -> None:
    rep = handle_tool("render_dq_review", {
        "domain_name": "finance",
        "monitor_datasets": [{"name": "f.ledger", "tier": "tier0", "monitors": ["freshness", "volume", "distribution", "schema"]}],
        "sla": {"dataset": "f.ledger", "freshness_lag_min": 10, "freshness_sla_min": 60},
        "pipelines": [{"name": "p1", "idempotent": True, "partition_scoped": True, "supports_dry_run": True, "notifies_downstream": True, "rollback_tested": True}],
        "ownership_datasets": [{"name": "f.ledger", "owner": "fin-data", "alert_channel": "fin-alerts", "runbook_url": "https://example.com/rb/fin", "dedup_minutes": 15}],
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_dq_monitors", {"datasets": []})["ok"] is False
    assert handle_tool("evaluate_dq_sla", {"dataset": "x", "freshness_lag_min": -1, "freshness_sla_min": 10})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"dataset": "d1", "freshness_lag_min": 5, "freshness_sla_min": 30})
    assert main(["--tool", "evaluate_dq_sla", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "READY"
    assert main(["--tool", "evaluate_dq_sla", "--args", "{bad"]) == 2
