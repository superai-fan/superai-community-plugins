"""Tests for superai-dag-heft-sched."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dag_heft_sched as mod  # noqa: E402


def _tasks() -> list[dict]:
    return [
        {"id": "prep", "costs": {"cpu": 4, "gpu": 6}},
        {"id": "train", "costs": {"cpu": 24, "gpu": 5}, "deps": [{"id": "prep", "comm": 2}]},
        {"id": "idx", "costs": {"cpu": 6, "gpu": 12}, "deps": [{"id": "prep", "comm": 1}]},
        {"id": "merge", "costs": {"cpu": 3, "gpu": 5}, "deps": [{"id": "train", "comm": 1}, {"id": "idx", "comm": 1}]},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == "superai-dag-heft-sched"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_upward_ranks() -> None:
    res = mod.handle_tool("compute_upward_ranks", {"workers": ["cpu", "gpu"], "tasks": _tasks()})
    assert res["ok"] is True
    assert res["result"]["priority_order"][0] == "prep"
    assert res["result"]["priority_order"][-1] == "merge"


def test_schedule_heft_assigns_gpu_to_train() -> None:
    res = mod.handle_tool("schedule_heft", {"workers": ["cpu", "gpu"], "tasks": _tasks()})
    assert res["ok"] is True
    by_id = {e["id"]: e for e in res["result"]["schedule"]}
    assert by_id["train"]["worker"] == "gpu"
    assert res["result"]["makespan"] < 25.0


def test_compare_heft_vs_rr() -> None:
    res = mod.handle_tool("compare_heft_vs_rr", {"workers": ["cpu", "gpu"], "tasks": _tasks()})
    assert res["ok"] is True
    assert res["result"]["heft_makespan"] <= res["result"]["round_robin_makespan"]


def test_analyze_worker_load() -> None:
    res = mod.handle_tool("analyze_worker_load", {"workers": ["cpu", "gpu"], "tasks": _tasks()})
    assert res["ok"] is True
    assert set(res["result"]["workers"].keys()) == {"cpu", "gpu"}


def test_audit_heft_plan() -> None:
    res = mod.handle_tool("audit_heft_plan", {"workers": ["cpu", "gpu"], "tasks": _tasks()})
    assert res["ok"] is True
    assert res["result"]["grade"] in {"pass", "warn", "fail"}


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("schedule_heft", {"workers": [], "tasks": _tasks()})["ok"] is False
    cyclic = [{"id": "a", "costs": {"cpu": 2}, "deps": ["b"]}, {"id": "b", "costs": {"cpu": 2}, "deps": ["a"]}]
    assert mod.handle_tool("schedule_heft", {"workers": ["cpu"], "tasks": cyclic})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-dag-heft-sched"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"workers": ["cpu", "gpu"], "tasks": _tasks()})
    assert mod.main(["--tool", "schedule_heft", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "schedule_heft", "--args", "{bad"]) == 2
