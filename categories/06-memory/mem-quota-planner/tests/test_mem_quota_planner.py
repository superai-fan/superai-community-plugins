"""Tests for mem-quota-planner plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import mem_quota_planner as mod

MEMORIES = [
    {"id": "m1", "age_days": 5, "access_count": 2, "importance": 0.7, "bytes": 1000, "pinned": False},
    {"id": "m2", "age_days": 200, "access_count": 15, "importance": 0.9, "bytes": 2000, "pinned": True},
    {"id": "m3", "age_days": 45, "access_count": 1, "importance": 0.5, "bytes": 4000},
    {"id": "m4", "age_days": 180, "access_count": 0, "importance": 0.5, "bytes": 5000},
    {"id": "m5", "age_days": 500, "access_count": 0, "importance": 0.1, "bytes": 3000},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-mem-quota-planner"
    assert manifest["slug"] == "mem-quota-planner"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_assign_tiers_and_savings() -> None:
    res = mod.assign_tiers(MEMORIES, hot_days=14, warm_days=90, cold_days=365)
    assert res["counts_by_tier"] == {"hot": 2, "warm": 1, "cold": 1, "evict": 1}
    assert res["total_effective_bytes"] < res["total_raw_bytes"]
    assert res["savings_ratio"] > 0.4


def test_estimate_compression_zlib() -> None:
    res = mod.estimate_compression(["memory payload entry " * 30, {"k": "value " * 25}], level=6)
    assert res["compression_ratio"] < 0.2
    assert res["space_savings_ratio"] > 0.8


def test_forecast_growth_exhaustion() -> None:
    fc = mod.forecast_growth(current_mb=100, quota_mb=200, monthly_growth_mb=50, months=6, compression_ratio=1.0)
    assert fc["exhausted_month"] == 2
    assert fc["timeline"][-1]["over_quota"] is True


def test_check_quotas_alerts() -> None:
    q = mod.check_quotas(MEMORIES, tier_quotas_bytes={"hot": 3500, "warm": 1000, "cold": 5000}, warn_ratio=0.8)
    assert q["healthy"] is False
    assert q["tiers"]["hot"]["status"] == "warn"
    assert q["tiers"]["warm"]["status"] == "exceeded"
    assert q["tiers"]["cold"]["status"] == "ok"


def test_compare_tier_plans() -> None:
    plans = [
        {"name": "generous", "hot_days": 60, "warm_days": 180, "cold_days": 600},
        {"name": "tight", "hot_days": 7, "warm_days": 30, "cold_days": 120},
    ]
    res = mod.compare_tier_plans(MEMORIES, plans)
    assert len(res["plans"]) == 2
    assert res["top_recall_plan"] == "generous"


def test_validation_errors() -> None:
    assert mod.handle_tool("assign_tiers", {"memories": MEMORIES, "hot_days": 100, "warm_days": 50})["ok"] is False
    assert mod.handle_tool("forecast_growth", {"current_mb": 10, "quota_mb": 0})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"current_mb": 50, "monthly_growth_mb": 25, "quota_mb": 100, "months": 4}
    assert mod.main(["--tool", "forecast_growth", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["exhausted_month"] == 2
