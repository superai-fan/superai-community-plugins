"""Pure-Python esports/league group draw, regional-separation fairness checker, tiebreaker resolver, and playoff bracket projector."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-bracket-seeding"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "draw_league_groups",
        "description": "Assign teams into balanced groups using snake seeding or seeded pot draws with regional separation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "teams": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {name, rating?, region?}.",
                },
                "group_count": {"type": "integer", "description": "Number of groups (default 2)."},
                "method": {"type": "string", "enum": ["snake", "pot_random"], "description": "Draw algorithm."},
                "seed": {"type": "integer", "description": "Random seed for pot draws (default 42)."},
            },
            "required": ["teams"],
        },
    },
    {
        "name": "resolve_group_tiebreaks",
        "description": "Compute group standings resolving ties via head-to-head mini-league, map differential, and wins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "teams": {"type": "array", "items": {"type": "string"}},
                "matches": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {a, b, score_a, score_b}.",
                },
                "win_points": {"type": "integer", "description": "Points per series win (default 3)."},
                "draw_points": {"type": "integer", "description": "Points per draw (default 1)."},
            },
            "required": ["teams", "matches"],
        },
    },
    {
        "name": "project_playoff_bracket",
        "description": "Generate a standard 1-vs-N seeded single-elimination playoff bracket with automatic byes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seeds": {"type": "array", "items": {"type": "string"}, "description": "Teams ordered best seed to worst."},
            },
            "required": ["seeds"],
        },
    },
    {
        "name": "audit_group_fairness",
        "description": "Measure mean rating spread, balance variance, and regional clash count across drawn groups.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "groups": {"type": "object", "description": "Map of group label -> list of team dicts."},
            },
            "required": ["groups"],
        },
    },
]


def _group_labels(count: int) -> list[str]:
    return [f"Group {chr(65 + i)}" for i in range(count)]


def audit_group_fairness(groups: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Compute strength-balance spread and intra-group regional clash metrics."""
    if not groups:
        raise ValueError("groups cannot be empty.")
    summaries: dict[str, dict[str, Any]] = {}
    means: list[float] = []
    total_clashes = 0
    for gname, members in sorted(groups.items()):
        ratings = [float(t.get("rating", 1500.0)) for t in members]
        mean_r = sum(ratings) / max(1, len(ratings))
        means.append(mean_r)
        reg_counts = Counter(str(t.get("region", "")).strip() for t in members if str(t.get("region", "")).strip())
        clashes = sum(cnt - 1 for cnt in reg_counts.values() if cnt > 1)
        total_clashes += clashes
        summaries[gname] = {
            "team_count": len(members),
            "mean_rating": round(mean_r, 2),
            "region_clashes": clashes,
        }
    spread = (max(means) - min(means)) if means else 0.0
    overall = sum(means) / max(1, len(means))
    variance = sum((m - overall) ** 2 for m in means) / max(1, len(means))
    return {
        "group_count": len(groups),
        "mean_rating_spread": round(spread, 2),
        "mean_rating_std_dev": round(variance ** 0.5, 2),
        "total_region_clashes": total_clashes,
        "region_clean": total_clashes == 0,
        "groups": summaries,
    }


