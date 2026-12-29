"""Unit tests for story-plot-twist."""

import pytest

from src.story_plot_twist import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_foreshadowing,
    export_twist_card,
    generate_twist_blueprint,
    handle_tool_call,
    list_twist_archetypes,
)


def test_plugin_metadata_and_archetypes() -> None:
    assert PLUGIN_ID == "superai-story-plot-twist"
    assert {t["name"] for t in TOOL_SPEC} == {
        "list_twist_archetypes",
        "generate_twist_blueprint",
        "audit_foreshadowing",
        "export_twist_card",
    }
    cat = list_twist_archetypes()
    assert cat["archetype_count"] == 8
    assert "mystery" in cat["genres"]


def test_generate_twist_blueprint_deterministic() -> None:
    b1 = generate_twist_blueprint(genre="scifi", archetype="false_mentor", seed=17)
    b2 = generate_twist_blueprint(genre="scifi", archetype="false_mentor", seed=17)
    assert b1 == b2
    assert b1["genre"] == "scifi"
    assert len(b1["clues"]) == 3


def test_audit_foreshadowing_fair_play_passes() -> None:
    clues = [
        {"id": "c1", "act": 1, "scene": 2, "label": "Missing page"},
        {"id": "c2", "act": 2, "scene": 5, "label": "Altered date"},
    ]
    reveals = [{"id": "r1", "act": 3, "scene": 10, "clue_ids": ["c1", "c2"]}]
    res = audit_foreshadowing(clues, reveals)
    assert res["ready"] is True
    assert res["fairness_score"] == 100
    assert res["orphan_clues"] == []


def test_audit_foreshadowing_catches_unearned_orphan_and_late() -> None:
    clues = [
        {"id": "c1", "act": 3, "scene": 12, "label": "Too late"},
        {"id": "c2", "act": 1, "scene": 1, "label": "Orphan"},
    ]
    reveals = [{"id": "r1", "act": 3, "scene": 8, "clue_ids": ["c1", "missing_c"]}]
    res = audit_foreshadowing(clues, reveals)
    assert res["ready"] is False
    assert len(res["unearned_reveals"]) == 1
    assert res["orphan_clues"] == ["c2"]
    assert len(res["late_clues"]) == 1
    assert len(res["missing_clue_refs"]) == 1


def test_export_twist_card_zero_cdn_html_and_md() -> None:
    out = export_twist_card(genre="fantasy", archetype="time_loop", seed=5, title="Tower Loop")
    assert "# Tower Loop" in out["markdown"]
    low = out["html"].lower()
    assert "<!doctype html>" in low
    assert "<script" not in low and "cdn." not in low


def test_random_archetype_from_seed() -> None:
    b1 = generate_twist_blueprint(genre="thriller", seed=99)
    b2 = generate_twist_blueprint(genre="thriller", seed=99)
    assert b1["archetype"] == b2["archetype"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown genre"):
        generate_twist_blueprint(genre="western_ultra")
    with pytest.raises(ValueError, match="Unknown archetype"):
        generate_twist_blueprint(archetype="flying_pancake")


def test_handle_tool_call_dispatch() -> None:
    out = handle_tool_call("generate_twist_blueprint", {"genre": "drama", "seed": 2})
    assert out["genre"] == "drama"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
