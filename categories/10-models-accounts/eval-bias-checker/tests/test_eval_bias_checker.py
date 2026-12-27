"""Tests for superai-eval-bias-checker."""

from __future__ import annotations

import json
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
    assert manifest["id"] == PLUGIN_ID == "superai-eval-bias-checker"
    assert manifest["slug"] == "eval-bias-checker"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/eval-bias-checker"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_check_position_bias_clean_and_biased() -> None:
    clean = handle_tool(
        "check_position_bias",
        {"pairs": [{"forward": "first", "reversed": "second"}, {"forward": "second", "reversed": "first"}]},
    )
    assert clean["ok"] is True
    assert clean["result"]["flip_rate"] == 0.0
    assert clean["result"]["flagged"] is False

    biased = handle_tool(
        "check_position_bias",
        {"pairs": [{"forward": "first", "reversed": "first"}, {"forward": "first", "reversed": "first"}]},
    )
    assert biased["ok"] is True
    assert biased["result"]["flip_rate"] == 1.0
    assert biased["result"]["favored_slot"] == "first"
    assert biased["result"]["flagged"] is True


def test_check_length_bias_detects_verbosity() -> None:
    items = [
        {"first_len": 500, "second_len": 120, "winner": "first"},
        {"first_len": 80, "second_len": 400, "winner": "second"},
        {"first_len": 600, "second_len": 200, "winner": "first"},
        {"first_len": 100, "second_len": 450, "winner": "second"},
    ]
    res = handle_tool("check_length_bias", {"items": items})
    assert res["ok"] is True
    assert res["result"]["longer_win_rate"] == 1.0
    assert res["result"]["length_score_corr"] > 0.9
    assert res["result"]["flagged"] is True


def test_check_self_preference() -> None:
    records = [
        {"candidate_family": "model_x", "score": 0.92},
        {"candidate_family": "model_x", "score": 0.88},
        {"candidate_family": "model_y", "score": 0.65},
        {"candidate_family": "model_z", "score": 0.70},
    ]
    res = handle_tool("check_self_preference", {"judge_family": "model_x", "records": records})
    assert res["ok"] is True
    assert res["result"]["self_preference_delta"] > 0.2
    assert res["result"]["flagged"] is True


def test_audit_eval_bias_suite_combined() -> None:
    res = handle_tool(
        "audit_eval_bias_suite",
        {
            "position_pairs": [{"forward": "first", "reversed": "second"}],
            "refusal_records": [
                {"cohort": "general", "refused": False},
                {"cohort": "general", "refused": False},
                {"cohort": "edge", "refused": True},
                {"cohort": "edge", "refused": False},
            ],
            "calibration_records": [
                {"confidence": 0.95, "correct": False},
                {"confidence": 0.95, "correct": False},
                {"confidence": 0.90, "correct": True},
            ],
        },
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["overall_status"] == "review_required"
    assert "refusal_skew" in body["flagged_checks"]
    assert "calibration" in body["flagged_checks"]
    assert "position_bias" not in body["flagged_checks"]


def test_tie_pairs_consistent() -> None:
    res = handle_tool("check_position_bias", {"pairs": [{"forward": "tie", "reversed": "tie"}]})
    assert res["ok"] is True
    assert res["result"]["consistency_rate"] == 1.0
    assert res["result"]["flagged"] is False


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("check_position_bias", {"pairs": []})["ok"] is False
    assert handle_tool("check_position_bias", {"pairs": [{"forward": "invalid", "reversed": "first"}]})["ok"] is False
    assert handle_tool("check_self_preference", {"judge_family": "x", "records": [{"candidate_family": "x", "score": 1}]})["ok"] is False
    assert handle_tool("audit_eval_bias_suite", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(
        [
            "--tool", "check_position_bias",
            "--args", json.dumps({"pairs": [{"forward": "first", "reversed": "second"}]}),
        ]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["consistency_rate"] == 1.0
    assert main(["--tool", "check_position_bias", "--args", "{bad"]) == 1
