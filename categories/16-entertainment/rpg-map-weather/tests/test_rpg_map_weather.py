"""Unit tests for rpg-map-weather plugin."""

from __future__ import annotations

import pytest

from src.rpg_map_weather import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_moon_calendar,
    handle_tool_call,
    plan_travel_rations,
    roll_campaign_omen,
    simulate_weather_forecast,
)


def test_weather_forecast_is_deterministic() -> None:
    w1 = simulate_weather_forecast(days=10, biome="temperate", season="autumn", seed=42)
    w2 = simulate_weather_forecast(days=10, biome="temperate", season="autumn", seed=42)
    assert w1 == w2
    assert len(w1["forecast"]) == 10
    assert sum(w1["condition_counts"].values()) == 10


def test_arctic_winter_temperature_is_freezing() -> None:
    res = simulate_weather_forecast(days=5, biome="arctic", season="winter", initial_state="rain", seed=1)
    assert res["avg_temp_c"] < 0
    assert res["forecast"][0]["condition"] == "snow"


def test_compute_moon_calendar_finds_twin_alignment() -> None:
    cal = compute_moon_calendar(days=90, start_day=1, primary_cycle=16, secondary_cycle=12)
    assert len(cal["calendar"]) == 90
    assert len(cal["twin_full_days"]) >= 1
    day = cal["twin_full_days"][0]
    entry = next(e for e in cal["calendar"] if e["day"] == day)
    assert entry["primary_phase"] == "full"
    assert entry["secondary_phase"] == "full"


def test_plan_travel_rations_desert_uses_more_water() -> None:
    temp = plan_travel_rations(party_size=4, days=5, biome="temperate")
    des = plan_travel_rations(party_size=4, days=5, biome="desert")
    assert des["total_water_liters"] > temp["total_water_liters"]
    assert des["estimated_pack_weight_kg"] > temp["estimated_pack_weight_kg"]


def test_plan_rations_arctic_and_forced_pace() -> None:
    norm = plan_travel_rations(party_size=4, days=5, biome="temperate", pace="normal")
    arc = plan_travel_rations(party_size=4, days=5, biome="arctic", pace="forced")
    assert arc["total_ration_packs"] > norm["total_ration_packs"]


def test_roll_campaign_omen_is_deterministic() -> None:
    o1 = roll_campaign_omen(biome="jungle", count=2, seed=7)
    o2 = roll_campaign_omen(biome="jungle", count=2, seed=7)
    assert o1 == o2
    assert len(o1["omens"]) == 2
    assert o1["omens"][0] != o1["omens"][1]


def test_handle_tool_call_dispatch() -> None:
    assert PLUGIN_ID == "superai-rpg-map-weather"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("roll_campaign_omen", {"biome": "coastal", "count": 1})
    assert len(out["omens"]) == 1


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad", {})
    with pytest.raises(ValueError, match="Unsupported biome"):
        simulate_weather_forecast(biome="volcano")
    with pytest.raises(ValueError, match="pace must be"):
        plan_travel_rations(4, 3, pace="sprint")
    with pytest.raises(ValueError, match=">= 4"):
        compute_moon_calendar(primary_cycle=2)
