"""Tests for spaced-review-deck plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import spaced_review_deck as mod

SAMPLE_CARDS = [
    {
        "card_id": "c1",
        "deck": "memory",
        "front": "Explain BM25 saturation parameter k1",
        "tags": ["ir", "bm25"],
        "reps": 3,
        "lapses": 0,
        "interval_days": 25,
        "ease_factor": 2.6,
        "stability": 28.0,
        "last_review": "2026-12-01",
        "due_date": "2026-12-26",
    },
    {
        "card_id": "c2",
        "deck": "memory",
        "front": "Define Reciprocal Rank Fusion formula",
        "tags": ["ir", "rrf"],
        "reps": 2,
        "lapses": 1,
        "interval_days": 4,
        "ease_factor": 2.1,
        "stability": 3.0,
        "last_review": "2026-12-01",
        "due_date": "2026-12-05",
    },
    {
        "card_id": "c3",
        "deck": "systems",
        "front": "What is a circuit breaker half-open state?",
        "tags": ["resilience"],
        "reps": 1,
        "lapses": 0,
        "interval_days": 6,
        "ease_factor": 2.5,
        "stability": 6.0,
        "last_review": "2026-12-18",
        "due_date": "2026-12-24",
    },
    {
        "card_id": "c4",
        "deck": "systems",
        "front": "What is idempotency?",
        "tags": ["api"],
        "priority": 2.0,
    },
    {
        "card_id": "c5",
        "deck": "memory",
        "front": "Future scheduled card",
        "reps": 2,
        "interval_days": 10,
        "stability": 12.0,
        "last_review": "2026-12-19",
        "due_date": "2026-12-29",
    },
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-spaced-review-deck"
    assert manifest["slug"] == "spaced-review-deck"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"] == "https://superai.fan/plugins/spaced-review-deck"
    assert manifest["zero_trust_verified"] is True


def test_schedule_review_sm2_progression_and_lapse() -> None:
    new_card = {"card_id": "n1", "front": "Term"}
    r1 = mod.schedule_review(new_card, rating=4, algorithm="sm2", review_date="2026-12-01")
    assert r1["next_interval_days"] == 1
    assert r1["card"]["reps"] == 1

    r2 = mod.schedule_review(r1["card"], rating=5, algorithm="sm2", review_date="2026-12-02")
    assert r2["next_interval_days"] == 6
    assert r2["card"]["ease_factor"] > r1["card"]["ease_factor"]

    lapse = mod.schedule_review(r2["card"], rating=1, algorithm="sm2", review_date="2026-12-08")
    assert lapse["next_interval_days"] == 1
    assert lapse["card"]["lapses"] == 1
    assert lapse["card"]["reps"] == 0
    assert lapse["card"]["status"] == "relearning"


def test_schedule_review_fsrs_lite() -> None:
    card = {"card_id": "f1", "front": "Fact", "reps": 1, "interval_days": 3, "stability": 3.0, "difficulty": 5.0}
    good = mod.schedule_review(card, rating=3, algorithm="fsrs_lite", review_date="2026-12-10", target_retention=0.9)
    easy = mod.schedule_review(card, rating=4, algorithm="fsrs_lite", review_date="2026-12-10", target_retention=0.9)
    again = mod.schedule_review(card, rating=1, algorithm="fsrs_lite", review_date="2026-12-10", target_retention=0.9)

    assert easy["card"]["stability"] > good["card"]["stability"] > again["card"]["stability"]
    assert easy["next_interval_days"] >= good["next_interval_days"] >= 1
    assert again["next_interval_days"] == 1


def test_build_due_queue_budget_and_priority() -> None:
    res = mod.build_due_queue(SAMPLE_CARDS, as_of="2026-12-26", max_reviews=2, max_new=1)
    assert res["due_reviews_total"] == 3
    assert res["queued_reviews"] == 2
    assert res["deferred_reviews"] == 1
    assert res["queued_new"] == 1
    assert res["queue"][0]["card_id"] == "c2"
    assert res["queue"][0]["overdue_days"] == 21


def test_build_due_queue_deck_and_tag_filters() -> None:
    res = mod.build_due_queue(SAMPLE_CARDS, as_of="2026-12-26", deck="memory", tags=["rrf"])
    assert [q["card_id"] for q in res["queue"]] == ["c2"]


def test_forecast_load_backlog_and_peak() -> None:
    res = mod.forecast_load(SAMPLE_CARDS, days=7, start_date="2026-12-26", daily_budget=2)
    assert res["days"] == 7
    assert res["overdue_backlog"] == 2
    assert res["unscheduled_new"] == 1
    assert res["peak_day"] == "2026-12-26"
    assert res["peak_load"] == 3
    assert res["over_budget_days"] == 1


def test_deck_stats_mastery_and_risk() -> None:
    res = mod.deck_stats(SAMPLE_CARDS, as_of="2026-12-26", target_retention=0.9, risk_threshold=0.75)
    assert res["overall"]["total_cards"] == 5
    assert res["overall"]["mastery_ratio"] == 0.2
    assert res["overall"]["overdue_count"] == 2
    assert "memory" in res["decks"]
    assert "systems" in res["decks"]
    assert any(c["card_id"] == "c2" for c in res["overall"]["at_risk_cards"])


def test_compute_retrievability_curve() -> None:
    res = mod.compute_retrievability(stability=10.0, elapsed_days=10.0, target_retention=0.9, horizon_days=20)
    assert abs(res["current_retrievability"] - 0.9) < 0.005
    assert res["optimal_interval_days"] == 10
    assert res["curve"][0]["day"] == 0
    assert res["curve"][0]["retrievability"] == 1.0
    assert res["curve"][-1]["day"] == 20


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("schedule_review", {"card": {"card_id": "x"}, "rating": 9, "algorithm": "sm2"})["ok"] is False
    assert mod.handle_tool("schedule_review", {"card": {"card_id": "x"}, "rating": 5, "algorithm": "fsrs_lite"})["ok"] is False
    assert mod.handle_tool("compute_retrievability", {"stability": -1})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_retrievability", "--args", json.dumps({"stability": 12.0, "elapsed_days": 6.0})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["optimal_interval_days"] == 12
