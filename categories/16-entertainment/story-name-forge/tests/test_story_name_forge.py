"""Unit tests for story-name-forge."""

import pytest

from src.story_name_forge import (
    PLUGIN_ID,
    TOOL_SPEC,
    forge_world_roster,
    generate_names,
    handle_tool_call,
    list_cultures,
    score_pronounceability,
)


def test_plugin_metadata_and_cultures() -> None:
    assert PLUGIN_ID == "superai-story-name-forge"
    assert {t["name"] for t in TOOL_SPEC} == {
        "list_cultures",
        "generate_names",
        "score_pronounceability",
        "forge_world_roster",
    }
    cults = list_cultures()
    assert cults["culture_count"] == 6
    assert {c["name"] for c in cults["cultures"]} >= {"elven", "nordic", "desert", "starfarer"}


def test_generate_names_deterministic_and_unique() -> None:
    g1 = generate_names(culture="elven", count=10, seed=42)
    g2 = generate_names(culture="elven", count=10, seed=42)
    assert g1 == g2
    assert g1["generated_count"] == 10
    assert len(set(g1["names"])) == 10


def test_generate_names_with_epithets() -> None:
    res = generate_names(culture="nordic", count=6, include_epithet=True, seed=11)
    assert res["generated_count"] == 6
    assert all(" " in name for name in res["names"])


def test_generate_names_length_bounds() -> None:
    res = generate_names(culture="coastal", count=8, min_length=5, max_length=9, seed=7)
    assert all(5 <= len(n) <= 9 for n in res["names"])


def test_score_pronounceability_smooth_vs_awkward() -> None:
    res = score_pronounceability(["Lirael", "Valen", "Krzptvx", "Lirail"], collision_distance=2)
    by_name = {r["name"]: r for r in res["results"]}
    assert by_name["Lirael"]["rating"] == "smooth"
    assert by_name["Krzptvx"]["rating"] == "awkward"
    assert res["collision_count"] >= 1
    assert any(c["a"] == "Lirael" and c["b"] == "Lirail" for c in res["collisions"])


def test_forge_world_roster_complete_and_reproducible() -> None:
    r1 = forge_world_roster(culture="desert", characters=4, places=3, factions=2, artifacts=2, seed=99)
    r2 = forge_world_roster(culture="desert", characters=4, places=3, factions=2, artifacts=2, seed=99)
    assert r1 == r2
    assert len(r1["characters"]) == 4
    assert len(r1["places"]) == 3
    assert len(r1["factions"]) == 2
    assert len(r1["artifacts"]) == 2
    assert r1["pronounceability_summary"] >= 60


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown culture"):
        generate_names(culture="martian_ultra")
    with pytest.raises(ValueError, match="min_length"):
        generate_names(min_length=10, max_length=5)
    with pytest.raises(ValueError, match="non-empty"):
        score_pronounceability([])


def test_handle_tool_call_dispatch() -> None:
    out = handle_tool_call("generate_names", {"culture": "starfarer", "count": 5, "seed": 3})
    assert out["generated_count"] == 5
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
