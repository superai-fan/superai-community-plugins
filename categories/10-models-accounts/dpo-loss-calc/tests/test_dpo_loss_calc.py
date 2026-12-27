"""Tests for superai-dpo-loss-calc."""

from __future__ import annotations

import json
import math
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-dpo-loss-calc"
    assert manifest["slug"] == "dpo-loss-calc"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/dpo-loss-calc"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_calc_dpo_loss_zero_margin_equals_ln2() -> None:
    res = handle_tool(
        "calc_dpo_loss",
        {"pi_chosen": -10.0, "pi_rejected": -12.0, "ref_chosen": -10.0, "ref_rejected": -12.0, "beta": 0.1},
    )
    assert res["ok"] is True
    assert res["result"]["reward_margin"] == 0.0
    assert abs(res["result"]["loss"] - math.log(2.0)) < 1e-4
    assert res["result"]["gradient_weight"] == 0.5


def test_calc_dpo_positive_margin_and_smoothing() -> None:
    raw = handle_tool(
        "calc_dpo_loss",
        {"pi_chosen": -8.0, "pi_rejected": -16.0, "ref_chosen": -10.0, "ref_rejected": -12.0, "beta": 0.2},
    )
    smooth = handle_tool(
        "calc_dpo_loss",
        {"pi_chosen": -8.0, "pi_rejected": -16.0, "ref_chosen": -10.0, "ref_rejected": -12.0, "beta": 0.2, "label_smoothing": 0.1},
    )
    assert raw["result"]["reward_accurate"] is True
    assert smooth["result"]["loss"] > raw["result"]["loss"]


def test_sweep_beta_detects_saturation() -> None:
    res = handle_tool(
        "sweep_beta",
        {"pi_chosen": -5.0, "pi_rejected": -20.0, "ref_chosen": -10.0, "ref_rejected": -10.0, "betas": [0.05, 0.2, 1.0]},
    )
    assert res["ok"] is True
    assert 1.0 in res["result"]["saturated_betas"]


def test_compare_objectives() -> None:
    res = handle_tool(
        "compare_objectives",
        {"pi_chosen": -10.0, "pi_rejected": -14.0, "ref_chosen": -11.0, "ref_rejected": -12.0, "chosen_len": 20, "rejected_len": 40},
    )
    assert res["ok"] is True
    objs = res["result"]["objectives"]
    assert set(objs.keys()) == {"dpo", "ipo", "simpo_lite"}
    assert objs["ipo"]["loss"] >= 0.0


def test_batch_eval_pairs_flags_noisy() -> None:
    pairs = [
        {"id": "good", "pi_chosen": -8, "pi_rejected": -15, "ref_chosen": -10, "ref_rejected": -12},
        {"id": "noisy", "pi_chosen": -18, "pi_rejected": -8, "ref_chosen": -10, "ref_rejected": -10},
    ]
    res = handle_tool("batch_eval_pairs", {"pairs": pairs, "beta": 0.1, "noisy_margin_threshold": -0.5})
    assert res["ok"] is True
    assert res["result"]["reward_accuracy"] == 0.5
    assert res["result"]["noisy_candidates"] == ["noisy"]


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("calc_dpo_loss", {"pi_chosen": -1, "pi_rejected": -1, "ref_chosen": -1, "ref_rejected": -1, "beta": 0})["ok"] is False
    assert handle_tool("calc_dpo_loss", {"pi_chosen": -1, "pi_rejected": -1, "ref_chosen": -1, "ref_rejected": -1, "label_smoothing": 0.6})["ok"] is False
    assert handle_tool("batch_eval_pairs", {"pairs": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "calc_dpo_loss", "--args", json.dumps({"pi_chosen": -9, "pi_rejected": -11, "ref_chosen": -10, "ref_rejected": -10})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["reward_accurate"] is True
    assert main(["--tool", "calc_dpo_loss", "--args", "{bad"]) == 1
