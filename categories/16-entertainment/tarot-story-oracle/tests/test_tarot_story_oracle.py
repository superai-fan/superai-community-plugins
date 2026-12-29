"""Unit tests for tarot-story-oracle plugin."""

from __future__ import annotations

import pytest

from src.tarot_story_oracle import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_character_arc,
    combine_tropes,
    draw_story_spread,
    handle_tool_call,
    list_archetype_deck,
)


def test_draw_three_card_spread_is_deterministic() -> None:
    s1 = draw_story_spread(spread="three_card", genre="sci-fi", seed=42, prompt_context="relay station")
    s2 = draw_story_spread(spread="three_card", genre="sci-fi", seed=42, prompt_context="relay station")
    assert s1 == s2
    assert s1["purpose"] == "fiction_creative_writing_only"
    assert len(s1["cards"]) == 3
    ids = [c["card_id"] for c in s1["cards"]]
    assert len(set(ids)) == 3


def test_draw_hero_journey_and_conflict_web_spreads() -> None:
    hj = draw_story_spread(spread="hero_journey", genre="fantasy", seed="quest-1", allow_inverted=False)
    assert len(hj["cards"]) == 6
    assert all(c["orientation"] == "aspect" for c in hj["cards"])
    assert hj["cards"][0]["slot"] == "ordinary_world"

    cw = draw_story_spread(spread="conflict_web", genre="wuxia", seed=17)
    assert len(cw["cards"]) == 4
    assert cw["cards"][-1]["slot"] == "third_party_pivot"


def test_different_seeds_yield_distinct_spreads() -> None:
    a = draw_story_spread(spread="five_card", genre="mystery", seed=1)
    b = draw_story_spread(spread="five_card", genre="mystery", seed=2)
    assert [c["card_id"] for c in a["cards"]] != [c["card_id"] for c in b["cards"]]


def test_combine_tropes_builds_unique_pairs() -> None:
    res = combine_tropes(genre="cyberpunk", count=3, seed=88)
    assert res["count"] == 3
    for idea in res["ideas"]:
        assert len(idea["tropes"]) == 2
        assert idea["tropes"][0] != idea["tropes"][1]
        assert len(idea["logline"]) > 30


def test_build_character_arc_has_five_beats() -> None:
    arc = build_character_arc(character_name="Mei", genre="wuxia", seed=2026)
    assert arc["character_name"] == "Mei"
    assert len(arc["beats"]) == 5
    stages = [b["stage"] for b in arc["beats"]]
    assert stages == ["setup", "catalyst", "midpoint_shift", "dark_night", "climax_choice"]
    assert arc["core_flaw"]
    assert arc["growth_lesson"]


def test_list_archetype_deck_and_filter() -> None:
    full = list_archetype_deck()
    assert full["total_in_deck"] == 22
    assert full["matched"] == 22

    filtered = list_archetype_deck(theme="secret")
    assert filtered["matched"] >= 1
    assert any(c["name_en"] == "The Archivist" for c in filtered["cards"])


def test_handle_tool_call_dispatch() -> None:
    assert PLUGIN_ID == "superai-tarot-story-oracle"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("draw_story_spread", {"spread": "three_card", "seed": 5})
    assert len(out["cards"]) == 3
    out2 = handle_tool_call("list_archetype_deck", {"theme": "truth"})
    assert out2["matched"] >= 1


def test_validation_errors_on_bad_inputs() -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported spread"):
        draw_story_spread(spread="celtic_ten")
    with pytest.raises(ValueError, match="Unsupported genre"):
        combine_tropes(genre="western")
    with pytest.raises(ValueError, match="between 1 and 6"):
        combine_tropes(count=10)
