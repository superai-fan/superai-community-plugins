"""Unit tests for story-world-forge plugin."""

from __future__ import annotations

import pytest

from src.story_world_forge import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_world_continuity,
    export_lore_wiki,
    handle_tool_call,
    query_lore_timeline,
    verify_branching_story,
)


def _sample_world() -> dict:
    return {
        "title": "Aether Archipelago",
        "summary": "Floating islands bound by wind-crystal treaties.",
        "factions": [
            {"id": "guild", "name": "Sky Guild", "allies": ["order"], "rivals": ["corsairs"], "headquarters": "citadel"},
            {"id": "order", "name": "Tide Order", "allies": ["guild"], "rivals": []},
            {"id": "corsairs", "name": "Ash Corsairs", "allies": [], "rivals": ["guild"]},
        ],
        "locations": [
            {"id": "citadel", "name": "High Citadel", "tags": ["capital"]},
            {"id": "harbor", "name": "Mist Harbor", "tags": ["port"]},
            {"id": "ruins", "name": "Silent Ruins", "tags": ["ancient"]},
        ],
        "characters": [
            {"id": "lyra", "name": "Lyra Vance", "faction_id": "guild", "home_location": "citadel", "birth_year": 100, "death_year": 170},
            {"id": "kael", "name": "Kael Orin", "faction_id": "corsairs", "home_location": "harbor", "birth_year": 110},
        ],
        "artifacts": [
            {"id": "compass", "name": "Gale Compass", "owner_id": "lyra"},
        ],
        "events": [
            {"id": "ev1", "title": "Treaty Signed", "year": 125, "location_id": "citadel", "factions": ["guild", "order"], "characters": ["lyra"], "artifacts": ["compass"], "tags": ["treaty"]},
            {"id": "ev2", "title": "Harbor Skirmish", "year": 135, "location_id": "harbor", "factions": ["guild", "corsairs"], "characters": ["lyra", "kael"], "requires_events": ["ev1"], "tags": ["battle"]},
        ],
    }


def test_clean_world_passes_continuity() -> None:
    res = check_world_continuity(_sample_world())
    assert res["valid"] is True
    assert res["counts"]["errors"] == 0
    assert res["counts"]["factions"] == 3
    assert any(i["code"] == "orphan_location" for i in res["issues"])


def test_continuity_detects_lifespan_and_diplomacy_conflicts() -> None:
    world = _sample_world()
    world["factions"][1]["rivals"] = ["guild"]
    world["characters"][0]["death_year"] = 90
    world["events"][1]["characters"].append("ghost_char")
    res = check_world_continuity(world)
    codes = {i["code"] for i in res["issues"]}
    assert res["valid"] is False
    assert "diplomacy_conflict" in codes
    assert "invalid_lifespan" in codes
    assert "dangling_character" in codes
    assert "character_after_death" in codes


def test_continuity_detects_event_cycle_and_timeline_inversion() -> None:
    world = _sample_world()
    world["events"][0]["requires_events"] = ["ev2"]
    res = check_world_continuity(world)
    codes = {i["code"] for i in res["issues"]}
    assert "event_cycle" in codes
    assert "timeline_inversion" in codes


def test_branching_story_valid_graph() -> None:
    story = {
        "start_node": "intro",
        "nodes": [
            {"id": "intro", "title": "Arrival", "sets": ["met_captain"], "choices": [{"label": "Sail", "target": "storm"}, {"label": "Stay", "target": "end_safe"}]},
            {"id": "storm", "title": "Tempest", "choices": [{"label": "Brave it", "requires": ["met_captain"], "target": "end_hero"}]},
            {"id": "end_safe", "title": "Safe Port", "ending": True},
            {"id": "end_hero", "title": "Legend", "ending": True},
        ],
    }
    res = verify_branching_story(story)
    assert res["valid"] is True
    assert res["shortest_path_to_ending"] == 1
    assert res["unreachable_nodes"] == []
    assert res["unset_flags"] == []


def test_branching_story_detects_dead_end_soft_lock_and_dangling() -> None:
    story = {
        "start_node": "n1",
        "nodes": [
            {
                "id": "n1",
                "title": "Start",
                "choices": [
                    {"label": "Loop", "target": "loop_a"},
                    {"label": "Dead", "target": "dead"},
                    {"label": "Bad", "target": "missing"},
                    {"label": "Finish", "target": "good_end"},
                ],
            },
            {"id": "loop_a", "title": "Loop A", "choices": [{"label": "Next", "target": "loop_b"}]},
            {"id": "loop_b", "title": "Loop B", "choices": [{"label": "Back", "target": "loop_a", "requires": ["magic_key"]}]},
            {"id": "dead", "title": "Nowhere", "choices": []},
            {"id": "good_end", "title": "Good End", "ending": True},
            {"id": "island", "title": "Isolated", "ending": True},
        ],
    }
    res = verify_branching_story(story)
    assert res["valid"] is False
    assert res["dead_ends"] == ["dead"]
    assert sorted(res["soft_locked_nodes"]) == ["loop_a", "loop_b"]
    assert res["unreachable_endings"] == ["island"]
    assert res["unset_flags"] == ["magic_key"]
    assert res["dangling_targets"][0]["target"] == "missing"


def test_query_lore_timeline_filters_and_matrix() -> None:
    res = query_lore_timeline(_sample_world(), year_from=130, tag="battle", character_id="kael")
    assert res["matched_event_count"] == 1
    assert res["timeline"][0]["id"] == "ev2"
    assert res["relation_matrix"]["guild"]["order"] == "ally"
    assert res["relation_matrix"]["guild"]["corsairs"] == "rival"


def test_export_lore_wiki_escapes_html_and_has_zero_cdn() -> None:
    world = _sample_world()
    world["title"] = "Realm <X> & \"Y\""
    res = export_lore_wiki(world)
    assert res["zero_cdn"] is True
    assert "http://" not in res["html"]
    assert "https://" not in res["html"]
    assert "Realm &lt;X&gt; &amp; &quot;Y&quot;" in res["html"]
    assert res["json_index"]["events"] == ["ev1", "ev2"]


def test_handle_tool_call_dispatch_and_validation() -> None:
    assert PLUGIN_ID == "superai-story-world-forge"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("check_world_continuity", {"world": _sample_world()})
    assert out["valid"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError, match="cannot be empty"):
        verify_branching_story({"start_node": "a", "nodes": []})
