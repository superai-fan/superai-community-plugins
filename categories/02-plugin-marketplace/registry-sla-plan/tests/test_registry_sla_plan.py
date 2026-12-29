"""Tests for registry-sla-plan."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_COMPS = [
    {"name": "cdn", "availability_pct": 99.99, "replicas": 1},
    {"name": "origin-api", "availability_pct": 99.5, "replicas": 2},
    {"name": "metadata-db", "availability_pct": 99.95, "replicas": 1},
]

SAMPLE_REGIONS = [
    {"name": "us-east", "capacity_rps": 600, "failover_rto_seconds": 30},
    {"name": "eu-west", "capacity_rps": 600, "failover_rto_seconds": 40},
    {"name": "ap-south", "capacity_rps": 500, "failover_rto_seconds": 45},
]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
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
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-registry-sla-plan"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_compute_composite_sla() -> None:
    res = handle_tool("compute_composite_sla", {"components": SAMPLE_COMPS, "target_sla_pct": 99.9})
    assert res["ok"] is True
    data = res["result"]
    assert data["meets_target"] is True
    assert data["downtime_minutes_per_month"] < 45.0


def test_plan_mirror_failover_safe_and_unsafe() -> None:
    safe = handle_tool("plan_mirror_failover", {"regions": SAMPLE_REGIONS, "peak_rps": 800, "max_utilization_pct": 80})
    assert safe["ok"] is True
    assert safe["result"]["all_single_failures_safe"] is True
    unsafe = handle_tool("plan_mirror_failover", {"regions": SAMPLE_REGIONS, "peak_rps": 1000, "max_utilization_pct": 80})
    assert unsafe["result"]["all_single_failures_safe"] is False


def test_optimize_cdn_ttl() -> None:
    res = handle_tool(
        "optimize_cdn_ttl",
        {"total_rps": 200, "ttl_candidates_seconds": [10, 60, 300, 1200], "max_origin_rps": 40, "max_stale_seconds": 600},
    )
    assert res["ok"] is True
    assert res["result"]["recommended"] is not None
    assert res["result"]["recommended"]["ttl_seconds"] <= 600


def test_size_incident_rotation() -> None:
    res = handle_tool("size_incident_rotation", {"weekly_pages": 45, "max_pages_per_shift": 8, "avg_mttr_minutes": 20})
    assert res["ok"] is True
    assert res["result"]["recommended_rotation_size"] == 6
    assert res["result"]["sustainable"] is True


def test_render_sla_plan_report() -> None:
    res = handle_tool(
        "render_sla_plan_report",
        {"components": SAMPLE_COMPS, "regions": SAMPLE_REGIONS, "peak_rps": 800, "title": "Wave 22 SLA"},
    )
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Wave 22 SLA" in md
    assert "us-east" in md


def test_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("compute_composite_sla", {"components": []})["ok"] is False
    assert handle_tool("plan_mirror_failover", {"regions": SAMPLE_REGIONS[:1], "peak_rps": 10})["ok"] is False
    assert handle_tool("optimize_cdn_ttl", {"total_rps": 10, "ttl_candidates_seconds": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "compute_composite_sla", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    assert main(["--tool", "compute_composite_sla", "--args", json.dumps({"components": SAMPLE_COMPS})]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
