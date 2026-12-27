"""Pure-Python Swiss-system, Round-Robin (Berger), tiebreaker standings, and Elo rating engine."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-elo-tourney-mgr"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_round_robin",
        "description": "Generate a Berger circle-method Round-Robin schedule with automatic bye handling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "players": {"type": "array", "items": {"type": "string"}, "description": "Unique player/team names."},
                "double_round": {"type": "boolean", "description": "Generate home-and-away return legs (default false)."},
            },
            "required": ["players"],
        },
    },
    {
        "name": "generate_swiss_pairings",
        "description": "Generate next-round Swiss-system pairings maximizing score proximity and avoiding rematches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "players": {"type": "array", "items": {"type": "string"}, "description": "Player names."},
                "matches": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Completed matches: {a, b, score_a, score_b? or bye?}.",
                },
                "ratings": {"type": "object", "description": "Optional seed ratings for initial tiebreak ordering."},
                "round_number": {"type": "integer", "description": "Optional explicit round number."},
            },
            "required": ["players"],
        },
    },
    {
        "name": "compute_standings",
        "description": "Compute tournament standings with points, W/D/L, Buchholz, and Sonneborn-Berger tiebreakers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "players": {"type": "array", "items": {"type": "string"}, "description": "Player names."},
                "matches": {"type": "array", "items": {"type": "object"}, "description": "Completed match records."},
                "win_points": {"type": "number", "description": "Points per win (default 1.0)."},
                "draw_points": {"type": "number", "description": "Points per draw (default 0.5)."},
                "bye_points": {"type": "number", "description": "Points per bye (default 1.0)."},
            },
            "required": ["players"],
        },
    },
    {
        "name": "update_elo_ratings",
        "description": "Update Elo ratings across a batch of matches with expected scores, deltas, and upset flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ratings": {"type": "object", "description": "Map of player -> current Elo rating."},
                "matches": {"type": "array", "items": {"type": "object"}, "description": "List of {a, b, score_a}."},
                "k_factor": {"type": "number", "description": "Elo K-factor (default 32)."},
                "default_rating": {"type": "number", "description": "Rating for unlisted players (default 1500)."},
            },
            "required": ["ratings", "matches"],
        },
    },
]


def _validate_players(players: list[str]) -> list[str]:
    clean = [str(p).strip() for p in players]
    if len(clean) < 2:
        raise ValueError("At least 2 players are required.")
    if any(not p for p in clean):
        raise ValueError("Player names cannot be empty.")
    if len(set(clean)) != len(clean):
        raise ValueError("Player names must be unique.")
    return clean


def generate_round_robin(players: list[str], double_round: bool = False) -> dict[str, Any]:
    """Build a Berger circle-method Round-Robin schedule."""
    roster = _validate_players(players)
    has_bye = len(roster) % 2 == 1
    circle = roster + (["__BYE__"] if has_bye else [])
    n = len(circle)
    num_rounds = n - 1
    rounds: list[dict[str, Any]] = []
    rotating = circle[:]

    for rnd in range(1, num_rounds + 1):
        pairings: list[dict[str, Any]] = []
        byes: list[str] = []
        for i in range(n // 2):
            p1 = rotating[i]
            p2 = rotating[n - 1 - i]
            if rnd % 2 == 0:
                p1, p2 = p2, p1
            if p1 == "__BYE__":
                byes.append(p2)
            elif p2 == "__BYE__":
                byes.append(p1)
            else:
                pairings.append({"board": len(pairings) + 1, "home": p1, "away": p2})
        rounds.append({"round": rnd, "pairings": pairings, "byes": byes})
        # Rotate all except index 0.
        rotating = [rotating[0]] + [rotating[-1]] + rotating[1:-1]

    if double_round:
        mirror_rounds: list[dict[str, Any]] = []
        for r_info in rounds:
            mirror_rounds.append(
                {
                    "round": r_info["round"] + num_rounds,
                    "pairings": [
                        {"board": m["board"], "home": m["away"], "away": m["home"]}
                        for m in r_info["pairings"]
                    ],
                    "byes": list(r_info["byes"]),
                }
            )
        rounds.extend(mirror_rounds)

    total_matches = sum(len(r["pairings"]) for r in rounds)
    return {
        "format": "double_round_robin" if double_round else "single_round_robin",
        "player_count": len(roster),
        "round_count": len(rounds),
        "total_matches": total_matches,
        "rounds": rounds,
    }


def _normalize_match_scores(match: dict[str, Any]) -> tuple[str, str | None, float, float]:
    p_a = str(match.get("a", match.get("home", ""))).strip()
    if match.get("bye", False) or match.get("b") is None:
        return p_a, None, 1.0, 0.0
    p_b = str(match.get("b", match.get("away", ""))).strip()
    score_a = float(match["score_a"])
    if score_a < 0.0 or score_a > 1.0:
        raise ValueError(f"score_a must be in [0, 1], got {score_a}.")
    score_b = float(match["score_b"]) if "score_b" in match and match["score_b"] is not None else (1.0 - score_a)
    return p_a, p_b, score_a, score_b


def compute_standings(
    players: list[str],
    matches: list[dict[str, Any]] | None = None,
    win_points: float = 1.0,
    draw_points: float = 0.5,
    bye_points: float = 1.0,
) -> dict[str, Any]:
    """Compute standings with points, W/D/L, Buchholz, and Sonneborn-Berger tiebreakers."""
    roster = _validate_players(players)
    stats: dict[str, dict[str, Any]] = {
        p: {
            "player": p,
            "points": 0.0,
            "wins": 0,
            "draws": 0,
            "losses": 0,
            "byes": 0,
            "played": 0,
            "opponents": [],
            "results": [],
        }
        for p in roster
    }
    for m in matches or []:
        pa, pb, sa, sb = _normalize_match_scores(m)
        if pa not in stats:
            raise ValueError(f"Unknown player in match: {pa!r}")
        if pb is None:
            stats[pa]["byes"] += 1
            stats[pa]["points"] += bye_points
            continue
        if pb not in stats:
            raise ValueError(f"Unknown player in match: {pb!r}")
        stats[pa]["played"] += 1
        stats[pb]["played"] += 1
        stats[pa]["opponents"].append(pb)
        stats[pb]["opponents"].append(pa)
        stats[pa]["results"].append((pb, sa))
        stats[pb]["results"].append((pa, sb))
        if sa > sb:
            stats[pa]["wins"] += 1
            stats[pb]["losses"] += 1
            stats[pa]["points"] += win_points
        elif sb > sa:
            stats[pb]["wins"] += 1
            stats[pa]["losses"] += 1
            stats[pb]["points"] += win_points
        else:
            stats[pa]["draws"] += 1
            stats[pb]["draws"] += 1
            stats[pa]["points"] += draw_points
            stats[pb]["points"] += draw_points

    standings_list: list[dict[str, Any]] = []
    for p in roster:
        st = stats[p]
        buchholz = sum(stats[opp]["points"] for opp in st["opponents"])
        sb_score = 0.0
        for opp, res in st["results"]:
            if res > 0.5:
                sb_score += stats[opp]["points"]
            elif res == 0.5:
                sb_score += stats[opp]["points"] * 0.5
        standings_list.append(
            {
                "player": p,
                "points": round(st["points"], 3),
                "played": st["played"],
                "wins": st["wins"],
                "draws": st["draws"],
                "losses": st["losses"],
                "byes": st["byes"],
                "buchholz": round(buchholz, 3),
                "sonneborn_berger": round(sb_score, 3),
            }
        )

    standings_list.sort(
        key=lambda row: (-row["points"], -row["buchholz"], -row["sonneborn_berger"], -row["wins"], row["player"])
    )
    for rank, row in enumerate(standings_list, start=1):
        row["rank"] = rank
    return {
        "player_count": len(roster),
        "match_count": len(matches or []),
        "standings": standings_list,
    }


def _find_swiss_matching(
    ordered: list[str],
    played_pairs: set[frozenset[str]],
    allow_rematch: bool = False,
) -> list[tuple[str, str]] | None:
    if not ordered:
        return []
    first = ordered[0]
    for idx in range(1, len(ordered)):
        opp = ordered[idx]
        if not allow_rematch and frozenset((first, opp)) in played_pairs:
            continue
        rest = ordered[1:idx] + ordered[idx + 1 :]
        sub = _find_swiss_matching(rest, played_pairs, allow_rematch=allow_rematch)
        if sub is not None:
            return [(first, opp)] + sub
    return None


def generate_swiss_pairings(
    players: list[str],
    matches: list[dict[str, Any]] | None = None,
    ratings: dict[str, float] | None = None,
    round_number: int | None = None,
) -> dict[str, Any]:
    """Compute next-round Swiss-system pairings minimizing rematches."""
    roster = _validate_players(players)
    history = matches or []
    played_pairs: set[frozenset[str]] = set()
    bye_counts: dict[str, int] = {p: 0 for p in roster}
    white_balance: dict[str, int] = {p: 0 for p in roster}
    for m in history:
        pa, pb, _, _ = _normalize_match_scores(m)
        if pb is None:
            if pa in bye_counts:
                bye_counts[pa] += 1
        else:
            played_pairs.add(frozenset((pa, pb)))
            if pa in white_balance:
                white_balance[pa] += 1
            if pb in white_balance:
                white_balance[pb] -= 1

    standings_info = compute_standings(roster, history)
    score_map = {row["player"]: row["points"] for row in standings_info["standings"]}
    rating_map = {p: float((ratings or {}).get(p, 1500.0)) for p in roster}
    ordered = sorted(roster, key=lambda p: (-score_map[p], -rating_map[p], p))

    bye_player: str | None = None
    active = ordered[:]
    if len(active) % 2 == 1:
        # Lowest-ranked player with fewest previous byes gets the bye.
        bye_candidates = sorted(active, key=lambda p: (bye_counts[p], score_map[p], rating_map[p], p))
        bye_player = bye_candidates[0]
        active.remove(bye_player)

    rematch_used = False
    pairs = _find_swiss_matching(active, played_pairs, allow_rematch=False)
    if pairs is None:
        pairs = _find_swiss_matching(active, played_pairs, allow_rematch=True)
        rematch_used = True
    assert pairs is not None

    pairings: list[dict[str, Any]] = []
    for board, (p1, p2) in enumerate(pairs, start=1):
        # Balance first/second seat assignment across rounds.
        if white_balance[p1] > white_balance[p2]:
            home, away = p2, p1
        else:
            home, away = p1, p2
        pairings.append(
            {
                "board": board,
                "a": home,
                "b": away,
                "score_a": score_map[home],
                "score_b": score_map[away],
                "is_rematch": frozenset((home, away)) in played_pairs,
            }
        )
    inferred_round = round_number if round_number is not None else (
        max(1, (len(history) // max(1, len(roster) // 2)) + 1)
    )
    return {
        "round": inferred_round,
        "pairings": pairings,
        "bye": bye_player,
        "rematch_required": rematch_used,
        "standings_snapshot": standings_info["standings"],
    }


def update_elo_ratings(
    ratings: dict[str, float],
    matches: list[dict[str, Any]],
    k_factor: float = 32.0,
    default_rating: float = 1500.0,
) -> dict[str, Any]:
    """Batch-update Elo ratings and report expected scores, deltas, and upsets."""
    if k_factor <= 0:
        raise ValueError("k_factor must be positive.")
    current: dict[str, float] = {str(k): float(v) for k, v in ratings.items()}
    history: list[dict[str, Any]] = []
    upsets: list[dict[str, Any]] = []
    for idx, m in enumerate(matches, start=1):
        pa, pb, sa, sb = _normalize_match_scores(m)
        if pb is None:
            continue
        ra = current.get(pa, default_rating)
        rb = current.get(pb, default_rating)
        ea = 1.0 / (1.0 + 10.0 ** ((rb - ra) / 400.0))
        eb = 1.0 - ea
        da = k_factor * (sa - ea)
        db = k_factor * (sb - eb)
        new_ra = round(ra + da, 2)
        new_rb = round(rb + db, 2)
        current[pa] = new_ra
        current[pb] = new_rb
        is_upset = (sa > sb and ra + 75 < rb) or (sb > sa and rb + 75 < ra)
        rec = {
            "match_index": idx,
            "a": pa,
            "b": pb,
            "score_a": sa,
            "expected_a": round(ea, 4),
            "delta_a": round(da, 2),
            "delta_b": round(db, 2),
            "rating_a_after": new_ra,
            "rating_b_after": new_rb,
            "upset": is_upset,
        }
        history.append(rec)
        if is_upset:
            upsets.append(rec)
    leaderboard = sorted(
        [{"player": p, "rating": round(r, 2)} for p, r in current.items()],
        key=lambda x: (-x["rating"], x["player"]),
    )
    return {
        "k_factor": k_factor,
        "updated_ratings": {k: round(v, 2) for k, v in current.items()},
        "leaderboard": leaderboard,
        "match_updates": history,
        "upsets": upsets,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding tournament engine function."""
    args = arguments or {}
    if name == "generate_round_robin":
        return generate_round_robin(
            players=list(args["players"]),
            double_round=bool(args.get("double_round", False)),
        )
    if name == "generate_swiss_pairings":
        return generate_swiss_pairings(
            players=list(args["players"]),
            matches=args.get("matches"),
            ratings=args.get("ratings"),
            round_number=args.get("round_number"),
        )
    if name == "compute_standings":
        return compute_standings(
            players=list(args["players"]),
            matches=args.get("matches"),
            win_points=float(args.get("win_points", 1.0)),
            draw_points=float(args.get("draw_points", 0.5)),
            bye_points=float(args.get("bye_points", 1.0)),
        )
    if name == "update_elo_ratings":
        return update_elo_ratings(
            ratings=dict(args["ratings"]),
            matches=list(args["matches"]),
            k_factor=float(args.get("k_factor", 32.0)),
            default_rating=float(args.get("default_rating", 1500.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Swiss & Round-Robin Tournament Engine CLI")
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
