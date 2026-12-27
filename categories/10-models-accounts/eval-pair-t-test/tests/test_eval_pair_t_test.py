"""Tests for eval-pair-t-test plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import eval_pair_t_test as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-eval-pair-t-test"
    assert manifest["slug"] == "eval-pair-t-test"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/eval-pair-t-test"
    assert manifest["zero_trust_verified"] is True
    tags_low = [t.lower() for t in manifest["intent_tags"]]
    assert 6 <= len(tags_low) <= 10 and len(tags_low) == len(set(tags_low))


def test_paired_t_test_detects_clear_win() -> None:
    a = [0.50, 0.52, 0.48, 0.51, 0.49, 0.53, 0.47, 0.50]
    b = [0.80, 0.82, 0.78, 0.81, 0.79, 0.83, 0.77, 0.80]
    res = mod.paired_t_test(a, b, alpha=0.05, bootstrap_samples=200, seed=7)
    assert res["verdict"] == "b_wins"
    assert res["significant"] is True
    assert res["effect_size"] == "large"
    assert res["bootstrap_ci"][0] > 0


def test_paired_t_test_identical_tie() -> None:
    a = [0.7, 0.8, 0.6, 0.9]
    res = mod.paired_t_test(a, a)
    assert res["verdict"] == "no_significant_diff"
    assert res["p_value"] == 1.0


def test_mcnemar_test_exact() -> None:
    pass_a = [True, False, False, False, False, False, False, False]
    pass_b = [True, True, True, True, True, True, True, False]
    res = mod.mcnemar_test(pass_a, pass_b)
    assert res["b_only_pass"] == 6
    assert res["a_only_pass"] == 0
    assert res["significant"] is True
    assert res["verdict"] == "b_wins"


def test_paired_bootstrap_ci_reproducible() -> None:
    c1 = mod.paired_bootstrap_ci([1, 2, 3, 4], [2, 3, 4, 5], seed=11, bootstrap_samples=150)
    c2 = mod.paired_bootstrap_ci([1, 2, 3, 4], [2, 3, 4, 5], seed=11, bootstrap_samples=150)
    assert c1 == c2
    assert c1["excludes_zero"] is True


def test_compare_model_suite_bonferroni() -> None:
    models = {
        "m1": [0.4, 0.41, 0.39, 0.42, 0.40, 0.38],
        "m2": [0.6, 0.61, 0.59, 0.62, 0.60, 0.58],
        "m3": [0.85, 0.86, 0.84, 0.87, 0.85, 0.83],
    }
    res = mod.compare_model_suite(models, alpha=0.05, bootstrap_samples=100)
    assert res["pair_count"] == 3
    assert res["ranking"][0]["model"] == "m3"
    assert res["ranking"][0]["significant_wins"] == 2


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("mcnemar_test", {"pass_a": [True, False], "pass_b": [True, True]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("paired_t_test", {"scores_a": [1], "scores_b": [2]})["ok"] is False
    assert mod.handle_tool("mcnemar_test", {"pass_a": [True], "pass_b": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"pass_a": [0, 0, 0, 0, 0, 0], "pass_b": [1, 1, 1, 1, 1, 1]})
    assert mod.main(["--tool", "mcnemar_test", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["verdict"] == "b_wins"
