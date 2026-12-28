"""Tests for win-proc-gpu-board."""

from __future__ import annotations

import json
from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

import win_proc_gpu_board as board  # noqa: E402

SAMPLE_SNAPSHOT = {
    "processes": [
        {"pid": 101, "name": "python3", "env": "wsl", "status": "running", "ram_mb": 3072, "vram_mb": 6144, "cpu_pct": 92.0, "gpu_pct": 88.0, "idle_seconds": 0},
        {"pid": 202, "name": "worker", "env": "wsl", "status": "zombie", "ram_mb": 64, "vram_mb": 0, "cpu_pct": 0.0, "gpu_pct": 0.0, "idle_seconds": 900},
        {"pid": 303, "name": "node", "env": "windows", "status": "running", "ram_mb": 512, "vram_mb": 0, "cpu_pct": 0.1, "gpu_pct": 0.0, "idle_seconds": 1200},
    ],
    "gpus": [
        {"index": 0, "name": "RTX-Demo", "vram_used_mb": 11264, "vram_total_mb": 12288, "util_pct": 91.0, "temp_c": 84.0},
    ],
}


def test_manifest_valid() -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert data["id"] == board.PLUGIN_ID
    assert data["slug"] == "win-proc-gpu-board"
    assert data["category"] == "WSL 与 Windows 互操作"
    assert data["execution_mode"] == "local_bridge"
    assert data["zero_trust_verified"] is True
    assert len(data) == 14


def test_analyze_json_snapshot_alerts_and_candidates() -> None:
    res = board.handle_tool("analyze_snapshot", {"snapshot": json.dumps(SAMPLE_SNAPSHOT)})
    assert res["ok"] is True
    data = res["result"]
    assert data["process_count"] == 3
    assert data["gpu_count"] == 1
    assert data["top_ram"][0]["name"] == "python3"
    assert len(data["zombie_candidates"]) == 1
    assert len(data["idle_candidates"]) == 1
    metrics = {a["metric"] for a in data["alerts"]}
    assert {"ram_mb", "cpu_pct", "status", "vram_pct", "temp_c"}.issubset(metrics)


def test_analyze_csv_snapshot() -> None:
    csv_text = "pid,name,env,ram_mb,cpu_pct,status\n10,editor,windows,800,15.5,running\n11,sync,wsl,120,2.0,running\n"
    res = board.handle_tool("analyze_snapshot", {"snapshot": csv_text, "format": "csv"})
    assert res["ok"] is True
    assert res["result"]["total_ram_mb"] == 920.0
    assert res["result"]["top_ram"][0]["pid"] == 10


def test_render_markdown_and_svg_board() -> None:
    res = board.handle_tool(
        "render_utilization_board",
        {"snapshot": SAMPLE_SNAPSHOT, "output": "both", "title": "Lab Board <v1>"},
    )
    assert res["ok"] is True
    assert "### Lab Board <v1>" in res["result"]["markdown"]
    assert "RTX-Demo" in res["result"]["markdown"]
    svg = res["result"]["svg"]
    assert svg.startswith("<svg ")
    assert "Lab Board &lt;v1&gt;" in svg
    assert "<script" not in svg.lower()


def test_diff_snapshots() -> None:
    curr = {
        "processes": [
            {"pid": 101, "name": "python3", "ram_mb": 4096, "vram_mb": 7168},
            {"pid": 404, "name": "build", "ram_mb": 256, "vram_mb": 0},
        ],
        "gpus": [],
    }
    res = board.handle_tool("diff_snapshots", {"baseline": SAMPLE_SNAPSHOT, "current": curr})
    assert res["ok"] is True
    assert res["result"]["process_deltas"][0]["ram_delta_mb"] == 1024.0
    assert [p["pid"] for p in res["result"]["new_processes"]] == [404]
    assert {p["pid"] for p in res["result"]["exited_processes"]} == {202, 303}


def test_invalid_inputs_and_unknown_tool() -> None:
    assert board.handle_tool("unknown_tool", {})["ok"] is False
    assert board.handle_tool("analyze_snapshot", {"snapshot": ""})["ok"] is False
    assert board.handle_tool("analyze_snapshot", {"snapshot": "{bad", "format": "json"})["ok"] is False
    assert board.handle_tool("render_utilization_board", {"snapshot": SAMPLE_SNAPSHOT, "output": "pdf"})["ok"] is False


def test_main_cli(capsys) -> None:
    assert board.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == board.PLUGIN_ID
    assert len(listed["tools"]) == 3

    rc = board.main([
        "--tool",
        "analyze_snapshot",
        "--args",
        json.dumps({"snapshot": [{"pid": 1, "name": "demo", "ram_mb": 100}]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["total_ram_mb"] == 100.0
