"""Unit tests for bracket-seeding plugin."""

from __future__ import annotations

import pytest

from src.bracket_seeding import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_group_fairness,
    draw_league_groups,
    handle_tool_call,
    project_playoff_bracket,
    resolve_group_tiebreaks,
)


def _sample_teams() -> list[dict]:
    return [
        {"name": "Alpha", "rating": 1900, "region": "NA"},
        {"name": "Bravo", "rating": 1850, "region": "EU"},
        {"name": "Charlie", "rating": 1800, "region": "APAC"},
        {"name": "Delta", "rating": 1750, "region": "CN"},
        {"name": "Echo", "rating": 1700, "region": "NA"},
        {"name": "Foxtrot", "rating": 1650, "region": "EU"},
        {"name": "Golf", "rating": 1600, "region": "APAC"},
        {"name": "Hotel", "rating": 1550, "region": "CN"},
    ]


def test_snake_group_draw_balances_ratings() -> None:
    res = draw_league_groups(_sample_teams(), group_count=2, method="snake")
    assert res["group_count"] == 2
    assert len(res["groups"]["Group A"]) == 4
    assert len(res["groups"]["Group B"]) == 4
    assert res["fairness"]["mean_rating_spread"] <= 50.0


def test_pot_random_draw_minimizes_region_clashes() -> None:
    res = draw_league_groups(_sample_teams(), group_count=2, method="pot_random", seed=12)
    assert res["fairness"]["total_region_clashes"] == 0
    assert res["fairness"]["region_clean"] is True


def test_resolve_group_tiebreaks_head_to_head() -> None:
    teams = ["A", "B", "C"]
    matches = [
        {"a": "A", "b": "B", "score_a": 2, "score_b": 1},
        {"a": "A", "b": "C", "score_a": 0, "score_b": 2},
        {"a": "B", "b": "C", "score_a": 2, "score_b": 0},
    ]
    res = resolve_group_tiebreaks(teams, matches)
    assert res["standings"][0]["team"] == "B"  # B has map_diff +1, C +0, A -1
    assert res["standings"][-1]["team"] == "A"
    assert res["needs_tiebreaker_match"] is False


def test_resolve_flags_deadlocked_tie() -> None:
    teams = ["X", "Y", "Z"]
    matches = [
        {"a": "X", "b": "Y", "score_a": 1, "score_b": 0},
        {"a": "Y", "b": "Z", "score_a": 1, "score_b": 0},
        {"a": "Z", "b": "X", "score_a": 1, "score_b": 0},
    ]
    res = resolve_group_tiebreaks(teams, matches)
    assert res["needs_tiebreaker_match"] is True
    assert len(res["unresolved_ties"]) == 1


def test_project_playoff_bracket_power_of_two() -> None:
    b = project_playoff_bracket(["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"])
    assert b["bracket_size"] == 8
    assert b["bye_count"] == 0
    assert b["round_count"] == 3
    r1 = b["rounds"][0]["matches"]
    assert r1[0]["team_a"] == "S1" and r1[0]["team_b"] == "S8"
    assert b["rounds"][-1]["name"] == "Grand Final"


def test_project_playoff_bracket_with_byes() -> None:
    b = project_playoff_bracket(["S1", "S2", "S3", "S4", "S5", "S6"])
    assert b["bracket_size"] == 8
    assert b["bye_count"] == 2
    byes = [m for m in b["rounds"][0]["matches"] if m["is_bye"]]
    assert len(byes) == 2
    advancers = {m["advances"] for m in byes}
    assert advancers == {"S1", "S2"}


def test_audit_group_fairness_detects_clash() -> None:
    fair = audit_group_fairness({"Group A": [{"name": "A1", "rating": 1500, "region": "NA"}, {"name": "A2", "rating": 1500, "region": "NA"}]})
    assert fair["total_region_clashes"] == 1
    assert fair["region_clean"] is False


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-bracket-seeding"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("project_playoff_bracket", {"seeds": ["A", "B", "C", "D"]})
    assert out["round_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="At least 2"):
        project_playoff_bracket(["OnlyOne"])
    with pytest.raises(ValueError, match="unique"):
        draw_league_groups([{"name": "Dup"}, {"name": "Dup"}], group_count=2)
