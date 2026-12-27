"""Tests for dag-parallel-pack plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dag_parallel_pack as mod


def _sample_tasks() -> list[dict]:
    return [
        {"id": "a", "duration": 6},
        {"id": "b", "duration": 4},
        {"id": "c", "duration": 3},
        {"id": "d", "duration": 5, "depends_on": ["a"]},
        {"id": "e", "duration": 2, "depends_on": ["b", "c"]},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert manifest["id"] == mod.PLUGIN_ID == "superai-dag-parallel-pack"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_schedule_bounded_dag() -> None:
    res = mod.schedule_bounded_dag(_sample_tasks(), worker_count=2, priority="critical_ratio")
    assert res["task_count"] == 5
    assert res["makespan"] >= res["critical_path_bound"]
    assert 0.5 <= res["utilization"] <= 1.0


def test_detect_bottleneck_widths() -> None:
    bn = mod.detect_bottleneck_widths(_sample_tasks())
    assert bn["level_count"] == 2
    assert bn["max_width"] == 3
    assert bn["bottleneck_levels"] == [0]


def test_sweep_worker_counts() -> None:
    sw = mod.sweep_worker_counts(_sample_tasks(), max_workers=4)
    assert len(sw["points"]) == 4
    assert sw["points"][0]["speedup"] == 1.0
    assert sw["points"][1]["speedup"] > 1.0


def test_compare_priorities() -> None:
    cmp_res = mod.compare_priorities(_sample_tasks(), worker_count=2)
    assert len(cmp_res["results"]) == 3
    assert cmp_res["best_priority"] in ("critical_ratio", "shortest_first", "fifo")


def test_render_gantt_text() -> None:
    g = mod.render_gantt_text(_sample_tasks(), worker_count=2, width=30)
    assert "W0:" in g["chart"]
    assert "W1:" in g["chart"]


def test_cycle_rejected() -> None:
    cyc = [{"id": "x", "depends_on": ["y"]}, {"id": "y", "depends_on": ["x"]}]
    assert mod.handle_tool("schedule_bounded_dag", {"tasks": cyc, "worker_count": 2})["ok"] is False


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"tasks": _sample_tasks(), "worker_count": 2})
    assert mod.main(["--tool", "schedule_bounded_dag", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "schedule_bounded_dag", "--args", "{bad"]) == 2
