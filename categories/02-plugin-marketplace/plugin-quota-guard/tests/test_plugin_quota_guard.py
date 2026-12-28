"""Tests for plugin-quota-guard plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_quota_guard as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-quota-guard"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True


def test_validate_plugin_quota_compliant_and_violation() -> None:
    ok = mod.validate_plugin_quota(
        {"id": "p-small", "cpu_cores": 0.25, "memory_mb": 128, "timeout_sec": 10, "tool_count": 4, "rpm": 30},
        tier="free",
    )
    assert ok["compliant"] is True
    assert ok["violation_count"] == 0

    bad = mod.validate_plugin_quota(
        {"id": "p-big", "cpu_cores": 1.0, "memory_mb": 512, "timeout_sec": 28, "rpm": 100},
        tier="free",
    )
    assert bad["compliant"] is False
    assert bad["violation_count"] == 3
    assert bad["warning_count"] == 1


def test_detect_noisy_neighbors() -> None:
    profiles = [
        {"id": "quiet-1", "cpu_cores": 0.2, "memory_mb": 128, "rpm": 20},
        {"id": "quiet-2", "cpu_cores": 0.2, "memory_mb": 128, "rpm": 25},
        {"id": "quiet-3", "cpu_cores": 0.3, "memory_mb": 192, "rpm": 30},
        {"id": "hog", "cpu_cores": 8.0, "memory_mb": 4096, "rpm": 1500},
    ]
    res = mod.detect_noisy_neighbors(profiles)
    assert res["noisy_count"] >= 1
    assert res["noisy_neighbors"][0]["plugin_id"] == "hog"


def test_simulate_fleet_capacity_states() -> None:
    profiles = [
        {"id": "a", "cpu_cores": 2.0, "memory_mb": 1024, "rpm": 600},
        {"id": "b", "cpu_cores": 2.0, "memory_mb": 1024, "rpm": 600},
    ]
    healthy = mod.simulate_fleet_capacity(profiles, {"cpu_cores": 16, "memory_mb": 8192, "rps": 100}, concurrency_factor=0.5)
    assert healthy["status"] == "healthy"

    over = mod.simulate_fleet_capacity(profiles, {"cpu_cores": 2, "memory_mb": 8192, "rps": 100}, concurrency_factor=1.0)
    assert over["status"] == "overloaded"
    assert over["bottleneck"] == "cpu_cores"


def test_recommend_tier_progression() -> None:
    small = mod.recommend_tier({"id": "s", "cpu_cores": 0.2, "memory_mb": 128, "rpm": 20}, headroom_ratio=0.2)
    assert small["recommended_tier"] == "free"

    mid = mod.recommend_tier({"id": "m", "cpu_cores": 1.0, "memory_mb": 512, "rpm": 200}, headroom_ratio=0.2)
    assert mid["recommended_tier"] == "standard"

    huge = mod.recommend_tier({"id": "x", "cpu_cores": 64, "memory_mb": 65536}, headroom_ratio=0.0)
    assert huge["fits_existing_tiers"] is False
    assert huge["recommended_tier"] == "custom_enterprise"


def test_enforce_quota_policy_batch() -> None:
    profiles = [
        {"id": "ok", "tier": "free", "cpu_cores": 0.2, "memory_mb": 128},
        {"id": "warn", "tier": "free", "cpu_cores": 0.45, "memory_mb": 128},
        {"id": "up", "tier": "free", "cpu_cores": 1.5, "memory_mb": 512},
        {"id": "rej", "tier": "enterprise", "cpu_cores": 100.0, "memory_mb": 1024},
    ]
    res = mod.enforce_quota_policy(profiles)
    assert res["summary"] == {"allow": 1, "throttle": 1, "upgrade_required": 1, "reject": 1}


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("recommend_tier", {"profile": {"cpu_cores": 0.1}})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "recommend_tier"

    assert mod.handle_tool("validate_plugin_quota", {"profile": {}, "tier": "ultra"})["ok"] is False
    assert mod.handle_tool("validate_plugin_quota", {"profile": {"cpu_cores": -1}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "recommend_tier", "--args", json.dumps({"profile": {"cpu_cores": 0.2, "memory_mb": 128}})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["recommended_tier"] == "free"

    assert mod.main(["--tool", "recommend_tier", "--args", "{bad"]) == 2
