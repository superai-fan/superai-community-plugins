"""Tests for multi-region-kit."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-multi-region-kit"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: multi-region-kit" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_data_residency() -> None:
    res = handle_tool("audit_data_residency", {
        "datasets": [
            {"name": "eu_users", "primary_region": "eu-west-1", "replica_regions": ["eu-central-1"], "backup_regions": ["eu-north-1"], "allowed_regions": ["eu-west-1", "eu-central-1", "eu-north-1"]},
            {"name": "eu_billing", "primary_region": "eu-west-1", "replica_regions": ["us-east-1"], "allowed_regions": ["eu-west-1"], "regulated": True},
        ]
    })
    assert res["ok"] is True and res["result"]["status"] == "BLOCKED"
    assert res["result"]["compliant_datasets"] == 1


def test_evaluate_replication_quorum() -> None:
    bad = handle_tool("evaluate_replication_quorum", {
        "topology": "active_active",
        "region_count": 2,
        "has_witness_arbiter": False,
        "replication_lag_sec": 20,
        "rpo_target_sec": 10,
        "fencing_enabled": False,
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3

    good = handle_tool("evaluate_replication_quorum", {
        "topology": "active_active",
        "region_count": 2,
        "has_witness_arbiter": True,
        "replication_lag_sec": 2,
        "rpo_target_sec": 15,
        "fencing_enabled": True,
        "conflict_policy": "crdt",
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"
    assert good["result"]["odd_quorum"] is True


def test_audit_dns_failover() -> None:
    bad = handle_tool("audit_dns_failover", {"dns_ttl_sec": 600, "automated_failover": True, "multi_region_probes": False, "days_since_last_drill": 300})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    good = handle_tool("audit_dns_failover", {"dns_ttl_sec": 30, "health_check_interval_sec": 15, "automated_failover": True, "multi_region_probes": True, "days_since_last_drill": 45})
    assert good["ok"] is True and good["result"]["status"] == "READY"


def test_estimate_multiregion_cost() -> None:
    res = handle_tool("estimate_multiregion_cost", {
        "base_monthly_compute": 10000,
        "base_monthly_storage": 2000,
        "topology": "active_active",
        "region_count": 2,
        "replication_gb_per_month": 5000,
        "egress_cost_per_gb": 0.02,
    })
    assert res["ok"] is True
    data = res["result"]
    assert data["projected_monthly_compute"] == 20000.0
    assert data["projected_monthly_storage"] == 4000.0
    assert data["projected_monthly_egress"] == 100.0
    assert data["projected_monthly_total"] == 24100.0


def test_render_multiregion_review() -> None:
    rep = handle_tool("render_multiregion_review", {
        "system_name": "core-ledger",
        "datasets": [{"name": "ledger", "primary_region": "eu-1", "replica_regions": ["eu-2"], "allowed_regions": ["eu-1", "eu-2"]}],
        "replication": {"topology": "active_passive", "region_count": 2, "replication_lag_sec": 3, "rpo_target_sec": 30, "fencing_enabled": True},
        "dns": {"dns_ttl_sec": 60, "health_check_interval_sec": 20, "multi_region_probes": True, "days_since_last_drill": 60},
        "cost": {"base_monthly_compute": 5000, "base_monthly_storage": 1000, "topology": "active_passive", "region_count": 2},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("evaluate_replication_quorum", {"topology": "active_active", "region_count": 1})["ok"] is False
    assert handle_tool("audit_dns_failover", {"dns_ttl_sec": 0})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"dns_ttl_sec": 30, "health_check_interval_sec": 15, "days_since_last_drill": 20})
    assert main(["--tool", "audit_dns_failover", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "READY"
    assert main(["--tool", "audit_dns_failover", "--args", "{bad"]) == 2
