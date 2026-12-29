"""Pure-Python tabletop RPG Markov weather simulator, dual-moon calendar, ration planner, and omen roller."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-rpg-map-weather"

WEATHER_STATES = ("clear", "overcast", "rain", "storm", "fog")

TRANSITIONS: dict[str, dict[str, float]] = {
    "clear": {"clear": 0.50, "overcast": 0.30, "rain": 0.12, "storm": 0.03, "fog": 0.05},
    "overcast": {"clear": 0.25, "overcast": 0.35, "rain": 0.25, "storm": 0.07, "fog": 0.08},
    "rain": {"clear": 0.15, "overcast": 0.30, "rain": 0.35, "storm": 0.15, "fog": 0.05},
    "storm": {"clear": 0.08, "overcast": 0.32, "rain": 0.42, "storm": 0.13, "fog": 0.05},
    "fog": {"clear": 0.35, "overcast": 0.35, "rain": 0.15, "storm": 0.02, "fog": 0.13},
}

BIOME_BASE_TEMP_C: dict[str, dict[str, int]] = {
    "temperate": {"spring": 14, "summer": 25, "autumn": 13, "winter": 2},
    "desert": {"spring": 26, "summer": 38, "autumn": 24, "winter": 14},
    "arctic": {"spring": -6, "summer": 5, "autumn": -8, "winter": -20},
    "coastal": {"spring": 15, "summer": 23, "autumn": 16, "winter": 8},
    "jungle": {"spring": 28, "summer": 31, "autumn": 28, "winter": 26},
}

TRAVEL_MODIFIERS: dict[str, dict[str, Any]] = {
    "clear": {"speed_factor": 1.0, "visibility": "high", "note": "Normal travel pace."},
    "overcast": {"speed_factor": 1.0, "visibility": "high", "note": "Comfortable marching."},
    "rain": {"speed_factor": 0.85, "visibility": "medium", "note": "Muddy roads; damp campfires."},
    "storm": {"speed_factor": 0.60, "visibility": "low", "note": "Seek shelter; navigation disadvantaged."},
    "fog": {"speed_factor": 0.75, "visibility": "very_low", "note": "Reduced sightlines; stay on trails."},
}

OMENS_BY_BIOME: dict[str, tuple[str, ...]] = {
    "temperate": ("A traveling bard offers a riddle for campfire bread.", "Abandoned milestone bears freshly carved runes.", "A herd of white deer crosses in silence.", "Merchant wagon has a snapped axle blocking the ford."),
    "desert": ("Mirage reveals ruins that vanish at dusk.", "Glass scarabs emerge along the leeward dune.", "Dry cistern holds a sealed copper scroll tube.", "Caravan bell rings faintly across empty wind."),
    "arctic": ("Aurora ribbons pulse emerald over the ridge.", "Frozen sled tracks end abruptly at a fissure.", "Snow owl perches calmly on the guide staff.", "Steam rises from an uncharted hot spring."),
    "coastal": ("Bottle washes ashore bearing a faded tide chart.", "Foghorn tolls three beats from an empty shoal.", "Dolphins arc parallel to the cliff path.", "Tidepool glints with silvered antique coins."),
    "jungle": ("Stepped stone arch appears beneath parting vines.", "Canopy falls silent for ten heartbeats.", "Bioluminescent moss lights a safe dry ledge.", "Parrot mimics a forgotten expedition password."),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_weather_forecast",
        "description": "Simulate deterministic Markov-chain fantasy weather over N days with temperature and travel modifiers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "description": "Forecast days (1..60, default 7)."},
                "biome": {"type": "string", "enum": list(BIOME_BASE_TEMP_C.keys()), "description": "Biome name."},
                "season": {"type": "string", "enum": ["spring", "summer", "autumn", "winter"]},
                "initial_state": {"type": "string", "enum": list(WEATHER_STATES)},
                "seed": {"type": "integer", "description": "Deterministic seed (default 42)."},
            },
        },
    },
    {
        "name": "compute_moon_calendar",
        "description": "Compute dual-moon phases over campaign days and detect full-moon and twin-alignment nights.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "description": "Days to calculate (1..90, default 14)."},
                "start_day": {"type": "integer", "description": "Starting campaign day (default 1)."},
                "primary_cycle": {"type": "integer", "description": "Primary moon cycle length (default 28)."},
                "secondary_cycle": {"type": "integer", "description": "Secondary moon cycle length (default 12)."},
            },
        },
    },
    {
        "name": "plan_travel_rations",
        "description": "Calculate food, water, and pack-weight requirements adjusted for party size, terrain, and heat.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "party_size": {"type": "integer", "description": "Number of travelers."},
                "days": {"type": "integer", "description": "Expedition duration in days."},
                "biome": {"type": "string", "enum": list(BIOME_BASE_TEMP_C.keys())},
                "pace": {"type": "string", "enum": ["cautious", "normal", "forced"]},
                "reserve_pct": {"type": "number", "description": "Extra safety buffer ratio (default 0.15)."},
            },
            "required": ["party_size", "days"],
        },
    },
    {
        "name": "roll_campaign_omen",
        "description": "Roll deterministic roadside encounters and environmental omens for a biome.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "biome": {"type": "string", "enum": list(OMENS_BY_BIOME.keys())},
                "count": {"type": "integer", "description": "Number of distinct omens to roll (1..4, default 1)."},
                "seed": {"type": "integer"},
            },
        },
    },
]


def _choose_next_state(curr: str, biome: str, season: str, rng: random.Random) -> str:
    base_probs = dict(TRANSITIONS[curr])
    if biome == "desert":
        base_probs["clear"] += 0.28
        base_probs["rain"] *= 0.2
        base_probs["storm"] *= 0.3
    elif biome == "jungle":
        base_probs["rain"] += 0.18
        base_probs["fog"] += 0.08
    elif biome == "coastal":
        base_probs["fog"] += 0.10
    if season == "summer" and biome != "jungle":
        base_probs["clear"] += 0.10
    elif season == "winter":
        base_probs["overcast"] += 0.10
    total = sum(base_probs.values())
    roll = rng.random() * total
    acc = 0.0
    for state in WEATHER_STATES:
        acc += base_probs[state]
        if roll <= acc:
            return state
    return WEATHER_STATES[-1]


def simulate_weather_forecast(
    days: int = 7,
    biome: str = "temperate",
    season: str = "autumn",
    initial_state: str = "clear",
    seed: int = 42,
) -> dict[str, Any]:
    """Generate a deterministic multi-day Markov-chain weather forecast."""
    if days < 1 or days > 60:
        raise ValueError("days must be between 1 and 60.")
    b_key = biome.strip().lower()
    if b_key not in BIOME_BASE_TEMP_C:
        raise ValueError(f"Unsupported biome {biome!r}.")
    s_key = season.strip().lower()
    if s_key not in BIOME_BASE_TEMP_C[b_key]:
        raise ValueError(f"Unsupported season {season!r}.")
    state = initial_state.strip().lower()
    if state not in WEATHER_STATES:
        raise ValueError(f"Unsupported initial_state {initial_state!r}.")

    rng = random.Random(seed)
    base_temp = BIOME_BASE_TEMP_C[b_key][s_key]
    forecast: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()

    for day in range(1, days + 1):
        if day > 1:
            state = _choose_next_state(state, b_key, s_key, rng)
        temp_mod = {"clear": 2, "overcast": 0, "rain": -3, "storm": -5, "fog": -2}[state]
        temp_c = base_temp + temp_mod + rng.randint(-3, 3)
        condition = "snow" if (state in ("rain", "storm") and temp_c <= 0) else state
        counts[condition] += 1
        mod = TRAVEL_MODIFIERS[state]
        forecast.append(
            {
                "day": day,
                "condition": condition,
                "temp_c": temp_c,
                "speed_factor": mod["speed_factor"],
                "visibility": mod["visibility"],
                "note": mod["note"],
            }
        )

    return {
        "seed": seed,
        "biome": b_key,
        "season": s_key,
        "days": days,
        "condition_counts": dict(counts),
        "avg_temp_c": round(sum(d["temp_c"] for d in forecast) / days, 1),
        "forecast": forecast,
    }


def _phase_name(day_in_cycle: int, cycle_len: int) -> str:
    ratio = day_in_cycle / max(1, cycle_len)
    if ratio < 0.125 or ratio >= 0.875:
        return "new"
    if ratio < 0.375:
        return "waxing"
    if ratio < 0.625:
        return "full"
    return "waning"


def compute_moon_calendar(
    days: int = 14,
    start_day: int = 1,
    primary_cycle: int = 28,
    secondary_cycle: int = 12,
) -> dict[str, Any]:
    """Track dual-moon phases across campaign days and flag twin full-moon alignments."""
    if days < 1 or days > 90:
        raise ValueError("days must be between 1 and 90.")
    if primary_cycle < 4 or secondary_cycle < 4:
        raise ValueError("Moon cycle lengths must be >= 4.")
    entries: list[dict[str, Any]] = []
    twin_full_days: list[int] = []
    for offset in range(days):
        day_no = start_day + offset
        p1 = _phase_name(day_no % primary_cycle, primary_cycle)
        p2 = _phase_name(day_no % secondary_cycle, secondary_cycle)
        aligned = p1 == "full" and p2 == "full"
        if aligned:
            twin_full_days.append(day_no)
        entries.append({"day": day_no, "primary_phase": p1, "secondary_phase": p2, "twin_full_alignment": aligned})
    return {
        "start_day": start_day,
        "days": days,
        "primary_cycle": primary_cycle,
        "secondary_cycle": secondary_cycle,
        "twin_full_days": twin_full_days,
        "calendar": entries,
    }


def plan_travel_rations(
    party_size: int,
    days: int,
    biome: str = "temperate",
    pace: str = "normal",
    reserve_pct: float = 0.15,
) -> dict[str, Any]:
    """Estimate food, water, and carry weight for an RPG travel leg."""
    if party_size < 1 or days < 1:
        raise ValueError("party_size and days must be >= 1.")
    b_key = biome.strip().lower()
    if b_key not in BIOME_BASE_TEMP_C:
        raise ValueError(f"Unsupported biome {biome!r}.")
    pace_key = pace.strip().lower()
    pace_mult = {"cautious": 0.9, "normal": 1.0, "forced": 1.25}.get(pace_key)
    if pace_mult is None:
        raise ValueError("pace must be cautious, normal, or forced.")
    if reserve_pct < 0.0 or reserve_pct > 1.0:
        raise ValueError("reserve_pct must be between 0.0 and 1.0.")

    water_per_person = 2.0 * (1.8 if b_key == "desert" else (1.3 if b_key == "jungle" else 1.0)) * pace_mult
    ration_per_person = 1.0 * (1.2 if b_key == "arctic" else 1.0) * pace_mult
    buf = 1.0 + reserve_pct
    total_rations = math.ceil(party_size * days * ration_per_person * buf)
    total_water_liters = round(party_size * days * water_per_person * buf, 1)
    total_weight_kg = round(total_rations * 0.8 + total_water_liters * 1.0, 1)
    return {
        "party_size": party_size,
        "days": days,
        "biome": b_key,
        "pace": pace_key,
        "reserve_pct": reserve_pct,
        "total_ration_packs": total_rations,
        "total_water_liters": total_water_liters,
        "estimated_pack_weight_kg": total_weight_kg,
        "weight_per_traveler_kg": round(total_weight_kg / party_size, 1),
    }


def roll_campaign_omen(biome: str = "temperate", count: int = 1, seed: int = 42) -> dict[str, Any]:
    """Roll deterministic roadside encounters or omens from the biome table."""
    b_key = biome.strip().lower()
    if b_key not in OMENS_BY_BIOME:
        raise ValueError(f"Unsupported biome {biome!r}.")
    pool = list(OMENS_BY_BIOME[b_key])
    if count < 1 or count > len(pool):
        raise ValueError(f"count must be between 1 and {len(pool)}.")
    chosen = random.Random(seed).sample(pool, k=count)
    return {"biome": b_key, "seed": seed, "omens": chosen}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding campaign simulator function."""
    args = arguments or {}
    if name == "simulate_weather_forecast":
        return simulate_weather_forecast(
            days=int(args.get("days", 7)),
            biome=str(args.get("biome", "temperate")),
            season=str(args.get("season", "autumn")),
            initial_state=str(args.get("initial_state", "clear")),
            seed=int(args.get("seed", 42)),
        )
    if name == "compute_moon_calendar":
        return compute_moon_calendar(
            days=int(args.get("days", 14)),
            start_day=int(args.get("start_day", 1)),
            primary_cycle=int(args.get("primary_cycle", 28)),
            secondary_cycle=int(args.get("secondary_cycle", 12)),
        )
    if name == "plan_travel_rations":
        return plan_travel_rations(
            party_size=int(args["party_size"]),
            days=int(args["days"]),
            biome=str(args.get("biome", "temperate")),
            pace=str(args.get("pace", "normal")),
            reserve_pct=float(args.get("reserve_pct", 0.15)),
        )
    if name == "roll_campaign_omen":
        return roll_campaign_omen(
            biome=str(args.get("biome", "temperate")),
            count=int(args.get("count", 1)),
            seed=int(args.get("seed", 42)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tabletop Campaign Calendar & Weather Sim CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    result = handle_tool_call(ns.tool, json.loads(ns.args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
