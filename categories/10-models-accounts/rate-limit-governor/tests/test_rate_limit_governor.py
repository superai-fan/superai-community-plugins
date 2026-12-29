"""Tests for superai-rate-limit-governor."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import rate_limit_governor as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-rate-limit-governor"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14


def test_rpm_throttle_and_refill() -> None:
    quota = {"rpm": 2, "tpm": 10000, "burst_multiplier": 1.0}
    r1 = mod.check_and_consume("t1", 100, quota, now_ts=0.0)
    r2 = mod.check_and_consume("t1", 100, quota, state=r1["state"], now_ts=1.0)
    r3 = mod.check_and_consume("t1", 100, quota, state=r2["state"], now_ts=2.0)
    assert r1["allowed"] is True
    assert r2["allowed"] is True
    assert r3["allowed"] is False
    assert r3["retry_after_s"] > 0.0
    assert "bucket_rpm_exceeded" in r3["reasons"]

    # After 60 seconds, sliding window clears and bucket refills.
    r4 = mod.check_and_consume("t1", 100, quota, state=r3["state"], now_ts=62.0)
    assert r4["allowed"] is True


def test_tpm_limit_and_burst_multiplier() -> None:
    quota = {"rpm": 10, "tpm": 500, "burst_multiplier": 1.5}
    r1 = mod.check_and_consume("t1", 600, quota, now_ts=0.0)
    assert r1["allowed"] is True
    assert r1["remaining_tpm"] == 150.0
    r2 = mod.check_and_consume("t1", 200, quota, state=r1["state"], now_ts=1.0)
    assert r2["allowed"] is False
    assert "bucket_tpm_exceeded" in r2["reasons"]


def test_sliding_window_mode() -> None:
    quota = {"rpm": 2, "tpm": 1000}
    r1 = mod.check_and_consume("t1", 100, quota, now_ts=10.0, mode="sliding_window")
    r2 = mod.check_and_consume("t1", 100, quota, state=r1["state"], now_ts=20.0, mode="sliding_window")
    r3 = mod.check_and_consume("t1", 100, quota, state=r2["state"], now_ts=30.0, mode="sliding_window")
    assert r3["allowed"] is False
    assert r3["reasons"] == ["window_rpm_exceeded"]
    assert r3["retry_after_s"] == 40.0


def test_simulate_traffic_and_fairness() -> None:
    quotas = {
        "alpha": {"rpm": 2, "tpm": 1000},
        "beta": {"rpm": 2, "tpm": 1000},
    }
    requests = [
        {"tenant_id": "alpha", "ts": 0, "tokens": 500},
        {"tenant_id": "alpha", "ts": 1, "tokens": 500},
        {"tenant_id": "alpha", "ts": 2, "tokens": 500},
        {"tenant_id": "beta", "ts": 0, "tokens": 500},
        {"tenant_id": "beta", "ts": 1, "tokens": 500},
    ]
    sim = mod.simulate_traffic(requests, quotas)
    assert sim["allowed_count"] == 4
    assert sim["throttled_count"] == 1
    assert sim["fairness"]["jain_index"] == 1.0


def test_handle_tool_errors_and_cli(capsys) -> None:
    assert mod.handle_tool("check_and_consume", {"tenant_id": "t1", "tokens": 10, "quota": {"rpm": 0, "tpm": 100}})["ok"] is False
    assert mod.handle_tool("compute_fairness", {"usage_by_tenant": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    args = json.dumps({"usage_by_tenant": {"a": 100, "b": 100}})
    assert mod.main(["--tool", "compute_fairness", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["jain_index"] == 1.0
