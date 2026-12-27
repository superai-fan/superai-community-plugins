"""Pure-Python safe tabletop RPG dice parser, probability engine, initiative & loot tools."""

from __future__ import annotations

import argparse
from collections import Counter
import itertools
import json
import math
import random
import re
from typing import Any

PLUGIN_ID = "superai-dice-rpg-toolkit"

TOKEN_RE = re.compile(
    r"([+-])?\s*(?:(\d*)d(\d+)(?:(kh|kl|dh|dl)(\d+))?|(\d+))",
    re.IGNORECASE,
)

DEFAULT_LOOT_TABLE: list[dict[str, Any]] = [
    {"item": "Healing Potion", "rarity": "common", "weight": 45},
    {"item": "Silver Dagger", "rarity": "uncommon", "weight": 25},
    {"item": "Rope of Climbing", "rarity": "uncommon", "weight": 15},
    {"item": "Ring of Protection", "rarity": "rare", "weight": 10},
    {"item": "Sunblade Relic", "rarity": "legendary", "weight": 5},
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "roll_dice",
        "description": "Safely parse and roll tabletop RPG dice expressions (e.g. 2d6kh1+3, 4d6dl1, adv+5, dis).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string"},
                "seed": {"type": "integer"},
            },
            "required": ["expression"],
            "additionalProperties": False,
        },
    },
    {
        "name": "dice_probability",
        "description": "Compute exact discrete probability distribution and optional DC success probability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string"},
                "target": {"type": "integer", "description": "Optional DC target for success probability."},
                "comparison": {"type": "string", "enum": [">=", ">", "<=", "<", "=="], "default": ">="},
            },
            "required": ["expression"],
            "additionalProperties": False,
        },
    },
    {
        "name": "manage_initiative",
        "description": "Manage RPG combat initiative order (sort, add, remove, next_turn).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["sort", "add", "remove", "next_turn"], "default": "sort"},
                "combatants": {"type": "array", "items": {"type": "object"}},
                "round": {"type": "integer", "minimum": 1, "default": 1},
                "active_index": {"type": "integer", "minimum": 0, "default": 0},
                "entry": {"type": "object", "description": "Combatant to add when action=='add'."},
                "name": {"type": "string", "description": "Combatant name to remove when action=='remove'."},
            },
            "required": ["combatants"],
            "additionalProperties": False,
        },
    },
    {
        "name": "roll_loot_table",
        "description": "Draw random rewards from a weighted loot table (or built-in default table).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "array", "items": {"type": "object"}},
                "draws": {"type": "integer", "minimum": 1, "maximum": 20, "default": 3},
                "allow_duplicates": {"type": "boolean", "default": True},
                "seed": {"type": "integer"},
            },
            "additionalProperties": False,
        },
    },
]


def _normalize_expression(expr: str) -> str:
    if not isinstance(expr, str) or not expr.strip():
        raise ValueError("expression must be a non-empty string")
    cleaned = expr.strip().lower()
    cleaned = re.sub(r"\badvantage\b|\badv\b", "2d20kh1", cleaned)
    cleaned = re.sub(r"\bdisadvantage\b|\bdis\b", "2d20kl1", cleaned)
    return cleaned


def _parse_terms(expr: str) -> list[dict[str, Any]]:
    normalized = _normalize_expression(expr)
    pos = 0
    terms: list[dict[str, Any]] = []
    compact = re.sub(r"\s+", "", normalized)

    while pos < len(compact):
        m = TOKEN_RE.match(compact, pos)
        if not m or m.end() == pos:
            raise ValueError(f"Invalid dice syntax near {compact[pos:]!r}")
        sign_tok, count_tok, sides_tok, mod_op, mod_num, const_tok = m.groups()
        if pos > 0 and sign_tok is None:
            raise ValueError(f"Expected '+' or '-' before {m.group(0)!r}")
        sign = -1 if sign_tok == "-" else 1

        if const_tok is not None:
            terms.append({"kind": "const", "sign": sign, "value": int(const_tok)})
        else:
            count = int(count_tok) if count_tok else 1
            sides = int(sides_tok)
            if not (1 <= count <= 100):
                raise ValueError(f"Dice count {count} out of safe bounds [1..100]")
            if not (2 <= sides <= 1000):
                raise ValueError(f"Dice sides {sides} out of safe bounds [2..1000]")
            keep_n = int(mod_num) if mod_num else None
            if keep_n is not None and not (0 <= keep_n <= count):
                raise ValueError(f"Modifier count {keep_n} exceeds dice count {count}")
            terms.append({
                "kind": "dice",
                "sign": sign,
                "count": count,
                "sides": sides,
                "mod_op": mod_op.lower() if mod_op else None,
                "mod_n": keep_n,
            })
        pos = m.end()

    if not terms:
        raise ValueError("No valid terms parsed from expression")
    return terms


