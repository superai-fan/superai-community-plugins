"""Tests for superai-eval-kappa-stats."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-eval-kappa-stats"
    assert manifest["slug"] == "eval-kappa-stats"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/eval-kappa-stats"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_cohen_kappa_perfect_and_weighted() -> None:
    perfect = handle_tool("compute_cohen_kappa", {"rater_one": ["a", "b", "a", "b"], "rater_two": ["a", "b", "a", "b"]})
    assert perfect["ok"] is True
    assert perfect["result"]["kappa"] == 1.0
    assert perfect["result"]["interpretation"] == "almost_perfect"

    r1 = [1, 2, 3, 4, 5, 1, 2, 3]
    r2 = [1, 2, 3, 4, 4, 2, 2, 3]
    unw = handle_tool("compute_cohen_kappa", {"rater_one": r1, "rater_two": r2, "weighting": "unweighted"})
    quad = handle_tool("compute_cohen_kappa", {"rater_one": r1, "rater_two": r2, "weighting": "quadratic"})
    assert unw["ok"] is True and quad["ok"] is True
    assert quad["result"]["kappa"] > unw["result"]["kappa"]


def test_fleiss_kappa_high_agreement() -> None:
    ratings = [
        ["pass", "pass", "pass", "pass"],
        ["fail", "fail", "fail", "fail"],
        ["pass", "pass", "pass", "fail"],
        ["fail", "fail", "fail", "fail"],
        ["pass", "pass", "pass", "pass"],
    ]
    res = handle_tool("compute_fleiss_kappa", {"ratings": ratings})
    assert res["ok"] is True
    assert res["result"]["kappa"] > 0.75
    assert res["result"]["n_raters"] == 4


def test_krippendorff_alpha_with_missing() -> None:
    ratings = [
        [1, 1, 1, None],
        [2, 2, None, 2],
        [3, 3, 3, 3],
        [1, 2, None, 1],
    ]
    res = handle_tool("compute_krippendorff_alpha", {"ratings": ratings})
    assert res["ok"] is True
    assert res["result"]["missing_slots"] == 3
    assert res["result"]["alpha"] > 0.5


def test_audit_agreement_suite_spearman_and_queue() -> None:
    ratings = [
        [5, 5, 5],
        [4, 4, 4],
        [1, 2, 5],
        [2, 2, 3],
    ]
    res = handle_tool(
        "audit_agreement_suite",
        {"ratings": ratings, "item_ids": ["q1", "q2", "q3", "q4"], "agreement_threshold": 0.7},
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["fleiss_kappa"] is not None
    assert body["spearman_first_pair"] is not None
    assert body["adjudication_count"] == 2
    assert body["adjudication_queue"][0]["item_id"] == "q3"
    assert body["adjudication_queue"][0]["needs_tiebreak"] is True


def test_single_label_degenerate_case() -> None:
    res = handle_tool("compute_cohen_kappa", {"rater_one": ["x", "x"], "rater_two": ["x", "x"]})
    assert res["ok"] is True
    assert res["result"]["kappa"] == 1.0


def test_error_handling() -> None:
    assert handle_tool("bad_tool", {})["ok"] is False
    assert handle_tool("compute_cohen_kappa", {"rater_one": [1, 2], "rater_two": [1]})["ok"] is False
    assert handle_tool("compute_cohen_kappa", {"rater_one": ["a", "b"], "rater_two": ["b", "a"], "weighting": "linear"})["ok"] is False
    assert handle_tool("compute_fleiss_kappa", {"ratings": [["a", "b"], ["a", None]]})["ok"] is False
    assert handle_tool("compute_krippendorff_alpha", {"ratings": [["a"]]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "compute_cohen_kappa", "--args", json.dumps({"rater_one": [1, 2], "rater_two": [1, 2]})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["kappa"] == 1.0
    assert main(["--tool", "compute_cohen_kappa", "--args", "{bad"]) == 1
