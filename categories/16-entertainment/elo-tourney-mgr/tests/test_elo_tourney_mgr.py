"""Unit tests for elo-tourney-mgr plugin."""

from __future__ import annotations

import pytest

from src.elo_tourney_mgr import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_standings,
    generate_round_robin,
    generate_swiss_pairings,
    handle_tool_call,
    update_elo_ratings,
)


def test_round_robin_even_and_double() -> None:
    players = ["A", "B", "C", "D"]
    rr = generate_round_robin(players)
    assert rr["round_count"] == 3
    assert rr["total_matches"] == 6
    pairs = {frozenset((m["home"], m["away"])) for r in rr["rounds"] for m in r["pairings"]}
    assert len(pairs) == 6

    drr = generate_round_robin(players, double_round=True)
    assert drr["round_count"] == 6
    assert drr["total_matches"] == 12


def test_round_robin_odd_handles_byes() -> None:
    rr = generate_round_robin(["A", "B", "C", "D", "E"])
    assert rr["round_count"] == 5
    assert rr["total_matches"] == 10
    all_byes = [b for r in rr["rounds"] for b in r["byes"]]
    assert sorted(all_byes) == ["A", "B", "C", "D", "E"]


def test_swiss_pairings_avoids_rematches() -> None:
    players = ["P1", "P2", "P3", "P4", "P5", "P6"]
    r1 = generate_swiss_pairings(players, round_number=1)
    assert len(r1["pairings"]) == 3
    matches = [{"a": p["a"], "b": p["b"], "score_a": 1.0} for p in r1["pairings"]]
    r2 = generate_swiss_pairings(players, matches=matches, round_number=2)
    assert r2["rematch_required"] is False
    assert all(not p["is_rematch"] for p in r2["pairings"])


def test_swiss_odd_player_assigns_bye_fairly() -> None:
    players = ["A", "B", "C", "D", "E"]
    r1 = generate_swiss_pairings(players, matches=[])
    assert r1["bye"] in players
    hist = [{"a": p["a"], "b": p["b"], "score_a": 1.0} for p in r1["pairings"]]
    hist.append({"a": r1["bye"], "bye": True})
    r2 = generate_swiss_pairings(players, matches=hist)
    assert r2["bye"] != r1["bye"]


def test_compute_standings_with_buchholz_and_sb() -> None:
    players = ["Alice", "Bob", "Carol", "Dave"]
    matches = [
        {"a": "Alice", "b": "Bob", "score_a": 1.0},
        {"a": "Carol", "b": "Dave", "score_a": 1.0},
        {"a": "Alice", "b": "Carol", "score_a": 1.0},
        {"a": "Bob", "b": "Dave", "score_a": 0.5},
    ]
    res = compute_standings(players, matches)
    top = res["standings"][0]
    assert top["player"] == "Alice"
    assert top["points"] == 2.0
    assert top["buchholz"] == 1.5
    assert top["sonneborn_berger"] == 1.5
    assert res["standings"][-1]["player"] == "Dave"


def test_update_elo_ratings_and_upset_detection() -> None:
    ratings = {"Master": 1800, "Rookie": 1400}
    matches = [{"a": "Rookie", "b": "Master", "score_a": 1.0}]
    res = update_elo_ratings(ratings, matches, k_factor=32)
    assert res["updated_ratings"]["Rookie"] > 1428
    assert res["updated_ratings"]["Master"] < 1772
    assert len(res["upsets"]) == 1
    assert res["leaderboard"][0]["player"] == "Master"


def test_elo_draw_and_default_rating() -> None:
    res = update_elo_ratings({"Alice": 1500}, [{"a": "Alice", "b": "Newcomer", "score_a": 0.5}])
    assert res["updated_ratings"]["Alice"] == 1500.0
    assert res["updated_ratings"]["Newcomer"] == 1500.0
    assert res["upsets"] == []


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-elo-tourney-mgr"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("generate_round_robin", {"players": ["X", "Y"]})
    assert out["total_matches"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad", {})
    with pytest.raises(ValueError, match="At least 2"):
        generate_round_robin(["Solo"])
    with pytest.raises(ValueError, match="unique"):
        generate_round_robin(["A", "A"])
    with pytest.raises(ValueError, match="score_a"):
        update_elo_ratings({"A": 1500, "B": 1500}, [{"a": "A", "b": "B", "score_a": 2.0}])
