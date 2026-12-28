"""Tests for superai-model-latency-bench."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import model_latency_bench as mod  # noqa: E402


def _samples() -> list[dict]:
    return [
        {"model": "fast-a", "ttft_ms": 120, "total_ms": 800, "output_tokens": 80, "ok": True},
        {"model": "fast-a", "ttft_ms": 160, "total_ms": 1000, "output_tokens": 100, "ok": True},
        {"model": "fast-a", "ttft_ms": 200, "total_ms": 1200, "output_tokens": 120, "ok": True},
        {"model": "slow-b", "ttft_ms": 400, "total_ms": 2000, "output_tokens": 60, "ok": True},
        {"model": "slow-b", "ttft_ms": 450, "total_ms": 2500, "output_tokens": 50, "ok": True},
        {"model": "slow-b", "ok": False, "error": "timeout"},
    ]


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-model-latency-bench"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14


def test_percentiles_and_tps() -> None:
    assert mod.percentile([10.0, 20.0, 30.0, 40.0], 50) == 25.0
    assert mod.percentile([10.0, 20.0, 30.0, 40.0], 95) == 38.5
    bench = mod.benchmark_samples(_samples())
    top = bench["ranking"][0]
    assert top["model"] == "fast-a"
    assert top["rank"] == 1
    assert top["tps_mean"] == 100.0
    assert top["decode_tps_mean"] > 110.0
    assert top["success_rate"] == 1.0


def test_compare_models_markdown_and_winners() -> None:
    res = mod.compare_models(_samples(), title="Nightly Eval")
    assert res["winners"]["overall"] == "fast-a"
    assert res["winners"]["fastest_ttft"] == "fast-a"
    assert res["winners"]["highest_tps"] == "fast-a"
    assert "## Nightly Eval" in res["markdown"]
    assert "| Rank | Model |" in res["markdown"]
    assert "`slow-b`" in res["markdown"]


def test_all_failed_model_ranks_last() -> None:
    samples = [
        {"model": "good", "ttft_ms": 200, "total_ms": 1000, "output_tokens": 50, "ok": True},
        {"model": "broken", "ok": False, "error": "http_500"},
    ]
    bench = mod.benchmark_samples(samples)
    assert bench["ranking"][0]["model"] == "good"
    assert bench["ranking"][1]["model"] == "broken"
    assert bench["ranking"][1]["score"] == 0.0
    assert bench["ranking"][1]["errors"] == {"http_500": 1}


def test_evaluate_sla() -> None:
    sla = {"max_ttft_p95_ms": 250, "max_latency_p99_ms": 1500, "min_tps": 80, "min_success_rate": 0.95}
    res = mod.evaluate_sla(_samples(), sla)
    assert res["passing_models"] == ["fast-a"]
    assert res["all_passed"] is False
    slow = next(r for r in res["results"] if r["model"] == "slow-b")
    assert len(slow["breaches"]) == 4


def test_benchmark_with_runner() -> None:
    def runner(model: str, prompt: str) -> dict:
        if model == "m1":
            return {"ttft_ms": 100, "total_ms": 500, "output_tokens": 25, "ok": True}
        return {"ttft_ms": 200, "total_ms": 800, "output_tokens": 24, "ok": True}

    out = mod.benchmark_with_runner(["m1", "m2"], ["p1", "p2"], runner)
    assert out["total_samples"] == 4
    assert out["winners"]["overall"] == "m1"


def test_handle_tool_and_cli(capsys) -> None:
    assert mod.handle_tool("benchmark_samples", {"samples": []})["ok"] is False
    assert mod.handle_tool("missing", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == mod.PLUGIN_ID

    args = json.dumps({"samples": _samples()[:2]})
    assert mod.main(["--tool", "compare_models", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["model_count"] == 1