def draw_league_groups(
    teams: list[dict[str, Any]],
    group_count: int = 2,
    method: str = "snake",
    seed: int = 42,
) -> dict[str, Any]:
    """Draw balanced groups using snake seeding or randomized pot draws minimizing region clashes."""
    if group_count < 2 or group_count > 16:
        raise ValueError("group_count must be between 2 and 16.")
    if len(teams) < group_count:
        raise ValueError("Number of teams must be >= group_count.")
    algo = method.strip().lower()
    if algo not in ("snake", "pot_random"):
        raise ValueError("method must be 'snake' or 'pot_random'.")

    clean_teams = [
        {
            "name": str(t["name"]).strip(),
            "rating": float(t.get("rating", 1500.0)),
            "region": str(t.get("region", "")).strip(),
        }
        for t in teams
    ]
    names = [t["name"] for t in clean_teams]
    if any(not n for n in names) or len(set(names)) != len(names):
        raise ValueError("Team names must be non-empty and unique.")

    ordered = sorted(clean_teams, key=lambda t: (-t["rating"], t["name"]))
    labels = _group_labels(group_count)
    groups: dict[str, list[dict[str, Any]]] = {lbl: [] for lbl in labels}

    if algo == "snake":
        for idx, team in enumerate(ordered):
            pot = idx // group_count
            pos = idx % group_count
            g_idx = pos if pot % 2 == 0 else (group_count - 1 - pos)
            groups[labels[g_idx]].append(team)
    else:
        rng = random.Random(seed)
        pots = [ordered[i : i + group_count] for i in range(0, len(ordered), group_count)]
        best_groups: dict[str, list[dict[str, Any]]] | None = None
        best_clashes = 10**9
        for _ in range(40):
            cand: dict[str, list[dict[str, Any]]] = {lbl: [] for lbl in labels}
            for pot in pots:
                slot_order = labels[:]
                rng.shuffle(slot_order)
                for team, lbl in zip(pot, slot_order):
                    cand[lbl].append(team)
            clashes = audit_group_fairness(cand)["total_region_clashes"]
            if clashes < best_clashes:
                best_clashes = clashes
                best_groups = cand
                if clashes == 0:
                    break
        groups = best_groups or groups

    fairness = audit_group_fairness(groups)
    return {
        "method": algo,
        "seed": seed,
        "group_count": group_count,
        "team_count": len(clean_teams),
        "groups": groups,
        "fairness": fairness,
    }


def _mini_league_points(subset: list[str], matches: list[dict[str, Any]], win_pts: int, draw_pts: int) -> dict[str, int]:
    sub_set = set(subset)
    pts = {t: 0 for t in subset}
    for m in matches:
        a, b = str(m["a"]), str(m["b"])
        if a not in sub_set or b not in sub_set:
            continue
        sa, sb = int(m["score_a"]), int(m["score_b"])
        if sa > sb:
            pts[a] += win_pts
        elif sb > sa:
            pts[b] += win_pts
        else:
            pts[a] += draw_pts
            pts[b] += draw_pts
    return pts


def resolve_group_tiebreaks(
    teams: list[str],
    matches: list[dict[str, Any]],
    win_points: int = 3,
    draw_points: int = 1,
) -> dict[str, Any]:
    """Compute standings resolving ties by head-to-head mini-league, map diff, and wins."""
    if len(teams) < 2:
        raise ValueError("At least 2 teams are required.")
    stats: dict[str, dict[str, Any]] = {
        t: {"team": t, "points": 0, "wins": 0, "draws": 0, "losses": 0, "maps_for": 0, "maps_against": 0}
        for t in teams
    }
    for m in matches:
        a, b = str(m["a"]), str(m["b"])
        if a not in stats or b not in stats:
            raise ValueError(f"Unknown team in match: {a!r} vs {b!r}")
        sa, sb = int(m["score_a"]), int(m["score_b"])
        stats[a]["maps_for"] += sa
        stats[a]["maps_against"] += sb
        stats[b]["maps_for"] += sb
        stats[b]["maps_against"] += sa
        if sa > sb:
            stats[a]["wins"] += 1
            stats[b]["losses"] += 1
            stats[a]["points"] += win_points
        elif sb > sa:
            stats[b]["wins"] += 1
            stats[a]["losses"] += 1
            stats[b]["points"] += win_points
        else:
            stats[a]["draws"] += 1
            stats[b]["draws"] += 1
            stats[a]["points"] += draw_points
            stats[b]["points"] += draw_points

    by_pts: dict[int, list[str]] = {}
    for t, st in stats.items():
        st["map_diff"] = st["maps_for"] - st["maps_against"]
        by_pts.setdefault(st["points"], []).append(t)

    ordered: list[dict[str, Any]] = []
    unresolved_ties: list[list[str]] = []
    for pts in sorted(by_pts.keys(), reverse=True):
        group = by_pts[pts]
        if len(group) == 1:
            ordered.append(stats[group[0]])
            continue
        h2h = _mini_league_points(group, matches, win_points, draw_points)
        for t in group:
            stats[t]["h2h_points"] = h2h[t]
        group_sorted = sorted(
            group,
            key=lambda t: (-h2h[t], -stats[t]["map_diff"], -stats[t]["maps_for"], -stats[t]["wins"], t),
        )
        # Flag teams still deadlocked on h2h, map_diff, and maps_for.
        sigs: dict[tuple[int, int, int], list[str]] = {}
        for t in group_sorted:
            sig = (h2h[t], stats[t]["map_diff"], stats[t]["maps_for"])
            sigs.setdefault(sig, []).append(t)
        for tied_list in sigs.values():
            if len(tied_list) > 1:
                unresolved_ties.append(tied_list)
        ordered.extend(stats[t] for t in group_sorted)

    for rank, row in enumerate(ordered, start=1):
        row["rank"] = rank
        row.setdefault("h2h_points", 0)
    return {
        "team_count": len(teams),
        "match_count": len(matches),
        "standings": ordered,
        "unresolved_ties": unresolved_ties,
        "needs_tiebreaker_match": bool(unresolved_ties),
    }


