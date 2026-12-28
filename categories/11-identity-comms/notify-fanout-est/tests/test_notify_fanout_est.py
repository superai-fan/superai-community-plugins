"""Tests for notify-fanout-est plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import notify_fanout_est as mod


def _tiers() -> list[dict]:
    return [
        {"name": "std", "subscribers": 45000, "priority": 2},
        {"name": "vip", "subscribers": 5000, "priority": 1},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-notify-fanout-est"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_estimate_fanout_capacity() -> None:
    est = mod.estimate_fanout_capacity(_tiers(), workers=8, msgs_per_worker_sec=50, retry_rate=0.0, sla_seconds=200)
    assert est["base_subscribers"] == 50000
    assert est["drain_seconds"] == 125.0
    assert est["meets_sla"] is True
    assert est["bottleneck"] == "worker_pool"

    capped = mod.estimate_fanout_capacity(_tiers(), workers=8, msgs_per_worker_sec=50, provider_rate_limit_sec=100, retry_rate=0.0, sla_seconds=200)
    assert capped["bottleneck"] == "provider_rate_limit"
    assert capped["meets_sla"] is False


def test_plan_batch_chunks_priority_order() -> None:
    plan = mod.plan_batch_chunks(_tiers(), chunk_size=2500, avg_payload_bytes=512, max_chunk_bytes=524288)
    assert plan["effective_chunk_size"] == 1024
    assert plan["chunks"][0]["tier"] == "vip"
    assert plan["total_subscribers"] == 50000


def test_model_retry_overhead() -> None:
    ret = mod.model_retry_overhead(10000, failure_rate=0.1, max_retries=3)
    assert ret["total_attempts"] == 11110
    assert ret["amplification_factor"] == 1.111


def test_compare_worker_configs() -> None:
    comp = mod.compare_worker_configs(_tiers(), [
        {"label": "small", "workers": 2},
        {"label": "large", "workers": 10},
    ], sla_seconds=150)
    assert comp["comparison"][0]["label"] == "large"
    assert comp["comparison"][0]["meets_sla"] is True


def test_render_fanout_markdown() -> None:
    md = mod.render_fanout_markdown(_tiers(), workers=8, title="Fanout Sizing")
    assert "# Fanout Sizing" in md["content"]
    assert "`vip`" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("estimate_fanout_capacity", {"tiers": []})["ok"] is False
    assert mod.handle_tool("model_retry_overhead", {"initial_volume": 100, "failure_rate": 1.5})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "model_retry_overhead", "--args", json.dumps({"initial_volume": 1000, "failure_rate": 0.1})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["total_attempts"] == 1111
