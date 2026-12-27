"""Tests for superai-circuit-bulkhead."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import circuit_bulkhead as mod  # noqa: E402


def _noisy_ticks() -> list[dict]:
    return [
        {"demands": {"core": 6, "slow": 6}, "service_latency_ms": {"core": 20, "slow": 250}},
        {"demands": {"core": 6, "slow": 8}, "service_latency_ms": {"core": 20, "slow": 300}},
        {"demands": {"core": 5, "slow": 4}, "service_latency_ms": {"core": 20, "slow": 200}},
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
    assert manifest["id"] == "superai-circuit-bulkhead"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True
    assert manifest["homepage"].startswith("https://superai.fan/plugins/")
    assert manifest["homepage"].endswith(manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_shared_pool_cascading_contention() -> None:
    res = mod.handle_tool("simulate_shared_pool", {"total_slots": 12, "ticks": _noisy_ticks(), "queue_limit": 2})
    assert res["ok"] is True
    data = res["result"]
    assert data["saturated_ticks"] == 3
    assert data["per_service"]["core"]["rejected"] > 0


def test_bulkhead_isolates_healthy_service() -> None:
    res = mod.handle_tool(
        "simulate_bulkhead_pool",
        {"allocations": {"core": 6, "slow": 6}, "ticks": _noisy_ticks(), "shared_overflow_slots": 0},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["per_service"]["core"]["success_rate"] == 1.0
    assert data["per_service"]["slow"]["rejected"] > 0


def test_compare_isolation_modes_prefers_bulkhead() -> None:
    res = mod.handle_tool(
        "compare_isolation_modes",
        {
            "total_slots": 12,
            "allocations": {"core": 6, "slow": 6},
            "ticks": _noisy_ticks(),
            "degraded_services": ["slow"],
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["recommended"] == "bulkhead"
    assert data["blast_radius_improvement"] > 0.0
    assert data["bulkhead_healthy_success_rate"] == 1.0


def test_optimize_pool_splits_respects_floors_and_reserve() -> None:
    res = mod.handle_tool(
        "optimize_pool_splits",
        {
            "total_slots": 40,
            "reserve_ratio": 0.1,
            "services": [
                {"name": "checkout", "peak_demand": 14, "criticality": 2.0, "min_slots": 8},
                {"name": "search", "peak_demand": 16, "criticality": 1.0, "min_slots": 6},
                {"name": "reports", "peak_demand": 10, "criticality": 0.5, "min_slots": 2},
            ],
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["shared_overflow_slots"] == 4
    assert data["allocated_slots"] == 36
    assert data["allocations"]["checkout"] >= 8
    assert data["allocations"]["checkout"] > data["allocations"]["reports"]


def test_audit_bulkhead_policy_grades() -> None:
    good = mod.handle_tool(
        "audit_bulkhead_policy",
        {"total_slots": 20, "allocations": {"core": 10, "search": 6, "batch": 4}, "critical_services": ["core"]},
    )
    assert good["ok"] is True
    assert good["result"]["grade"] == "pass"

    bad = mod.handle_tool(
        "audit_bulkhead_policy",
        {"total_slots": 10, "allocations": {"big": 9, "zero": 0, "extra": 4}, "critical_services": ["missing"]},
    )
    assert bad["ok"] is True
    assert bad["result"]["grade"] == "fail"
    assert bad["result"]["finding_count"] >= 3


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("simulate_shared_pool", {"total_slots": 0, "ticks": _noisy_ticks()})["ok"] is False
    assert mod.handle_tool("simulate_bulkhead_pool", {"allocations": {}, "ticks": _noisy_ticks()})["ok"] is False
    assert mod.handle_tool("optimize_pool_splits", {"total_slots": 4, "services": [{"name": "a", "min_slots": 3}, {"name": "b", "min_slots": 3}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-circuit-bulkhead"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"total_slots": 12, "ticks": _noisy_ticks()})
    assert mod.main(["--tool", "simulate_shared_pool", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "simulate_shared_pool", "--args", "{oops"]) == 2
