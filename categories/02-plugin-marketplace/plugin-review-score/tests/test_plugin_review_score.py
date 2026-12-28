"""Tests for plugin-review-score plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_review_score as mod


def _self_manifest() -> dict:
    return json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))


def test_manifest_metadata_and_quality() -> None:
    m = _self_manifest()
    res = mod.score_manifest_quality(m)
    assert res["score"] == 100
    assert res["blockers"] == []
    assert m["id"] == mod.PLUGIN_ID == "superai-plugin-review-score"


def test_score_manifest_quality_penalizes_issues() -> None:
    res = mod.score_manifest_quality({"id": "bad", "license": "GPL", "intent_tags": ["only-en"]})
    assert res["score"] < 50
    assert len(res["blockers"]) >= 1


def test_score_docs_and_spec_self_and_weak() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    ok = mod.score_docs_and_spec(True, readme, mod.TOOL_SPEC)
    assert ok["score"] == 100
    assert ok["blockers"] == []

    weak = mod.score_docs_and_spec(False, "tiny", [{"name": "only"}])
    assert weak["score"] < 50
    assert "Missing LICENSE file" in weak["blockers"]


def test_score_safety_and_tests() -> None:
    clean = mod.score_safety_and_tests(0, 10, 10, 320, yellow_findings=1)
    assert clean["score"] == 100.0
    assert clean["blockers"] == []

    blocked = mod.score_safety_and_tests(1, 5, 8, 150, yellow_findings=0)
    assert blocked["safety_score"] == 0
    assert len(blocked["blockers"]) == 3


def test_evaluate_submission_approve_and_hold() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    sub_ok = {
        "manifest": _self_manifest(),
        "has_license": True,
        "readme": readme,
        "tool_spec": mod.TOOL_SPEC,
        "red_findings": 0,
        "yellow_findings": 1,
        "tests_passed": 8,
        "tests_total": 8,
        "effective_loc": 280,
    }
    ok = mod.evaluate_submission(sub_ok)
    assert ok["verdict"] == "approve"
    assert ok["grade"] == "A"

    sub_hold = dict(sub_ok, red_findings=1)
    hold = mod.evaluate_submission(sub_hold)
    assert hold["verdict"] == "hold"


def test_batch_triage_submissions() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    good = {
        "manifest": _self_manifest(),
        "has_license": True,
        "readme": readme,
        "tool_spec": mod.TOOL_SPEC,
        "red_findings": 0,
        "tests_passed": 8,
        "tests_total": 8,
        "effective_loc": 300,
    }
    bad = dict(good, red_findings=2)
    res = mod.batch_triage_submissions([bad, good])
    assert res["total"] == 2
    assert res["summary"]["approve"] == 1
    assert res["summary"]["hold"] == 1
    assert res["submissions"][0]["verdict"] == "approve"


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("score_safety_and_tests", {"red_findings": 0, "tests_passed": 8, "tests_total": 8, "effective_loc": 250})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "score_safety_and_tests"

    assert mod.handle_tool("score_safety_and_tests", {"red_findings": -1, "tests_passed": 1, "tests_total": 1, "effective_loc": 1})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "score_safety_and_tests", "--args", json.dumps({"red_findings": 0, "tests_passed": 8, "tests_total": 8, "effective_loc": 300})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["score"] == 100.0

    assert mod.main(["--tool", "score_safety_and_tests", "--args", "{bad"]) == 2
