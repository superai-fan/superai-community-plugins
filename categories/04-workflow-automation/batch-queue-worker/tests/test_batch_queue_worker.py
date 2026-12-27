"""Tests for batch-queue-worker plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import batch_queue_worker as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == "superai-batch-queue-worker"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_priority_order_and_idempotency_dedup() -> None:
    tasks = [
        {"id": "low", "priority": 50, "idempotency_key": "k-low"},
        {"id": "high", "priority": 1, "idempotency_key": "k-high"},
        {"id": "high-dup", "priority": 2, "idempotency_key": "k-high"},
    ]
    res = mod.handle_tool("process_batch", {"tasks": tasks, "capacity": 10, "now_ts": 100.0})
    assert res["ok"] is True
    assert [p["id"] for p in res["result"]["processed"]] == ["high", "low"]
    assert res["result"]["deduped"] == ["high-dup"]
    assert res["result"]["metrics"]["dedup_count"] == 1


def test_token_bucket_rate_limit_and_refill() -> None:
    first = mod.handle_tool(
        "check_rate_limit",
        {"tokens": 2.0, "capacity": 5.0, "refill_per_sec": 1.0, "last_ts": 10.0, "now_ts": 10.0, "cost": 3.0},
    )
    assert first["ok"] is True
    assert first["result"]["allowed"] is False
    assert first["result"]["wait_seconds"] == 1.0

    second = mod.handle_tool(
        "check_rate_limit",
        {"tokens": 2.0, "capacity": 5.0, "refill_per_sec": 1.0, "last_ts": 10.0, "now_ts": 12.0, "cost": 3.0},
    )
    assert second["result"]["allowed"] is True
    assert second["result"]["bucket"]["tokens"] == 1.0


def test_checkpoint_pause_and_resume() -> None:
    tasks = [
        {"id": "t1", "priority": 1, "cost": 1},
        {"id": "t2", "priority": 2, "cost": 1},
        {"id": "t3", "priority": 3, "cost": 1},
    ]
    run1 = mod.handle_tool(
        "process_batch",
        {"tasks": tasks, "capacity": 2.0, "refill_per_sec": 1.0, "now_ts": 100.0},
    )
    assert run1["ok"] is True
    assert run1["result"]["metrics"]["processed_count"] == 2
    assert run1["result"]["metrics"]["rate_limited_count"] == 1

    run2 = mod.handle_tool(
        "resume_checkpoint",
        {
            "checkpoint": run1["result"]["checkpoint"],
            "new_tasks": [{"id": "t1-retry", "priority": 1, "idempotency_key": "t1"}],
            "now_ts": 102.0,
        },
    )
    assert run2["ok"] is True
    assert [p["id"] for p in run2["result"]["processed"]] == ["t3"]
    assert run2["result"]["deduped"] == ["t1-retry"]
    assert run2["result"]["metrics"]["deferred_count"] == 0


def test_failed_task_metrics() -> None:
    tasks = [
        {"id": "ok-1", "priority": 1},
        {"id": "bad-1", "priority": 2, "simulate_error": "boom"},
    ]
    res = mod.handle_tool("process_batch", {"tasks": tasks})
    assert res["ok"] is True
    assert res["result"]["metrics"]["processed_count"] == 1
    assert res["result"]["metrics"]["failed_count"] == 1
    assert res["result"]["metrics"]["success_rate"] == 0.5


def test_validation_error_missing_id() -> None:
    res = mod.handle_tool("process_batch", {"tasks": [{"priority": 1}]})
    assert res["ok"] is False
    assert "non-empty id" in res["error"]


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert mod.main(["--tool", "check_rate_limit", "--args", '{"capacity": 0}']) == 1
