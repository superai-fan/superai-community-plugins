"""Tests for batch-backfill-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import batch_backfill_sim as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-batch-backfill-sim"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_slice_partitions_date_and_id() -> None:
    dt = mod.slice_partitions("date", start_date="2026-06-01", end_date="2026-06-14", chunk_days=7, rows_per_day=100)
    assert dt["partition_count"] == 2
    assert dt["total_estimated_rows"] == 1400

    ids = mod.slice_partitions("id", start_id=1, end_id=1000, chunk_size=300)
    assert ids["partition_count"] == 4
    assert ids["total_estimated_rows"] == 1000


def test_estimate_catchup_eta_and_contention() -> None:
    ok = mod.estimate_catchup_eta(360000, throttle_rps=100, live_rps=200, db_max_rps=1000, start_iso="2026-06-01T00:00:00+00:00")
    assert ok["eta_hours"] == 1.0
    assert ok["safe_for_live_traffic"] is True
    assert ok["estimated_finish_iso"] == "2026-06-01T01:00:00+00:00"

    bad = mod.estimate_catchup_eta(1000, throttle_rps=500, live_rps=600, db_max_rps=1000)
    assert bad["safe_for_live_traffic"] is False
    assert bad["contention_status"] == "overloaded"


def test_plan_checkpoints() -> None:
    parts = mod.slice_partitions("id", start_id=1, end_id=1000, chunk_size=250)["partitions"]
    cp = mod.plan_checkpoints(parts, checkpoint_every=2)
    assert cp["checkpoint_count"] == 2
    assert cp["max_rework_rows_on_crash"] == 500


def test_estimate_backfill_cost() -> None:
    cost = mod.estimate_backfill_cost(1_000_000, throttle_rps=1000, compute_cost_per_hour=1.0, io_cost_per_million=2.0, retry_overhead_pct=0.0)
    assert cost["io_cost"] == 2.0
    assert cost["total_estimated_cost"] > 2.0


def test_audit_backfill_plan() -> None:
    bad = mod.audit_backfill_plan({"throttle_rps": 0, "checkpoint_enabled": False})
    assert bad["verdict"] == "fail"

    good = mod.audit_backfill_plan({
        "throttle_rps": 100,
        "live_rps": 200,
        "db_max_rps": 1000,
        "checkpoint_enabled": True,
        "idempotent_writes": True,
        "dry_run_tested": True,
    })
    assert good["verdict"] == "pass"


def test_invalid_inputs_rejected() -> None:
    assert mod.handle_tool("slice_partitions", {"mode": "invalid"})["ok"] is False
    assert mod.handle_tool("estimate_catchup_eta", {"total_rows": 0, "throttle_rps": 10})["ok"] is False


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"mode": "id", "start_id": 1, "end_id": 10, "chunk_size": 5})
    assert mod.main(["--tool", "slice_partitions", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "slice_partitions", "--args", "{bad"]) == 2