def _select_kept_dropped(rolls: list[int], mod_op: str | None, mod_n: int | None) -> tuple[list[int], list[int]]:
    if mod_op is None or mod_n is None:
        return list(rolls), []
    indexed = sorted(enumerate(rolls), key=lambda pair: pair[1])
    if mod_op == "kh":
        keep_idx = {i for i, _ in indexed[len(indexed) - mod_n :]} if mod_n > 0 else set()
    elif mod_op == "kl":
        keep_idx = {i for i, _ in indexed[:mod_n]}
    elif mod_op == "dh":
        keep_idx = {i for i, _ in indexed[: len(indexed) - mod_n]} if mod_n < len(indexed) else set()
    else:  # dl
        keep_idx = {i for i, _ in indexed[mod_n:]}

    kept = [v for i, v in enumerate(rolls) if i in keep_idx]
    dropped = [v for i, v in enumerate(rolls) if i not in keep_idx]
    return kept, dropped


def roll_dice(expression: str, seed: int | None = None) -> dict[str, Any]:
    terms = _parse_terms(expression)
    rng = random.Random(seed)
    total = 0
    breakdown: list[dict[str, Any]] = []

    for term in terms:
        if term["kind"] == "const":
            subtotal = term["sign"] * term["value"]
            total += subtotal
            breakdown.append({"kind": "const", "sign": term["sign"], "value": term["value"], "subtotal": subtotal})
        else:
            raw_rolls = [rng.randint(1, term["sides"]) for _ in range(term["count"])]
            kept, dropped = _select_kept_dropped(raw_rolls, term["mod_op"], term["mod_n"])
            subtotal = term["sign"] * sum(kept)
            total += subtotal
            breakdown.append({
                "kind": "dice",
                "sign": term["sign"],
                "notation": f"{term['count']}d{term['sides']}"
                + (f"{term['mod_op']}{term['mod_n']}" if term["mod_op"] else ""),
                "rolls": raw_rolls,
                "kept": kept,
                "dropped": dropped,
                "subtotal": subtotal,
            })

    return {
        "expression": expression,
        "normalized": _normalize_expression(expression),
        "seed": seed,
        "total": total,
        "breakdown": breakdown,
    }


def _term_distribution(term: dict[str, Any]) -> dict[int, float]:
    if term["kind"] == "const":
        return {term["sign"] * term["value"]: 1.0}

    count, sides = term["count"], term["sides"]
    mod_op, mod_n = term["mod_op"], term["mod_n"]
    sign = term["sign"]

    if mod_op is None:
        dist: dict[int, float] = {0: 1.0}
        inv = 1.0 / sides
        for _ in range(count):
            nxt: dict[int, float] = {}
            for s, p in dist.items():
                for face in range(1, sides + 1):
                    val = s + sign * face
                    nxt[val] = nxt.get(val, 0.0) + p * inv
            dist = nxt
        return dist

    if (sides ** count) > 50000:
        raise ValueError(f"Keep/drop exact probability exceeds state cap for {count}d{sides}")
    counts: Counter[int] = Counter()
    total_combos = sides ** count
    for combo in itertools.product(range(1, sides + 1), repeat=count):
        kept, _ = _select_kept_dropped(list(combo), mod_op, mod_n)
        counts[sign * sum(kept)] += 1
    return {k: v / total_combos for k, v in counts.items()}


