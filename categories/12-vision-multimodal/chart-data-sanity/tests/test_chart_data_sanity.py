"""Tests for chart-data-sanity plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chart_data_sanity as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-chart-data-sanity"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_pie_integrity_checks() -> None:
    bad = mod.check_pie_integrity([40, 35, 10, -5], expects_percent=True)
    assert bad["valid"] is False
    codes = {i["code"] for i in bad["issues"]}
    assert "negative_pie_value" in codes
    assert "percent_sum_mismatch" in codes

    many = mod.check_pie_integrity([10] * 10, expects_percent=True)
    assert any(i["code"] == "too_many_slices" for i in many["issues"])

    good = mod.check_pie_integrity([60, 25, 15], expects_percent=True)
    assert good["valid"] is True and good["issues"] == []


def test_bar_baseline_distortion() -> None:
    trunc = mod.check_bar_baseline([92, 95, 98], y_min=90)
    assert trunc["truncated"] is True
    assert trunc["distortion_factor"] > 2.0

    ok = mod.check_bar_baseline([10, 20, 30], y_min=0)
    assert ok["truncated"] is False and ok["issues"] == []


def test_detect_outliers_and_masking() -> None:
    res = mod.detect_outliers([10, 12, 11, 13, 12, 11, 500], labels=["a", "b", "c", "d", "e", "f", "spike"])
    assert res["outlier_count"] >= 1
    assert res["masking_risk"] is True
    assert any(o["label"] == "spike" for o in res["outliers"])

    flat = mod.detect_outliers([10, 11, 12, 11, 10])
    assert flat["masking_risk"] is False


def test_recommend_chart_type() -> None:
    r1 = mod.recommend_chart_type("part_to_whole", categories=4, has_negative=True)
    assert r1["recommended"] == "diverging_bar"
    r2 = mod.recommend_chart_type("comparison", categories=10)
    assert r2["recommended"] == "horizontal_bar"
    r3 = mod.recommend_chart_type("correlation")
    assert r3["recommended"] == "scatter"


def test_audit_chart_spec_full_and_clean() -> None:
    bad = mod.audit_chart_spec(
        "bar",
        values=[91, 94, 96, 99, 500],
        y_min=90,
        dual_axis=True,
        is_3d=True,
        bin_edges=[0, 5, 25],
    )
    assert bad["verdict"] == "block"
    codes = {i["code"] for i in bad["issues"]}
    assert "truncated_bar_baseline" in codes
    assert "dual_axis_distortion" in codes
    assert "perspective_3d_distortion" in codes
    assert "unequal_bin_widths" in codes
    assert "missing_units" in codes

    clean = mod.audit_chart_spec("bar", values=[10, 20, 30], y_min=0, units="USD", title="Revenue")
    assert clean["verdict"] == "pass" and clean["integrity_score"] == 100


def test_errors_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("check_pie_integrity", {"values": []})["ok"] is False
    assert mod.handle_tool("recommend_chart_type", {"intent": "magic"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"values": [95, 98, 99], "y_min": 94})
    assert mod.main(["--tool", "check_bar_baseline", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["truncated"] is True


def test_invalid_axis_range_and_non_finite() -> None:
    res = mod.audit_chart_spec("line", values=[1, 2, 3], y_min=10, y_max=5, units="s", title="T")
    assert res["verdict"] == "block"
    assert any(i["code"] == "invalid_axis_range" for i in res["issues"])
    assert mod.handle_tool("check_bar_baseline", {"values": [float("inf")]})["ok"] is False
