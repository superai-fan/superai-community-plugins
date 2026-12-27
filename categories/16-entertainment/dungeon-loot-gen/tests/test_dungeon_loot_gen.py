"""Unit tests for dungeon-loot-gen."""

import pytest

from src.dungeon_loot_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    export_gm_card,
    generate_encounter,
    generate_trap,
    handle_tool_call,
    roll_treasure,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-dungeon-loot-gen"
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_encounter",
        "roll_treasure",
        "generate_trap",
        "export_gm_card",
    }


def test_generate_encounter_deterministic_and_balanced() -> None:
    e1 = generate_encounter(party_level=4, party_size=4, difficulty="hard", biome="crypt", seed=123)
    e2 = generate_encounter(party_level=4, party_size=4, difficulty="hard", biome="crypt", seed=123)
    assert e1 == e2
    assert e1["total_monsters"] >= 1
    assert e1["adjusted_xp"] <= int(e1["target_xp_budget"] * 1.25)


def test_generate_encounter_biome_changes_pool() -> None:
    forest = generate_encounter(party_level=3, party_size=4, biome="forest", seed=10)
    crypt = generate_encounter(party_level=3, party_size=4, biome="crypt", seed=10)
    assert forest["biome"] == "forest"
    assert crypt["biome"] == "crypt"
    assert forest["monsters"] != crypt["monsters"]


def test_roll_treasure_hoard_vs_pocket() -> None:
    hoard = roll_treasure(challenge_level=6, hoard=True, seed=55)
    pocket = roll_treasure(challenge_level=6, hoard=False, seed=55)
    assert hoard["total_value_gp"] > pocket["total_value_gp"]
    assert len(hoard["gems"]) >= 1
    assert len(hoard["relics"]) >= 1
    assert pocket["relics"] == []


def test_generate_trap_scaling() -> None:
    low = generate_trap(party_level=1, severity="setback", seed=8)
    high = generate_trap(party_level=9, severity="deadly", seed=8)
    assert high["detect_dc"] > low["detect_dc"]
    assert high["avg_damage"] > low["avg_damage"]
    assert "d" in high["damage_dice"]


def test_export_gm_card_zero_cdn_html_and_markdown() -> None:
    card = export_gm_card(party_level=3, party_size=4, difficulty="medium", biome="ruins", include_trap=True, seed=77)
    assert "# GM Card" in card["markdown"]
    assert "## Trap Hazard" in card["markdown"]
    low_html = card["html"].lower()
    assert "<!doctype html>" in low_html
    assert "<script" not in low_html and "cdn." not in low_html and "http://" not in low_html and "https://" not in low_html


def test_export_gm_card_without_trap() -> None:
    card = export_gm_card(party_level=2, include_trap=False, seed=11)
    assert card["trap"] is None
    assert "Trap Hazard" not in card["markdown"]


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("roll_treasure", {"challenge_level": 2, "seed": 5})
    assert out["tier"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="party_level"):
        generate_encounter(party_level=20)
    with pytest.raises(ValueError, match="severity"):
        generate_trap(severity="extreme")
