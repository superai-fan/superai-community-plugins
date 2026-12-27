"""Tests for binpack-load-plan plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import binpack_load_plan as mod


def _jobs_2d() -> list[dict]:
    return [
        {"id": "j1", "cpu": 2, "ram_gb": 4},
        {"id": "j2", "cpu": 2, "ram_gb": 8},
        {"id": "j3", "cpu": 1, "ram_gb": 4},
        {"id": "j4", "cpu": 3, "ram_gb": 4},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-binpack-load-plan"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_pack_1d_bins_heuristics() -> None:
    items = [{"id": "a", "size": 6}, {"id": "b", "size": 5}, {"id": "c", "size": 4}, {"id": "d", "size": 5}]
    res = mod.pack_1d_bins(items, capacity=10, heuristic="bfd")
    assert res["bin_count"] == 2
    assert res["avg_utilization"] == 1.0


def test_pack_2d_nodes_and_unplaceable() -> None:
    jobs = _jobs_2d() + [{"id": "huge", "cpu": 16, "ram_gb": 64}]
    res = mod.pack_2d_nodes(jobs, node_cpu=4, node_ram_gb=16, heuristic="ffd")
    assert res["node_count"] == 2
    assert res["unplaceable_jobs"] == ["huge"]


def test_compare_heuristics() -> None:
    cmp_res = mod.compare_heuristics(_jobs_2d(), node_cpu=4, node_ram_gb=16)
    assert len(cmp_res["results"]) == 3
    assert cmp_res["recommended_heuristic"] in ("ffd", "bfd", "wfd")


def test_compute_lower_bound() -> None:
    lb = mod.compute_lower_bound(_jobs_2d(), node_cpu=4, node_ram_gb=16)
    assert lb["total_cpu"] == 8.0
    assert lb["total_ram_gb"] == 20.0
    assert lb["min_nodes_lower_bound"] == 2


def test_recommend_node_size() -> None:
    shapes = [
        {"name": "small", "cpu": 2, "ram_gb": 4, "hourly_cost": 0.1},
        {"name": "med", "cpu": 4, "ram_gb": 16, "hourly_cost": 0.25},
        {"name": "large", "cpu": 8, "ram_gb": 32, "hourly_cost": 0.8},
    ]
    rec = mod.recommend_node_size(_jobs_2d(), shapes)
    assert rec["recommended_shape"] == "med"


def test_invalid_capacity_rejected() -> None:
    assert mod.handle_tool("pack_1d_bins", {"items": [{"size": 1}], "capacity": 0})["ok"] is False


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"jobs": _jobs_2d(), "node_cpu": 4, "node_ram_gb": 16})
    assert mod.main(["--tool", "pack_2d_nodes", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "pack_2d_nodes", "--args", "{bad"]) == 2
