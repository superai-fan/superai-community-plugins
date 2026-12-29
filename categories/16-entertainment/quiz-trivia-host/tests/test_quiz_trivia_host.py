"""Tests for quiz-trivia-host plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import quiz_trivia_host as mod  # noqa: E402


def test_create_session_masks_answers_and_is_seeded() -> None:
    a = mod.create_quiz_session(limit=4, seed=10)
    b = mod.create_quiz_session(limit=4, seed=10)
    assert [q["id"] for q in a["questions"]] == [q["id"] for q in b["questions"]]
    for q in a["questions"]:
        assert "answer_index" not in q
        assert "hints" not in q


def test_filter_by_category_and_difficulty() -> None:
    res = mod.create_quiz_session(category="science", difficulty="easy", limit=5)
    assert res["total_questions"] == 1
    assert res["questions"][0]["id"] == "sci-01"


def test_hint_progression_and_penalty() -> None:
    created = mod.create_quiz_session(category="science", difficulty="easy", limit=1)
    qid = created["questions"][0]["id"]
    h1 = mod.get_hint(created["session"], qid)
    assert h1["level"] == 1 and h1["remaining"] == 1
    h2 = mod.get_hint(h1["session"], qid)
    assert h2["level"] == 2 and h2["remaining"] == 0
    sub = mod.submit_answer(h2["session"], qid, "Mars")
    assert sub["correct"] is True
    assert sub["points_earned"] == 50  # 100 base - 2*25 hints


def test_streak_scoring_and_summary() -> None:
    created = mod.create_quiz_session(difficulty="easy", limit=2, seed=1)
    sess = created["session"]
    for q in sess["bank"]:
        res = mod.submit_answer(sess, q["id"], q["answer_index"])
        sess = res["session"]
    summary = mod.summarize_quiz(sess)
    assert summary["accuracy_pct"] == 100.0
    assert summary["best_streak"] == 2
    assert summary["rank"] == "Grandmaster"
    assert summary["score"] == 225  # 100 + (100 + 25 streak)


def test_missed_question_review_and_errors() -> None:
    created = mod.create_quiz_session(category="tech", difficulty="easy", limit=1)
    qid = created["questions"][0]["id"]
    sub = mod.submit_answer(created["session"], qid, 0)
    assert sub["correct"] is False
    summary = mod.summarize_quiz(sub["session"])
    assert len(summary["missed_review"]) == 1
    dup = mod.handle_tool("submit_answer", {"session": sub["session"], "question_id": qid, "answer": 1})
    assert dup["ok"] is False
    empty_filter = mod.handle_tool("create_quiz_session", {"category": "mythology"})
    assert empty_filter["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listing = json.loads(capsys.readouterr().out)
    assert listing["plugin_id"] == "superai-quiz-trivia-host"
    assert len(listing["tools"]) == 4

    assert mod.main(["--tool", "create_quiz_session", "--args", '{"limit":2,"seed":5}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["total_questions"] == 2


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-quiz-trivia-host"
    assert manifest["category"] == "娱乐"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14
