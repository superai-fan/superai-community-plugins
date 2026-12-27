"""Tests for config-rollout-dag plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import config_rollout_dag as mod


def _sample_rings() -> list[dict]:
    return [
        {"id": "canary", "region": "us-west", "traffic_pct": 5, "deploy_min": 5, "soak_min": 25},
        {"id": "ring1_a", "region": "us-east", "traffic_pct": 15, "deploy_min": 5, "soak_min": 35, "depends_on": ["canary"]},
        {"id": "ring1_b", "region": "eu-west", "traffic_pct": 15, "deploy_min": 5, "soak_min": 25, "depends_on": ["canary"]},
        {"id": "prod", "region": "global", "traffic_pct": 65, "deploy_min": 10, "soak_min": 50, "depends_on": ["ring1_a", "ring1_b"]},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-config-rollout-dag"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_rollout_dag_valid_and_cycle() -> None:
    ok = mod.validate_rollout_dag(_sample_rings())
    assert ok["valid"] is True
    assert ok["total_traffic_pct"] == 100.0

    cyc = mod.validate_rollout_dag([
        {"id": "a", "traffic_pct": 10, "depends_on": ["b"]},
        {"id": "b", "traffic_pct": 10, "depends_on": ["a"]},
    ])
    assert cyc["valid"] is False
    assert set(cyc["cycle_nodes"]) == {"a", "b"}


def test_build_rollout_timeline() -> None:
    tl = mod.build_rollout_timeline(_sample_rings())
    assert tl["wave_count"] == 3
    assert tl["total_duration_min"] == 130.0
    assert tl["waves"][1]["rings"] == ["ring1_a", "ring1_b"]


def test_check_blast_radius() -> None:
    ok = mod.check_blast_radius(_sample_rings(), max_first_wave_pct=10, max_wave_delta_pct=70)
    assert ok["safe"] is True

    bad = mod.check_blast_radius([{"id": "all", "traffic_pct": 90}], max_first_wave_pct=10, max_wave_delta_pct=50)
    assert bad["safe"] is False
    assert len(bad["violations"]) == 2


def test_evaluate_auto_halt_blocks_downstream() -> None:
    halt = mod.evaluate_auto_halt(_sample_rings(), "ring1_a", {"error_rate": 0.08, "p95_latency_ms": 200})
    assert halt["action"] == "halt_and_rollback"
    assert halt["blocked_downstream_rings"] == ["prod"]

    go = mod.evaluate_auto_halt(_sample_rings(), "canary", {"error_rate": 0.005, "p95_latency_ms": 120})
    assert go["action"] == "proceed"
    assert go["blocked_downstream_rings"] == []


def test_export_rollout_plan_markdown() -> None:
    plan = mod.export_rollout_plan(_sample_rings(), plan_name="q3-config")
    assert plan["blast_radius"]["safe"] is True
    assert "# Rollout Plan: q3-config" in plan["markdown"]


def test_invalid_ring_rejected() -> None:
    assert mod.handle_tool("build_rollout_timeline", {"rings": [{"id": "x", "traffic_pct": 0}]})["ok"] is False


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"rings": _sample_rings()})
    assert mod.main(["--tool", "build_rollout_timeline", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "build_rollout_timeline", "--args", "{bad"]) == 2
