"""Tests for stats-summary-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import stats_summary_kit as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-stats-summary-kit"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_describe_series_core_metrics() -> None:
    vals = [10, 12, 12, 14, 15, 18, 22, 25]
    res = mod.describe_series(vals, percentiles=[25, 50, 75, 90])
    assert res["count"] == 8
    assert res["mean"] == 16.0
    assert res["median"] == 14.5
    assert res["modes"] == [12.0]
    assert res["iqr"] > 0
    assert "p90" in res["percentiles"]


def test_detect_outliers_tukey_and_mad() -> None:
    data = [10, 11, 10, 12, 11, 10, 12, 100]
    tukey = mod.detect_outliers(data, method="tukey")
    assert tukey["outlier_count"] == 1
    assert tukey["outliers"][0]["value"] == 100.0

    mad = mod.detect_outliers(data, method="mad", threshold=3.5)
    assert mad["outlier_count"] == 1
    assert mad["outliers"][0]["index"] == 7


def test_correlate_series_linear_and_monotonic() -> None:
    x = [1, 2, 3, 4, 5]
    y = [3, 5, 7, 9, 11]
    res = mod.correlate_series(x, y)
    assert abs(res["pearson_r"] - 1.0) < 1e-6
    assert abs(res["spearman_rho"] - 1.0) < 1e-6
    assert abs(res["ols_slope"] - 2.0) < 1e-6
    assert abs(res["ols_intercept"] - 1.0) < 1e-6


def test_ab_test_welch_continuous() -> None:
    res = mod.ab_test_welch(
        control=[10, 11, 9, 10, 10, 11],
        treatment=[15, 16, 14, 15, 15, 16],
    )
    assert res["test"] == "welch_t"
    assert res["significant"] is True
    assert res["difference"] == 5.0
    assert res["p_value_approx"] < 0.01


def test_ab_test_two_proportion() -> None:
    res = mod.ab_test_welch(
        control_conversions=100, control_total=1000,
        treatment_conversions=145, treatment_total=1000,
    )
    assert res["test"] == "two_proportion_z"
    assert res["significant"] is True
    assert abs(res["relative_lift"] - 0.45) < 0.01


def test_estimate_sample_size_both_modes() -> None:
    prop = mod.estimate_sample_size("proportion", baseline_rate=0.05, mde_relative=0.20, alpha=0.05, power=0.8)
    assert prop["sample_size_per_variant"] > 1000
    assert prop["total_sample_size"] == prop["sample_size_per_variant"] * 2

    cont = mod.estimate_sample_size("continuous", stdev=10.0, mde_absolute=2.0, alpha=0.05, power=0.8)
    assert 350 <= cont["sample_size_per_variant"] <= 420


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("describe_series", {"values": []})["ok"] is False
    assert mod.handle_tool("correlate_series", {"x": [1, 2], "y": [1]})["ok"] is False
    assert mod.handle_tool("detect_outliers", {"values": [1, 2, 3], "method": "iqr_bad"})["ok"] is False
    assert mod.handle_tool("estimate_sample_size", {"metric_type": "proportion", "baseline_rate": 1.5, "mde_relative": 0.1})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("describe_series", {"values": [1, 2, 3]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "describe_series"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"values": [1, 2, 3, 4, 5]})
    assert mod.main(["--tool", "describe_series", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["mean"] == 3.0
