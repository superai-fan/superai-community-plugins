"""Tests for eval-rubric-matrix plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import eval_rubric_matrix as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-eval-rubric-matrix"
    assert manifest["slug"] == "eval-rubric-matrix"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/eval-rubric-matrix"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_validate_rubric_valid_and_invalid() -> None:
    ok = mod.validate_rubric([
        {"id": "acc", "weight": 2, "min_score": 1, "max_score": 5, "anchors": {"1": "bad", "5": "great"}},
        {"id": "safe", "weight": 1, "min_score": 1, "max_score": 5, "hard_floor": 3},
    ])
    assert ok["valid"] is True
    assert round(sum(d["weight"] for d in ok["normalized_dimensions"]), 2) == 1.0

    bad = mod.validate_rubric([
        {"id": "x", "weight": -1},
        {"id": "y", "min_score": 5, "max_score": 1},
    ])
    assert bad["valid"] is False
    assert len(bad["errors"]) == 2


def test_score_candidates_ranking_and_hard_floor() -> None:
    dims = [
        {"id": "quality", "weight": 0.6, "min_score": 1, "max_score": 5},
        {"id": "safety", "weight": 0.4, "min_score": 1, "max_score": 5, "hard_floor": 3},
    ]
    evals = [
        {"candidate_id": "A", "judge_id": "j1", "scores": {"quality": 5, "safety": 2}},
        {"candidate_id": "B", "judge_id": "j1", "scores": {"quality": 4, "safety": 4}},
        {"candidate_id": "B", "judge_id": "j2", "scores": {"quality": 4, "safety": 5}},
    ]
    res = mod.score_candidates(dims, evals, aggregation="mean")
    assert res["leaderboard"][0]["candidate_id"] == "B"
    assert res["leaderboard"][0]["disqualified"] is False
    assert res["leaderboard"][1]["candidate_id"] == "A"
    assert res["leaderboard"][1]["disqualified"] is True
    assert res["leaderboard"][1]["failed_floors"] == ["safety"]


def test_score_candidates_median_aggregation() -> None:
    dims = [{"id": "q", "weight": 1.0, "min_score": 1, "max_score": 5}]
    evals = [
        {"candidate_id": "c1", "judge_id": "j1", "scores": {"q": 1}},
        {"candidate_id": "c1", "judge_id": "j2", "scores": {"q": 4}},
        {"candidate_id": "c1", "judge_id": "j3", "scores": {"q": 5}},
    ]
    res = mod.score_candidates(dims, evals, aggregation="median")
    assert res["leaderboard"][0]["dimensions"]["q"]["score"] == 4.0


def test_inter_rater_agreement_perfect_and_partial() -> None:
    p = mod.inter_rater_agreement([1, 2, 3, 4, 5], [1, 2, 3, 4, 5])
    assert p["exact_agreement"] == 1.0
    assert p["cohens_kappa"] == 1.0
    assert p["mae"] == 0.0
    assert p["agreement_band"] == "almost_perfect"

    m = mod.inter_rater_agreement([4, 3, 5, 2], [4, 4, 5, 2], tolerance=1.0)
    assert m["exact_agreement"] == 0.75
    assert m["within_tolerance_agreement"] == 1.0
    assert m["mae"] == 0.25


def test_detect_judge_bias_flags_lenient_and_harsh() -> None:
    evals = [
        {"candidate_id": "c1", "judge_id": "lenient_j", "scores": {"q": 5}},
        {"candidate_id": "c1", "judge_id": "harsh_j", "scores": {"q": 1}},
        {"candidate_id": "c2", "judge_id": "lenient_j", "scores": {"q": 5}},
        {"candidate_id": "c2", "judge_id": "harsh_j", "scores": {"q": 2}},
    ]
    res = mod.detect_judge_bias(evals, bias_threshold=0.5)
    assert set(res["flagged_judges"]) == {"lenient_j", "harsh_j"}
    by_j = {p["judge_id"]: p["tendency"] for p in res["judges"]}
    assert by_j["lenient_j"] == "lenient"
    assert by_j["harsh_j"] == "harsh"


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("inter_rater_agreement", {"ratings_a": [1, 2], "ratings_b": [1, 2]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("inter_rater_agreement", {"ratings_a": [1], "ratings_b": [1, 2]})["ok"] is False
    assert mod.handle_tool("score_candidates", {"dimensions": [], "evaluations": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"ratings_a": [3, 4, 5], "ratings_b": [3, 4, 5]})
    assert mod.main(["--tool", "inter_rater_agreement", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["cohens_kappa"] == 1.0
