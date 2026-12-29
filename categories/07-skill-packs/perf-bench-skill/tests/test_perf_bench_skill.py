"""Tests for perf-bench-skill."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-perf-bench-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: perf-bench-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_benchmark_design() -> None:
    good = handle_tool("audit_benchmark_design", {
        "warmup_discarded": True,
        "generator_mode": "open_loop",
        "realistic_traffic_mix": True,
        "env_isolated": True,
        "repeat_runs": 5,
        "duration_sec": 120,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_benchmark_design", {
        "warmup_discarded": False,
        "generator_mode": "closed_loop",
        "coordinated_omission_fixed": False,
        "for_sla_validation": True,
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 2


def test_analyze_latency_variance_stable_and_noisy() -> None:
    stable = handle_tool("analyze_latency_variance", {"samples": [10, 11, 10, 12, 11, 10, 11, 12, 11, 10]})
    assert stable["ok"] is True and stable["result"]["status"] == "READY"
    assert stable["result"]["cv_pct"] < 15.0

    noisy = handle_tool("analyze_latency_variance", {"samples": [10, 11, 12, 10, 50, 95, 11, 12, 11, 120], "max_cv_pct": 20.0})
    assert noisy["ok"] is True and noisy["result"]["status"] == "CONDITIONAL"
    assert noisy["result"]["outlier_count"] >= 2


def test_evaluate_regression_gate() -> None:
    pass_res = handle_tool("evaluate_regression_gate", {
        "baseline": {"p50_ms": 10.0, "p95_ms": 40.0, "p99_ms": 60.0, "throughput_rps": 1000},
        "candidate": {"p50_ms": 10.2, "p95_ms": 42.0, "p99_ms": 64.0, "throughput_rps": 980},
    })
    assert pass_res["ok"] is True and pass_res["result"]["status"] == "READY"

    fail_res = handle_tool("evaluate_regression_gate", {
        "baseline": {"p95_ms": 40.0, "p99_ms": 60.0, "throughput_rps": 1000},
        "candidate": {"p95_ms": 50.0, "p99_ms": 80.0, "throughput_rps": 800},
    })
    assert fail_res["ok"] is True and fail_res["result"]["status"] == "BLOCKED"
    assert len(fail_res["result"]["blockers"]) == 3


def test_build_checklist_variants() -> None:
    svc = handle_tool("build_load_test_checklist", {"kind": "service_load_test"})
    micro = handle_tool("build_load_test_checklist", {"kind": "micro_benchmark"})
    assert svc["ok"] is True and svc["result"]["total_items"] == 5
    assert micro["ok"] is True and micro["result"]["total_items"] == 4


def test_render_bench_review() -> None:
    rep = handle_tool("render_bench_review", {
        "suite_name": "api-v2-bench",
        "design": {"warmup_discarded": True, "generator_mode": "open_loop", "realistic_traffic_mix": True, "env_isolated": True, "repeat_runs": 3, "duration_sec": 60},
        "samples": [10, 11, 12, 11, 10, 12],
        "regression": {"baseline": {"p95_ms": 20}, "candidate": {"p95_ms": 21}},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("analyze_latency_variance", {"samples": [1, 2]})["ok"] is False
    assert handle_tool("audit_benchmark_design", {"generator_mode": "random"})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "analyze_latency_variance", "--args", json.dumps({"samples": [10, 11, 10, 12]})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "READY"
    assert main(["--tool", "analyze_latency_variance", "--args", "{bad"]) == 2
