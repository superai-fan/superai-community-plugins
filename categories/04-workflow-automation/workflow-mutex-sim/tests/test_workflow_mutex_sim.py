"""Tests for superai-workflow-mutex-sim."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import workflow_mutex_sim as mod  # noqa: E402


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
    assert manifest["id"] == "superai-workflow-mutex-sim"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_simulate_semaphore_queue_and_timeout() -> None:
    reqs = [
        {"id": "a", "arrival": 0, "duration": 5},
        {"id": "b", "arrival": 0, "duration": 5},
        {"id": "c", "arrival": 1, "duration": 3},
    ]
    res = mod.handle_tool("simulate_semaphore", {"permits": 2, "requests": reqs, "max_wait_limit": 2.0})
    assert res["ok"] is True
    data = res["result"]
    assert data["completed_count"] == 2
    assert data["timeout_count"] == 1


def test_simulate_rwlock_starvation() -> None:
    reqs = [
        {"id": "r1", "mode": "read", "arrival": 0, "duration": 4},
        {"id": "w1", "mode": "write", "arrival": 1, "duration": 3},
        {"id": "r2", "mode": "read", "arrival": 2, "duration": 4},
    ]
    rp = mod.handle_tool("simulate_rwlock", {"requests": reqs, "policy": "reader_priority", "starvation_threshold": 4.0})
    wp = mod.handle_tool("simulate_rwlock", {"requests": reqs, "policy": "writer_priority", "starvation_threshold": 4.0})
    assert rp["ok"] is True and wp["ok"] is True
    assert rp["result"]["avg_writer_wait"] > wp["result"]["avg_writer_wait"]
    assert "w1" in rp["result"]["starved_tasks"]


def test_simulate_barrier_waves() -> None:
    res = mod.handle_tool("simulate_barrier", {"parties": 3, "arrivals": [1, 2, 10, 12, 13, 14, 15], "timeout": 5.0})
    assert res["ok"] is True
    data = res["result"]
    assert data["broken_waves"] == 1
    assert data["released_waves"] == 1
    assert data["incomplete_waves"] == 1


def test_verify_lock_order_detects_inversion() -> None:
    ok_res = mod.handle_tool("verify_lock_order", {"tasks": [{"id": "t1", "locks": ["A", "B"]}, {"id": "t2", "locks": ["A", "B", "C"]}]})
    assert ok_res["ok"] is True
    assert ok_res["result"]["deadlock_free"] is True

    bad = mod.handle_tool("verify_lock_order", {"tasks": [{"id": "t1", "locks": ["A", "B"]}, {"id": "t2", "locks": ["B", "A"]}]})
    assert bad["ok"] is True
    assert bad["result"]["deadlock_free"] is False
    assert bad["result"]["inversion_count"] == 1


def test_audit_sync_policy() -> None:
    good = mod.handle_tool("audit_sync_policy", {"policy": {"kind": "rwlock", "mode": "fair_fifo", "timeout_enabled": True}})
    assert good["result"]["grade"] == "pass"
    bad = mod.handle_tool("audit_sync_policy", {"policy": {"kind": "rwlock", "mode": "reader_priority", "timeout_enabled": False, "reentrant_guard": False}})
    assert bad["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("simulate_semaphore", {"permits": 0, "requests": []})["ok"] is False
    assert mod.handle_tool("simulate_rwlock", {"requests": [{"id": "x", "mode": "bad"}]})["ok"] is False
    assert mod.handle_tool("simulate_barrier", {"parties": 0, "arrivals": [1]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-workflow-mutex-sim"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"parties": 2, "arrivals": [1, 3]})
    assert mod.main(["--tool", "simulate_barrier", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "simulate_barrier", "--args", "{bad"]) == 2
