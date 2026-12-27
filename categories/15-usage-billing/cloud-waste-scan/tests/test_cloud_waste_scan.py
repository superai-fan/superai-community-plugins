"""Unit tests for cloud-waste-scan."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_cleanup_plan,
    handle_tool_call,
    scan_orphan_resources,
    score_hygiene_index,
    summarize_waste_by_category,
)
from src.cloud_waste_scan import main

SAMPLE_RESOURCES = [
    {"resource_id": "vol-1", "resource_type": "volume", "region": "us-east", "owner": "core", "attached": False, "age_days": 45, "size_gb": 500, "monthly_cost_usd": 50.0},
    {"resource_id": "vol-active", "resource_type": "volume", "region": "us-east", "owner": "core", "attached": True, "age_days": 120, "size_gb": 200, "monthly_cost_usd": 20.0},
    {"resource_id": "snap-old", "resource_type": "snapshot", "region": "eu-west", "owner": "untagged", "age_days": 180, "size_gb": 800, "monthly_cost_usd": 40.0, "source_deleted": True},
    {"resource_id": "ip-idle", "resource_type": "static_ip", "region": "us-east", "owner": "web", "attached": False, "age_days": 15, "monthly_cost_usd": 5.0},
    {"resource_id": "lb-zero", "resource_type": "load_balancer", "region": "us-east", "owner": "api", "age_days": 60, "requests_per_day": 0.0, "monthly_cost_usd": 30.0},
    {"resource_id": "vol-keep", "resource_type": "volume", "region": "us-east", "owner": "sec", "attached": False, "age_days": 200, "monthly_cost_usd": 15.0, "tags": {"do_not_delete": "true"}},
]


def test_scan_orphan_resources_respects_protected_tags() -> None:
    res = scan_orphan_resources(SAMPLE_RESOURCES)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["summary"]["scanned_count"] == 6
    assert res["summary"]["waste_count"] == 4
    assert res["summary"]["protected_count"] == 1
    assert res["summary"]["total_monthly_waste_usd"] == pytest.approx(125.0)
    assert res["waste_findings"][0]["resource_id"] == "vol-1"


def test_summarize_waste_by_category_region() -> None:
    by_type = summarize_waste_by_category(SAMPLE_RESOURCES, group_by="resource_type")
    assert by_type["group_count"] == 4
    assert by_type["groups"][0]["key"] == "volume"
    by_reg = summarize_waste_by_category(SAMPLE_RESOURCES, group_by="region")
    assert by_reg["group_count"] == 2
    assert by_reg["groups"][0]["key"] == "us-east"


def test_generate_cleanup_plan_waves() -> None:
    plan = generate_cleanup_plan(SAMPLE_RESOURCES)
    waves = plan["waves"]
    assert {r["resource_id"] for r in waves["wave_1_low_risk_cleanup"]} == {"vol-1", "snap-old", "ip-idle"}
    assert {r["resource_id"] for r in waves["wave_3_manual_owner_review"]} == {"lb-zero"}
    assert {r["resource_id"] for r in waves["protected_keep"]} == {"vol-keep"}


def test_score_hygiene_index_clean_vs_messy() -> None:
    clean = score_hygiene_index([SAMPLE_RESOURCES[1]])
    messy = score_hygiene_index(SAMPLE_RESOURCES)
    assert clean["hygiene_score"] == 100.0
    assert clean["grade"] == "A"
    assert messy["hygiene_score"] < clean["hygiene_score"]
    assert messy["aged_snapshot_count"] == 1


def test_long_stopped_vm_detection() -> None:
    res = scan_orphan_resources(
        [{"resource_id": "vm-1", "resource_type": "stopped_vm", "age_days": 45, "monthly_cost_usd": 25.0}],
        stopped_vm_days=30,
    )
    assert res["summary"]["waste_count"] == 1
    assert res["waste_findings"][0]["reason"] == "long_stopped_instance"


def test_all_active_yields_zero_waste() -> None:
    res = scan_orphan_resources([SAMPLE_RESOURCES[1]])
    assert res["summary"]["waste_count"] == 0
    assert res["summary"]["waste_share_pct"] == 0.0


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        scan_orphan_resources([])
    with pytest.raises(ValueError, match="Duplicate"):
        scan_orphan_resources([SAMPLE_RESOURCES[0], SAMPLE_RESOURCES[0]])
    with pytest.raises(ValueError, match="resource_type"):
        scan_orphan_resources([{"resource_id": "x", "resource_type": "bucket", "monthly_cost_usd": 10}])
    with pytest.raises(ValueError, match="group_by"):
        summarize_waste_by_category(SAMPLE_RESOURCES, group_by="invalid")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("score_hygiene_index", {"resources": SAMPLE_RESOURCES})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
