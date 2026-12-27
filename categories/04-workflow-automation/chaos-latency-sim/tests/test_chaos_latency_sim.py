"""Tests for superai-chaos-latency-sim."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chaos_latency_sim as mod  # noqa: E402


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
    assert manifest["id"] == "superai-chaos-latency-sim"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_sim_latency_trace_distributions() -> None:
    ln = mod.handle_tool("sim_latency_trace", {"samples": 200, "distribution": "lognormal", "seed": 7})
    assert ln["ok"] is True
    assert ln["result"]["p99_ms"] >= ln["result"]["p50_ms"]

    pa = mod.handle_tool("sim_latency_trace", {"samples": 200, "distribution": "pareto", "seed": 7})
    assert pa["ok"] is True
    assert pa["result"]["max_ms"] >= pa["result"]["p95_ms"]


def test_sim_fanout_tail_amplifies() -> None:
    res = mod.handle_tool("sim_fanout_tail", {"fanout": 10, "samples": 200, "seed": 11})
    assert res["ok"] is True
    assert res["result"]["p95_amplification_factor"] > 1.2


def test_sim_hedged_requests_reduces_tail() -> None:
    res = mod.handle_tool("sim_hedged_requests", {"samples": 300, "median_ms": 25, "sigma": 0.9, "hedge_delay_ms": 40, "seed": 42})
    assert res["ok"] is True
    assert res["result"]["hedged"]["p99_ms"] <= res["result"]["baseline"]["p99_ms"]
    assert res["result"]["hedges_sent"] > 0


def test_sweep_hedge_delays() -> None:
    res = mod.handle_tool("sweep_hedge_delays", {"hedge_delays_ms": [20, 60, 120], "max_extra_load_pct": 25, "samples": 200, "seed": 5})
    assert res["ok"] is True
    assert len(res["result"]["curve"]) == 3
    assert res["result"]["recommended"] is not None


def test_audit_chaos_profile() -> None:
    good = mod.handle_tool("audit_chaos_profile", {"profile": {"tail_ratio_p99_p50": 2.0, "loss_prob": 0.001}})
    assert good["result"]["grade"] == "pass"
    bad = mod.handle_tool("audit_chaos_profile", {"profile": {"tail_ratio_p99_p50": 10.0, "loss_prob": 0.05}})
    assert bad["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("sim_latency_trace", {"distribution": "bad"})["ok"] is False
    assert mod.handle_tool("sim_fanout_tail", {"fanout": 0})["ok"] is False
    assert mod.handle_tool("sim_hedged_requests", {"hedge_delay_ms": 0})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-chaos-latency-sim"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"samples": 50, "hedge_delay_ms": 40, "seed": 1})
    assert mod.main(["--tool", "sim_hedged_requests", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "sim_hedged_requests", "--args", "{bad"]) == 2
