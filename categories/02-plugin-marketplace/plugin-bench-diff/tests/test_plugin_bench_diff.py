"""Tests for plugin-bench-diff."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_BENCHES = [
    {"name": "parse_latency_ms", "baseline": [10.0, 10.2, 9.8, 10.1, 10.0], "candidate": [12.5, 12.7, 12.3, 12.6, 12.4]},
    {"name": "index_ms", "baseline": [20.0, 20.5, 19.5, 20.2, 19.8], "candidate": [16.0, 16.2, 15.8, 16.1, 15.9]},
    {"name": "memory_mb", "baseline": [50.0, 50.2, 49.8, 50.1], "candidate": [50.1, 50.0, 49.9, 50.2]},
]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == PLUGIN_ID == "superai-plugin-bench-diff"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_welch_t_compare_significant_and_flat() -> None:
    sig = handle_tool("welch_t_compare", {"baseline": [10.0, 10.2, 9.8, 10.1, 10.0], "candidate": [13.0, 13.1, 12.9, 13.2, 13.0]})
    assert sig["ok"] is True
    assert sig["result"]["significant"] is True
    assert sig["result"]["pct_change"] > 29.0
    assert sig["result"]["cohens_d"] > 5.0

    flat = handle_tool("welch_t_compare", {"baseline": [10.0, 10.5, 9.5, 10.2], "candidate": [10.1, 10.4, 9.6, 10.1]})
    assert flat["result"]["significant"] is False


def test_compare_percentiles() -> None:
    res = handle_tool("compare_percentiles", {"baseline": [10, 12, 14, 16, 18], "candidate": [15, 18, 21, 24, 27]})
    assert res["ok"] is True
    assert res["result"]["percentiles"]["p50"]["delta_pct"] == 50.0
    assert res["result"]["percentiles"]["p95"]["candidate"] > res["result"]["percentiles"]["p95"]["baseline"]


def test_evaluate_regression_gate() -> None:
    res = handle_tool("evaluate_regression_gate", {"benchmarks": SAMPLE_BENCHES, "max_regression_pct": 5.0})
    assert res["ok"] is True
    assert res["result"]["gate_passed"] is False
    assert res["result"]["summary"]["fail"] == 1
    assert res["result"]["summary"]["improved"] == 1
    assert res["result"]["summary"]["pass"] == 1


def test_detect_outlier_samples() -> None:
    res = handle_tool("detect_outlier_samples", {"samples": [10, 10.1, 10.2, 9.9, 10.0, 45.0], "max_cv_pct": 15.0})
    assert res["ok"] is True
    assert res["result"]["outlier_count"] == 1
    assert res["result"]["outliers"] == [45.0]
    assert res["result"]["noisy"] is True


def test_render_bench_diff_report() -> None:
    res = handle_tool("render_bench_diff_report", {"benchmarks": SAMPLE_BENCHES, "title": "Wave 22 Bench Diff"})
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Wave 22 Bench Diff" in md
    assert "parse_latency_ms" in md
    assert "`fail`" in md


def test_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("welch_t_compare", {"baseline": [1.0], "candidate": [2.0, 3.0]})["ok"] is False
    assert handle_tool("detect_outlier_samples", {"samples": [1, 2]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "welch_t_compare", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    payload = json.dumps({"baseline": [10, 10.1, 9.9], "candidate": [12, 12.1, 11.9]})
    assert main(["--tool", "welch_t_compare", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["significant"] is True
