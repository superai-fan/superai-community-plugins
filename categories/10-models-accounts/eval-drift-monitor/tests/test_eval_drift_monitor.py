"""Tests for eval-drift-monitor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import eval_drift_monitor as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-eval-drift-monitor"
    assert manifest["slug"] == "eval-drift-monitor"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/eval-drift-monitor"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_detect_drift_flags_drop_and_rollback() -> None:
    series = [0.91, 0.90, 0.92, 0.89, 0.90, 0.72, 0.70, 0.68, 0.69]
    res = mod.detect_drift(series, baseline_count=5, direction="drop", window=3)
    assert res["verdict"] == "rollback"
    assert res["signals_triggered"] >= 2
    assert res["cusum"]["drop_alarm_index"] is not None


def test_detect_drift_stable_series() -> None:
    series = [0.85, 0.86, 0.84, 0.85, 0.86, 0.85, 0.84, 0.85]
    res = mod.detect_drift(series, baseline_count=4, direction="drop", window=3)
    assert res["verdict"] == "stable"
    assert res["signals_triggered"] == 0


def test_cusum_test_detects_rise() -> None:
    series = [0.50, 0.51, 0.49, 0.50, 0.80, 0.82, 0.85]
    res = mod.cusum_test(series, baseline_count=4, slack_k=0.5, threshold_h=3.0)
    assert res["rise_alarm_index"] is not None
    assert res["drop_alarm_index"] is None


def test_page_hinkley_test_gradual_drop() -> None:
    series = [0.95, 0.94, 0.92, 0.88, 0.84, 0.78, 0.72, 0.68]
    res = mod.page_hinkley_test(series, delta=0.005, threshold=0.15, direction="drop")
    assert res["drift_detected"] is True
    assert res["alarm_index"] is not None


def test_slice_regression_audit() -> None:
    base = [
        {"score": 0.90, "tags": ["math"]},
        {"score": 0.88, "tags": ["math"]},
        {"score": 0.85, "tags": ["coding"]},
    ]
    cand = [
        {"score": 0.70, "tags": ["math"]},
        {"score": 0.72, "tags": ["math"]},
        {"score": 0.84, "tags": ["coding"]},
    ]
    rep = mod.slice_regression_audit(base, cand, drop_warn=0.03, drop_rollback=0.08)
    assert rep["verdict"] == "rollback"
    assert rep["rollback_slices"] == ["math"]


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("cusum_test", {"scores": [0.9, 0.9, 0.9, 0.89]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("detect_drift", {"scores": [0.9, 0.8]})["ok"] is False
    assert mod.handle_tool("page_hinkley_test", {"scores": [1, 2, 3], "direction": "sideways"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"scores": [0.9, 0.9, 0.9, 0.9, 0.6, 0.6, 0.6], "baseline_count": 4})
    assert mod.main(["--tool", "detect_drift", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["verdict"] == "rollback"
