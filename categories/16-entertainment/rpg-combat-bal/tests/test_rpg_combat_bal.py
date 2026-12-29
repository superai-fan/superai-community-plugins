"""Unit tests for rpg-combat-bal."""

import pytest

from src.rpg_combat_bal import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_unit_dpr,
    compute_ttk,
    handle_tool_call,
    simulate_encounter,
    tune_boss_hp,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-rpg-combat-bal"
    assert {t["name"] for t in TOOL_SPEC} == {
        "analyze_unit_dpr",
        "compute_ttk",
        "simulate_encounter",
        "tune_boss_hp",
    }


def test_analyze_unit_dpr_flat_and_percent_armor() -> None:
    unit = {"name": "Knight", "hp": 80, "atk": 20, "attacks": 2, "hit_rate": 0.8, "crit_rate": 0.0}
    flat = analyze_unit_dpr(unit, target_armor=5, armor_mode="flat")
    assert flat["normal_hit_damage"] == 15.0
    assert flat["expected_dpr"] == pytest.approx(24.0, abs=0.01)

    pct = analyze_unit_dpr(unit, target_armor=100, armor_mode="percent")
    assert pct["normal_hit_damage"] == 10
    assert pct["mitigation_percent"] == 50.0


def test_compute_ttk_identifies_favored_duelist() -> None:
    hero = {"name": "Paladin", "hp": 100, "atk": 20, "hit_rate": 1.0, "crit_rate": 0.0, "armor": 5}
    goblin = {"name": "Goblin", "hp": 30, "atk": 10, "hit_rate": 1.0, "crit_rate": 0.0, "armor": 0}
    res = compute_ttk(hero, goblin, armor_mode="flat")
    assert res["attacker_ttk_rounds"] == 2
    assert res["defender_ttk_rounds"] == 20
    assert res["favored"] == "Paladin"


def test_simulate_encounter_deterministic() -> None:
    party = [{"name": "A", "hp": 60, "atk": 18, "speed": 12}, {"name": "B", "hp": 50, "atk": 16, "speed": 10}]
    enemies = [{"name": "Orc", "hp": 45, "atk": 12, "speed": 8}, {"name": "Shaman", "hp": 35, "atk": 14, "speed": 11}]
    s1 = simulate_encounter(party, enemies, trials=200, seed=19)
    s2 = simulate_encounter(party, enemies, trials=200, seed=19)
    assert s1 == s2
    assert s1["party_win_rate"] + s1["enemy_win_rate"] + s1["draw_rate"] == pytest.approx(1.0, abs=0.001)
    assert s1["avg_rounds"] > 0


def test_simulate_encounter_strong_party_wins() -> None:
    party = [{"name": "Hero", "hp": 120, "atk": 35, "attacks": 2, "hit_rate": 0.95}]
    enemies = [{"name": "Slime", "hp": 25, "atk": 5, "hit_rate": 0.6}]
    res = simulate_encounter(party, enemies, trials=100, seed=3)
    assert res["party_win_rate"] == 1.0
    assert res["avg_rounds"] <= 2.0


def test_tune_boss_hp_hits_target_rounds() -> None:
    party = [{"name": "Warrior", "hp": 100, "atk": 20}, {"name": "Archer", "hp": 70, "atk": 22}]
    boss = {"name": "Stone Guardian", "hp": 150, "atk": 16, "armor": 4}
    res = tune_boss_hp(party, boss, target_rounds=4.5, trials=200, seed=42)
    assert res["recommended_hp"] > 50
    assert abs(res["achieved_avg_rounds"] - 4.5) <= 1.0


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        simulate_encounter([], [{"name": "X", "hp": 10, "atk": 5}])
    with pytest.raises(ValueError, match="armor_mode"):
        analyze_unit_dpr({"name": "X", "hp": 10, "atk": 5}, armor_mode="magic")
    with pytest.raises(ValueError, match="hit_rate"):
        analyze_unit_dpr({"name": "X", "hp": 10, "atk": 5, "hit_rate": 1.5})


def test_handle_tool_call_dispatch() -> None:
    out = handle_tool_call("analyze_unit_dpr", {"unit": {"name": "Mage", "hp": 40, "atk": 25, "hit_rate": 0.9, "crit_rate": 0.0}})
    assert out["expected_dpr"] == pytest.approx(22.5, abs=0.01)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
