"""Tests for superai-rate-adaptive-aimd."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import rate_adaptive_aimd as mod  # noqa: E402


def _sample_trace() -> list[dict[str, float]]:
    return [
        {"tick": 0, "rtt_ms": 40, "offered": 8, "error_rate": 0.0},
        {"tick": 1, "rtt_ms": 42, "offered": 11, "error_rate": 0.0},
        {"tick": 2, "rtt_ms": 50, "offered": 13, "error_rate": 0.01},
        {"tick": 3, "rtt_ms": 210, "offered": 18, "error_rate": 0.12},
        {"tick": 4, "rtt_ms": 195, "offered": 16, "error_rate": 0.08},
        {"tick": 5, "rtt_ms": 55, "offered": 10, "error_rate": 0.0},
        {"tick": 6, "rtt_ms": 45, "offered": 9, "error_rate": 0.0},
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
    assert manifest["id"] == "superai-rate-adaptive-aimd"
    assert manifest["slug"] == "rate-adaptive-aimd"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True
    assert manifest["homepage"] == "https://superai.fan/plugins/rate-adaptive-aimd"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_simulate_aimd_backoff_and_probe() -> None:
    res = mod.handle_tool(
        "simulate_aimd",
        {
            "trace": _sample_trace(),
            "initial_limit": 10,
            "min_limit": 2,
            "max_limit": 30,
            "add_step": 1.5,
            "backoff_factor": 0.6,
            "latency_threshold_ms": 140,
            "error_threshold": 0.05,
            "cooldown_ticks": 1,
        },
    )
    assert res["ok"] is True
    summary = res["result"]["summary"]
    assert summary["ticks"] == 7
    assert summary["backoff_count"] >= 1
    assert summary["probe_count"] >= 1
    assert any(s["action"] == "cooldown_hold" for s in res["result"]["steps"])


def test_simulate_vegas_queue_control() -> None:
    trace = [
        {"rtt_ms": 30, "offered": 10, "error_rate": 0.0},
        {"rtt_ms": 32, "offered": 10, "error_rate": 0.0},
        {"rtt_ms": 95, "offered": 15, "error_rate": 0.0},
        {"rtt_ms": 100, "offered": 14, "error_rate": 0.0},
        {"rtt_ms": 31, "offered": 8, "error_rate": 0.0},
    ]
    res = mod.handle_tool(
        "simulate_vegas",
        {"trace": trace, "initial_limit": 10, "alpha": 2, "beta": 4, "min_rtt_reset_ticks": 3},
    )
    assert res["ok"] is True
    summary = res["result"]["summary"]
    assert summary["increase_count"] >= 1
    assert summary["decrease_count"] >= 1
    assert summary["p95_rtt_ms"] >= summary["p50_rtt_ms"]


def test_compare_controllers_ranking() -> None:
    res = mod.handle_tool("compare_controllers", {"trace": _sample_trace(), "fixed_limit": 10})
    assert res["ok"] is True
    data = res["result"]
    assert len(data["comparison"]) == 3
    assert data["recommended"] == data["ranking"][0]
    assert set(data["ranking"]) == {"aimd", "vegas_lite", "fixed"}


def test_tune_aimd_params_grid() -> None:
    res = mod.handle_tool(
        "tune_aimd_params",
        {
            "trace": _sample_trace(),
            "add_steps": [0.5, 1.5],
            "backoff_factors": [0.5, 0.8],
            "top_k": 3,
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["evaluated"] == 4
    assert len(data["top_candidates"]) == 3
    assert data["best"] == data["top_candidates"][0]


def test_audit_controller_config_grades() -> None:
    good = mod.handle_tool(
        "audit_controller_config",
        {
            "controller_type": "aimd",
            "config": {"min_limit": 2, "max_limit": 50, "initial_limit": 10, "backoff_factor": 0.7, "add_step": 1, "cooldown_ticks": 2},
        },
    )
    assert good["ok"] is True
    assert good["result"]["grade"] == "pass"

    bad = mod.handle_tool(
        "audit_controller_config",
        {
            "controller_type": "vegas",
            "config": {"min_limit": 0, "max_limit": 20, "initial_limit": 25, "alpha": 5, "beta": 3},
        },
    )
    assert bad["ok"] is True
    assert bad["result"]["grade"] == "fail"
    assert bad["result"]["finding_count"] >= 3


def test_error_handling_and_unknown_tool() -> None:
    assert mod.handle_tool("missing_tool")["ok"] is False
    assert mod.handle_tool("simulate_aimd", {"trace": []})["ok"] is False
    assert mod.handle_tool("simulate_aimd", {"trace": _sample_trace(), "backoff_factor": 1.2})["ok"] is False
    assert mod.handle_tool("simulate_vegas", {"trace": _sample_trace(), "alpha": 8, "beta": 2})["ok"] is False
    assert mod.handle_tool("audit_controller_config", {"controller_type": "other", "config": {}})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-rate-adaptive-aimd"
    assert len(listed["tools"]) == 5

    args_json = json.dumps({"trace": _sample_trace(), "initial_limit": 10})
    assert mod.main(["--tool", "simulate_aimd", "--args", args_json]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True

    assert mod.main(["--tool", "simulate_aimd", "--args", "{bad"]) == 2
