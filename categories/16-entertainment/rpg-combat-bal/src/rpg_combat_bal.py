"""Pure Python 3.12 stdlib turn-based RPG DPR/TTK analyzer and Monte Carlo combat simulator."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from typing import Any

PLUGIN_ID = "superai-rpg-combat-bal"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_unit_dpr",
        "description": "Compute expected damage per round (DPR) factoring hit rate, crits, multi-attacks, and armor mitigation.",
        "inputSchema": {
            "type": "object",
            "required": ["unit"],
            "properties": {
                "unit": {"type": "object"},
                "target_armor": {"type": "number", "minimum": 0, "default": 0},
                "armor_mode": {"type": "string", "enum": ["flat", "percent"], "default": "flat"},
            },
        },
    },
    {
        "name": "compute_ttk",
        "description": "Compute analytical Time-To-Kill (rounds) for a duel between attacker and defender.",
        "inputSchema": {
            "type": "object",
            "required": ["attacker", "defender"],
            "properties": {
                "attacker": {"type": "object"},
                "defender": {"type": "object"},
                "armor_mode": {"type": "string", "enum": ["flat", "percent"], "default": "flat"},
            },
        },
    },
    {
        "name": "simulate_encounter",
        "description": "Run seeded Monte Carlo turn-based combat between a party and enemies.",
        "inputSchema": {
            "type": "object",
            "required": ["party", "enemies"],
            "properties": {
                "party": {"type": "array", "items": {"type": "object"}},
                "enemies": {"type": "array", "items": {"type": "object"}},
                "trials": {"type": "integer", "minimum": 20, "maximum": 2000, "default": 400},
                "max_rounds": {"type": "integer", "minimum": 5, "maximum": 100, "default": 30},
                "armor_mode": {"type": "string", "enum": ["flat", "percent"], "default": "flat"},
                "targeting": {"type": "string", "enum": ["focus_weakest", "focus_strongest", "random"], "default": "focus_weakest"},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "tune_boss_hp",
        "description": "Solve for boss HP hitting a desired average encounter length in rounds or target party win rate.",
        "inputSchema": {
            "type": "object",
            "required": ["party", "boss"],
            "properties": {
                "party": {"type": "array", "items": {"type": "object"}},
                "boss": {"type": "object"},
                "target_rounds": {"type": "number", "minimum": 1.5, "maximum": 20, "default": 4.5},
                "armor_mode": {"type": "string", "enum": ["flat", "percent"], "default": "flat"},
                "trials": {"type": "integer", "minimum": 50, "maximum": 1000, "default": 250},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
]


def _normalize_unit(raw: dict[str, Any], default_name: str = "Unit") -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Unit must be an object.")
    hp = float(raw.get("hp", 50.0))
    atk = float(raw.get("atk", 12.0))
    if hp <= 0 or atk < 0:
        raise ValueError(f"Unit {raw.get('name', default_name)!r} requires hp > 0 and atk >= 0.")
    attacks = int(raw.get("attacks", 1))
    hit_rate = float(raw.get("hit_rate", 0.85))
    crit_rate = float(raw.get("crit_rate", 0.05))
    crit_mult = float(raw.get("crit_mult", 1.75))
    armor = float(raw.get("armor", 0.0))
    speed = float(raw.get("speed", 12.0))
    variance = float(raw.get("variance", 0.15))
    if not (1 <= attacks <= 10):
        raise ValueError("attacks must be between 1 and 10.")
    if not (0.0 <= hit_rate <= 1.0 and 0.0 <= crit_rate <= 1.0):
        raise ValueError("hit_rate and crit_rate must be between 0 and 1.")
    if crit_mult < 1.0 or armor < 0:
        raise ValueError("crit_mult must be >= 1.0 and armor >= 0.")
    if not (0.0 <= variance <= 0.5):
        raise ValueError("variance must be between 0 and 0.5.")
    return {
        "name": str(raw.get("name") or default_name),
        "hp": hp,
        "atk": atk,
        "attacks": attacks,
        "hit_rate": hit_rate,
        "crit_rate": crit_rate,
        "crit_mult": crit_mult,
        "armor": armor,
        "speed": speed,
        "variance": variance,
    }


def _mitigate(raw_dmg: float, armor: float, armor_mode: str) -> float:
    if armor_mode == "percent":
        # Standard hyperbolic mitigation: armor / (armor + 100)
        reduction = armor / (armor + 100.0)
        return max(1.0, raw_dmg * (1.0 - reduction))
    return max(1.0, raw_dmg - armor)


def analyze_unit_dpr(
    unit: dict[str, Any],
    target_armor: float = 0.0,
    armor_mode: str = "flat",
) -> dict[str, Any]:
    """Calculate expected DPR against target armor with hit and critical scaling."""
    if armor_mode not in {"flat", "percent"}:
        raise ValueError("armor_mode must be 'flat' or 'percent'.")
    if target_armor < 0:
        raise ValueError("target_armor must be >= 0.")
    u = _normalize_unit(unit)
    normal_dmg = _mitigate(u["atk"], target_armor, armor_mode)
    crit_dmg = _mitigate(u["atk"] * u["crit_mult"], target_armor, armor_mode)
    eff_crit = min(u["crit_rate"], 1.0)
    expected_on_hit = normal_dmg * (1.0 - eff_crit) + crit_dmg * eff_crit
    dpr = u["attacks"] * u["hit_rate"] * expected_on_hit
    mitigation_pct = (1.0 - (normal_dmg / max(u["atk"], 1e-9))) * 100.0 if u["atk"] > 0 else 0.0
    return {
        "unit": u["name"],
        "target_armor": target_armor,
        "armor_mode": armor_mode,
        "normal_hit_damage": round(normal_dmg, 2),
        "crit_hit_damage": round(crit_dmg, 2),
        "effective_damage_per_hit": round(expected_on_hit, 2),
        "expected_dpr": round(dpr, 2),
        "mitigation_percent": round(max(0.0, mitigation_pct), 2),
    }


def compute_ttk(
    attacker: dict[str, Any],
    defender: dict[str, Any],
    armor_mode: str = "flat",
) -> dict[str, Any]:
    """Compute analytical Time-To-Kill (rounds) for both sides of a 1v1 duel."""
    a = _normalize_unit(attacker, "Attacker")
    d = _normalize_unit(defender, "Defender")
    a_dpr = analyze_unit_dpr(a, target_armor=d["armor"], armor_mode=armor_mode)["expected_dpr"]
    d_dpr = analyze_unit_dpr(d, target_armor=a["armor"], armor_mode=armor_mode)["expected_dpr"]
    a_ttk = math.ceil(d["hp"] / a_dpr) if a_dpr > 0 else None
    d_ttk = math.ceil(a["hp"] / d_dpr) if d_dpr > 0 else None
    if a_ttk is not None and (d_ttk is None or a_ttk < d_ttk):
        favored = a["name"]
    elif d_ttk is not None and (a_ttk is None or d_ttk < a_ttk):
        favored = d["name"]
    else:
        favored = "even"
    return {
        "attacker": a["name"],
        "defender": d["name"],
        "attacker_dpr": a_dpr,
        "defender_dpr": d_dpr,
        "attacker_ttk_rounds": a_ttk,
        "defender_ttk_rounds": d_ttk,
        "favored": favored,
        "hp_ratio": round(a["hp"] / d["hp"], 3),
    }


def _pick_target(opponents: list[dict[str, Any]], targeting: str, rng: random.Random) -> dict[str, Any]:
    alive = [u for u in opponents if u["cur_hp"] > 0]
    if targeting == "focus_weakest":
        return min(alive, key=lambda u: u["cur_hp"])
    if targeting == "focus_strongest":
        return max(alive, key=lambda u: u["cur_hp"])
    return rng.choice(alive)


def simulate_encounter(
    party: list[dict[str, Any]],
    enemies: list[dict[str, Any]],
    trials: int = 400,
    max_rounds: int = 30,
    armor_mode: str = "flat",
    targeting: str = "focus_weakest",
    seed: int = 42,
) -> dict[str, Any]:
    """Run seeded Monte Carlo turn-based encounters between party and enemies."""
    if not party or not enemies:
        raise ValueError("Both party and enemies must be non-empty lists.")
    if not (20 <= trials <= 2000):
        raise ValueError("trials must be between 20 and 2000.")
    if not (5 <= max_rounds <= 100):
        raise ValueError("max_rounds must be between 5 and 100.")
    if armor_mode not in {"flat", "percent"}:
        raise ValueError("armor_mode must be 'flat' or 'percent'.")
    if targeting not in {"focus_weakest", "focus_strongest", "random"}:
        raise ValueError("Invalid targeting policy.")

    base_party = [_normalize_unit(u, f"Hero-{i + 1}") for i, u in enumerate(party)]
    base_enemies = [_normalize_unit(u, f"Enemy-{i + 1}") for i, u in enumerate(enemies)]
    rng = random.Random(seed)

    party_wins = 0
    enemy_wins = 0
    draws = 0
    rounds_list: list[int] = []
    survivors_list: list[int] = []
    total_party_dmg = 0.0
    total_enemy_dmg = 0.0

    for _ in range(trials):
        p_units = [{**u, "cur_hp": u["hp"], "side": "party"} for u in base_party]
        e_units = [{**u, "cur_hp": u["hp"], "side": "enemy"} for u in base_enemies]
        all_units = p_units + e_units
        # Fixed speed + tiny random initiative tie-breaker
        order = sorted(all_units, key=lambda u: (u["speed"] + rng.uniform(-1.5, 1.5)), reverse=True)
        rnd = 0
        while rnd < max_rounds and any(u["cur_hp"] > 0 for u in p_units) and any(u["cur_hp"] > 0 for u in e_units):
            rnd += 1
            for actor in order:
                if actor["cur_hp"] <= 0:
                    continue
                opps = e_units if actor["side"] == "party" else p_units
                if not any(o["cur_hp"] > 0 for o in opps):
                    break
                for _atk in range(actor["attacks"]):
                    if not any(o["cur_hp"] > 0 for o in opps):
                        break
                    tgt = _pick_target(opps, targeting, rng)
                    if rng.random() > actor["hit_rate"]:
                        continue
                    spread = rng.uniform(1.0 - actor["variance"], 1.0 + actor["variance"])
                    raw = actor["atk"] * spread
                    if rng.random() < actor["crit_rate"]:
                        raw *= actor["crit_mult"]
                    dmg = _mitigate(raw, tgt["armor"], armor_mode)
                    tgt["cur_hp"] = max(0.0, tgt["cur_hp"] - dmg)
                    if actor["side"] == "party":
                        total_party_dmg += dmg
                    else:
                        total_enemy_dmg += dmg

        p_alive = sum(1 for u in p_units if u["cur_hp"] > 0)
        e_alive = sum(1 for u in e_units if u["cur_hp"] > 0)
        rounds_list.append(rnd)
        survivors_list.append(p_alive)
        if p_alive > 0 and e_alive == 0:
            party_wins += 1
        elif e_alive > 0 and p_alive == 0:
            enemy_wins += 1
        else:
            draws += 1

    return {
        "seed": seed,
        "trials": trials,
        "targeting": targeting,
        "armor_mode": armor_mode,
        "party_win_rate": round(party_wins / trials, 4),
        "enemy_win_rate": round(enemy_wins / trials, 4),
        "draw_rate": round(draws / trials, 4),
        "avg_rounds": round(statistics.mean(rounds_list), 2),
        "min_rounds": min(rounds_list),
        "max_rounds": max(rounds_list),
        "avg_party_survivors": round(statistics.mean(survivors_list), 2),
        "avg_party_total_damage": round(total_party_dmg / trials, 1),
        "avg_enemy_total_damage": round(total_enemy_dmg / trials, 1),
    }


def tune_boss_hp(
    party: list[dict[str, Any]],
    boss: dict[str, Any],
    target_rounds: float = 4.5,
    armor_mode: str = "flat",
    trials: int = 250,
    seed: int = 42,
) -> dict[str, Any]:
    """Tune boss HP via binary search to approximate target encounter duration in rounds."""
    if not (1.5 <= target_rounds <= 20.0):
        raise ValueError("target_rounds must be between 1.5 and 20.")
    b = _normalize_unit(boss, "Boss")
    party_dpr = sum(analyze_unit_dpr(u, target_armor=b["armor"], armor_mode=armor_mode)["expected_dpr"] for u in party)
    if party_dpr <= 0:
        raise ValueError("Party total DPR must be > 0.")

    est_hp = max(12.0, party_dpr * target_rounds)
    lo = max(12.0, est_hp * 0.4)
    hi = est_hp * 1.8
    best_hp = est_hp
    best_sim: dict[str, Any] = {}
    best_err = 1e9

    for _ in range(10):
        mid = round((lo + hi) / 2.0, 0)
        sim = simulate_encounter(
            party, [{**b, "hp": mid}], trials=trials, armor_mode=armor_mode, seed=seed
        )
        err = abs(sim["avg_rounds"] - target_rounds)
        if err < best_err:
            best_err = err
            best_hp = mid
            best_sim = sim
        if sim["avg_rounds"] < target_rounds:
            lo = mid
        else:
            hi = mid

    return {
        "boss": b["name"],
        "target_rounds": target_rounds,
        "recommended_hp": int(best_hp),
        "achieved_avg_rounds": best_sim["avg_rounds"],
        "party_win_rate": best_sim["party_win_rate"],
        "party_expected_dpr": round(party_dpr, 2),
        "round_error": round(best_err, 2),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "analyze_unit_dpr":
        return analyze_unit_dpr(**args)
    if name == "compute_ttk":
        return compute_ttk(**args)
    if name == "simulate_encounter":
        return simulate_encounter(**args)
    if name == "tune_boss_hp":
        return tune_boss_hp(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Turn-Based Encounter DPS & TTK Balancer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    parsed = parser.parse_args()
    if parsed.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