def _standard_seed_order(bracket_size: int) -> list[int]:
    if bracket_size == 1:
        return [1]
    prev = _standard_seed_order(bracket_size // 2)
    out: list[int] = []
    for s in prev:
        out.append(s)
        out.append(bracket_size + 1 - s)
    return out


def project_playoff_bracket(seeds: list[str]) -> dict[str, Any]:
    """Generate a standard 1-vs-N single-elimination bracket with automatic bye handling."""
    clean = [str(s).strip() for s in seeds if str(s).strip()]
    if len(clean) < 2:
        raise ValueError("At least 2 seeded teams are required.")
    size = 1 << math.ceil(math.log2(len(clean)))
    order = _standard_seed_order(size)
    slots = [clean[idx - 1] if idx <= len(clean) else "BYE" for idx in order]

    round_names = {2: "Grand Final", 4: "Semifinals", 8: "Quarterfinals", 16: "Round of 16", 32: "Round of 32"}
    rounds: list[dict[str, Any]] = []
    current_slots = slots
    round_num = 1
    while len(current_slots) >= 2:
        r_size = len(current_slots)
        r_name = round_names.get(r_size, f"Round of {r_size}")
        matches: list[dict[str, Any]] = []
        next_slots: list[str] = []
        for i in range(0, r_size, 2):
            a, b = current_slots[i], current_slots[i + 1]
            match_id = f"R{round_num}M{i // 2 + 1}"
            is_bye = a == "BYE" or b == "BYE"
            winner = (b if a == "BYE" else a) if is_bye else f"Winner({match_id})"
            matches.append({"id": match_id, "team_a": a, "team_b": b, "is_bye": is_bye, "advances": winner})
            next_slots.append(winner)
        rounds.append({"round": round_num, "name": r_name, "matches": matches})
        current_slots = next_slots
        round_num += 1

    return {
        "team_count": len(clean),
        "bracket_size": size,
        "bye_count": size - len(clean),
        "round_count": len(rounds),
        "rounds": rounds,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding bracket seeding function."""
    args = arguments or {}
    if name == "draw_league_groups":
        return draw_league_groups(
            teams=list(args["teams"]),
            group_count=int(args.get("group_count", 2)),
            method=str(args.get("method", "snake")),
            seed=int(args.get("seed", 42)),
        )
    if name == "resolve_group_tiebreaks":
        return resolve_group_tiebreaks(
            teams=list(args["teams"]),
            matches=list(args["matches"]),
            win_points=int(args.get("win_points", 3)),
            draw_points=int(args.get("draw_points", 1)),
        )
    if name == "project_playoff_bracket":
        return project_playoff_bracket(seeds=list(args["seeds"]))
    if name == "audit_group_fairness":
        return audit_group_fairness(groups=dict(args["groups"]))
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Esports & League Seeding & Tiebreak Lab CLI")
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
