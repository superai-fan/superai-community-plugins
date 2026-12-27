"""Tests for data-lake-skill."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-data-lake-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: data-lake-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_medallion_zones() -> None:
    good = handle_tool("audit_medallion_zones", {
        "zones": {
            "bronze": {"immutable_raw": True},
            "silver": {"schema_enforced": True, "deduplicated": True},
            "gold": {"owner": "analytics", "documented_metrics": True},
        }
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_medallion_zones", {
        "zones": {
            "bronze": {"immutable_raw": False},
            "silver": {"schema_enforced": False},
        }
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 2


def test_audit_file_sizing_compaction() -> None:
    good = handle_tool("audit_file_sizing_compaction", {
        "tables": [{"name": "silver.orders", "avg_file_mb": 256, "small_file_ratio_pct": 3.0, "compaction_scheduled": True, "clustering_keys": ["order_date"]}]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_file_sizing_compaction", {
        "tables": [{"name": "silver.logs", "avg_file_mb": 12, "small_file_ratio_pct": 60.0, "compaction_scheduled": False}]
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_retention_and_pii() -> None:
    good = handle_tool("audit_retention_and_pii", {
        "time_travel_days": 14,
        "orphan_vacuum_scheduled": True,
        "contains_pii": True,
        "pii_columns_tagged": True,
        "gold_pii_masked": True,
        "deletion_supported": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_retention_and_pii", {
        "contains_pii": True,
        "pii_columns_tagged": False,
        "gold_pii_masked": False,
        "deletion_supported": False,
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_estimate_storage_cost() -> None:
    res = handle_tool("estimate_storage_cost", {
        "active_tb": 10,
        "snapshot_overhead_pct": 20,
        "archive_tb": 25,
        "hot_rate_per_tb": 20,
        "archive_rate_per_tb": 4,
    })
    assert res["ok"] is True
    assert res["result"]["snapshot_tb"] == 2.0
    assert res["result"]["monthly_hot_cost"] == 240.0
    assert res["result"]["monthly_archive_cost"] == 100.0
    assert res["result"]["monthly_total_cost"] == 340.0


def test_render_lakehouse_review() -> None:
    rep = handle_tool("render_lakehouse_review", {
        "lake_name": "core-lake",
        "zones": {"bronze": {"immutable_raw": True}, "silver": {"schema_enforced": True, "deduplicated": True}, "gold": {"owner": "bi", "documented_metrics": True}},
        "tables": [{"name": "gold.rev", "avg_file_mb": 200, "small_file_ratio_pct": 2, "compaction_scheduled": True, "clustering_keys": ["dt"]}],
        "retention_pii": {"time_travel_days": 7, "orphan_vacuum_scheduled": True, "contains_pii": False},
        "cost": {"active_tb": 5},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_file_sizing_compaction", {"tables": []})["ok"] is False
    assert handle_tool("estimate_storage_cost", {"active_tb": -1})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "estimate_storage_cost", "--args", json.dumps({"active_tb": 10})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["monthly_total_cost"] > 0
    assert main(["--tool", "estimate_storage_cost", "--args", "{bad"]) == 2
