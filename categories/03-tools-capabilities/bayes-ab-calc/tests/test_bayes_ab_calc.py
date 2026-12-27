"""Tests for bayes-ab-calc plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import bayes_ab_calc as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-bayes-ab-calc"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_beta_binomial_ab_strong_winner() -> None:
    res = mod.beta_binomial_ab(50, 1000, 90, 1000)
    assert res["prob_treatment_beats_control"] > 0.99
    assert res["expected_loss_choosing_treatment"] < 0.001
    assert res["decision"] == "ship_treatment"


def test_beta_binomial_ab_tie_continues() -> None:
    res = mod.beta_binomial_ab(50, 1000, 52, 1000)
    assert 0.3 < res["prob_treatment_beats_control"] < 0.7
    assert res["decision"] == "continue_test"


def test_chi_square_test_2x2() -> None:
    res = mod.chi_square_test([[50, 950], [100, 900]])
    assert res["degrees_of_freedom"] == 1
    assert res["significant"] is True
    assert res["p_value"] < 0.001


def test_frequentist_prop_ab() -> None:
    res = mod.frequentist_prop_ab(100, 2000, 145, 2000)
    assert res["significant"] is True
    assert res["achieved_power"] > 0.75


def test_mde_curve_decreases_with_n() -> None:
    res = mod.mde_curve(0.05, [1000, 5000, 20000])
    mdes = [p["relative_mde"] for p in res["curve"]]
    assert mdes[0] > mdes[1] > mdes[2]


def test_posterior_summary_and_errors() -> None:
    s = mod.posterior_summary(10, 10, threshold=0.5)
    assert abs(s["mean"] - 0.5) < 1e-6
    assert abs(s["prob_above_threshold"] - 0.5) < 1e-4

    assert mod.handle_tool("chi_square_test", {"table": [[1]]})["ok"] is False
    assert mod.handle_tool("beta_binomial_ab", {"control_conv": 10, "control_total": 5, "treat_conv": 1, "treat_total": 5})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"alpha": 2, "beta": 2})
    assert mod.main(["--tool", "posterior_summary", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["mean"] == 0.5
