"""Tests for chart-axis-scales plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chart_axis_scales as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-chart-axis-scales"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_linear_ticks_nice_bounds() -> None:
    res = mod.linear_ticks(3, 97, target_ticks=6, include_zero=True)
    assert res["min"] == 0.0
    assert res["max"] >= 97
    assert res["step"] in (10.0, 20.0, 25.0, 50.0)
    assert len(res["ticks"]) >= 5


def test_nonlinear_ticks_log_symlog_sqrt() -> None:
    log_r = mod.nonlinear_ticks(2, 850, scale="log10")
    assert log_r["min"] == 1.0 and log_r["max"] == 1000.0
    assert log_r["ticks"][0]["pos"] == 0.0 and log_r["ticks"][-1]["pos"] == 1.0

    sym_r = mod.nonlinear_ticks(-50, 50, scale="symlog", linthresh=1.0)
    assert any(t["value"] == 0.0 for t in sym_r["ticks"])

    sq_r = mod.nonlinear_ticks(0, 100, scale="sqrt")
    assert sq_r["ticks"][0]["pos"] == 0.0


def test_histogram_bins_all_methods() -> None:
    vals = [1, 2, 2, 3, 4, 5, 5, 6, 8, 10, 14, 20]
    for method in ("sturges", "scott", "freedman_diaconis", "equal_width", "quantile"):
        res = mod.compute_histogram_bins(vals, method=method)
        assert sum(res["counts"]) == len(vals)
        assert len(res["edges"]) == res["bin_count"] + 1


def test_thin_labels_reduces_collisions() -> None:
    labels = [f"2026-01-{d:02d}" for d in range(1, 21)]
    res = mod.thin_labels(labels, axis_px=300, char_px=7.0, min_gap_px=8.0, keep_ends=True)
    assert res["kept_count"] < res["original_count"]
    assert res["kept_indices"][0] == 0
    assert res["kept_indices"][-1] == 19


def test_compute_banking_aspect() -> None:
    res = mod.compute_banking_aspect([1, 3, 2, 6, 4, 9, 5, 11])
    assert 0.8 <= res["aspect_ratio"] <= 4.0
    assert res["recommended_width"] == 680


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("nonlinear_ticks", {"lo": -5, "hi": 10, "scale": "log10"})["ok"] is False
    assert mod.handle_tool("nonlinear_ticks", {"lo": -5, "hi": 10, "scale": "sqrt"})["ok"] is False
    assert mod.handle_tool("compute_histogram_bins", {"values": []})["ok"] is False
    assert mod.handle_tool("compute_banking_aspect", {"y_values": [1]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"lo": 0, "hi": 95, "target_ticks": 5})
    assert mod.main(["--tool", "linear_ticks", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["max"] >= 95