def dice_probability(
    expression: str,
    target: int | None = None,
    comparison: str = ">=",
) -> dict[str, Any]:
    if comparison not in {">=", ">", "<=", "<", "=="}:
        raise ValueError(f"Unsupported comparison: {comparison!r}")
    terms = _parse_terms(expression)

    combined: dict[int, float] = {0: 1.0}
    for term in terms:
        tdist = _term_distribution(term)
        nxt: dict[int, float] = {}
        for s1, p1 in combined.items():
            for s2, p2 in tdist.items():
                key = s1 + s2
                nxt[key] = nxt.get(key, 0.0) + p1 * p2
        combined = nxt

    keys = sorted(combined.keys())
    mean = sum(k * combined[k] for k in keys)
    variance = sum(((k - mean) ** 2) * combined[k] for k in keys)
    result: dict[str, Any] = {
        "expression": expression,
        "min": keys[0],
        "max": keys[-1],
        "mean": round(mean, 4),
        "std_dev": round(math.sqrt(max(0.0, variance)), 4),
        "distribution": {str(k): round(combined[k], 6) for k in keys},
    }
    if target is not None:
        t = int(target)
        ops = {
            ">=": lambda x: x >= t,
            ">": lambda x: x > t,
            "<=": lambda x: x <= t,
            "<": lambda x: x < t,
            "==": lambda x: x == t,
        }
        chance = sum(p for k, p in combined.items() if ops[comparison](k))
        result["target_check"] = {
            "comparison": comparison,
            "target": t,
            "probability": round(chance, 6),
            "percent": round(chance * 100.0, 2),
        }
    return result


def manage_initiative(
    combatants: list[dict[str, Any]],
    action: str = "sort",
    round: int = 1,
    active_index: int = 0,
    entry: dict[str, Any] | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    if not isinstance(combatants, list):
        raise ValueError("combatants must be a list")
    if action not in {"sort", "add", "remove", "next_turn"}:
        raise ValueError(f"Unsupported initiative action: {action!r}")

    roster = [dict(c) for c in combatants]
    if action == "add":
        if not isinstance(entry, dict) or "name" not in entry or "initiative" not in entry:
            raise ValueError("entry with 'name' and 'initiative' is required for add")
        roster.append(dict(entry))
    elif action == "remove":
        if not name:
            raise ValueError("name is required for remove")
        roster = [c for c in roster if c.get("name") != name]

    roster.sort(
        key=lambda c: (-float(c.get("initiative", 0)), -float(c.get("dex", 0)), str(c.get("name", "")).lower())
    )
    cur_round = max(1, int(round))
    idx = int(active_index)
    if not roster:
        return {"round": cur_round, "active_index": 0, "active": None, "combatants": []}

    idx = max(0, min(idx, len(roster) - 1))
    if action == "next_turn":
        idx += 1
        if idx >= len(roster):
            idx = 0
            cur_round += 1

    return {
        "round": cur_round,
        "active_index": idx,
        "active": roster[idx].get("name"),
        "combatants": roster,
    }


def roll_loot_table(
    table: list[dict[str, Any]] | None = None,
    draws: int = 3,
    allow_duplicates: bool = True,
    seed: int | None = None,
) -> dict[str, Any]:
    pool_src = DEFAULT_LOOT_TABLE if table is None else table
    if not isinstance(pool_src, list) or not pool_src:
        raise ValueError("table must be a non-empty list")
    n_draws = int(draws)
    if not (1 <= n_draws <= 20):
        raise ValueError("draws must be between 1 and 20")

    pool = []
    for row in pool_src:
        if not isinstance(row, dict) or "item" not in row:
            raise ValueError("Each loot entry must be an object with 'item'")
        weight = float(row.get("weight", 1.0))
        if weight <= 0:
            raise ValueError(f"Loot entry {row['item']!r} weight must be > 0")
        pool.append({"item": str(row["item"]), "rarity": str(row.get("rarity", "common")), "weight": weight})

    if not allow_duplicates and n_draws > len(pool):
        raise ValueError("draws exceeds table size when allow_duplicates is False")

    rng = random.Random(seed)
    results: list[dict[str, Any]] = []
    available = list(pool)
    for _ in range(n_draws):
        weights = [e["weight"] for e in available]
        picked = rng.choices(available, weights=weights, k=1)[0]
        results.append({"item": picked["item"], "rarity": picked["rarity"]})
        if not allow_duplicates:
            available.remove(picked)

    return {"draws": n_draws, "allow_duplicates": allow_duplicates, "seed": seed, "loot": results}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "roll_dice":
            return {"ok": True, "result": roll_dice(**args)}
        if tool_name == "dice_probability":
            return {"ok": True, "result": dice_probability(**args)}
        if tool_name == "manage_initiative":
            return {"ok": True, "result": manage_initiative(**args)}
        if tool_name == "roll_loot_table":
            return {"ok": True, "result": roll_loot_table(**args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dice & RPG Toolkit CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid --args JSON: {exc}"}))
        return 2
    res = handle_tool(args.tool, parsed_args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
