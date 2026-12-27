"""Pure-Python multi-game PGN parser, ECO opening stats, player scorecard, and Markdown reporter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-chess-pgn-stats"

RESULT_TOKENS = {"1-0", "0-1", "1/2-1/2", "*"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_pgn_collection",
        "description": "Parse a multi-game PGN string into headers, move counts, results, and phase metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pgn_text": {"type": "string", "description": "One or more PGN games concatenated together."},
            },
            "required": ["pgn_text"],
        },
    },
    {
        "name": "analyze_opening_stats",
        "description": "Aggregate ECO/opening frequencies, White/Draw/Black rates, and flag weak repertoire lines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pgn_text": {"type": "string"},
                "min_games_for_gap": {"type": "integer", "description": "Minimum games to flag a low-score opening (default 2)."},
            },
            "required": ["pgn_text"],
        },
    },
    {
        "name": "compute_player_report",
        "description": "Generate White/Black splits, score %, termination mix, and length histogram for a player.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pgn_text": {"type": "string"},
                "player": {"type": "string", "description": "Exact player name (case-insensitive)."},
            },
            "required": ["pgn_text", "player"],
        },
    },
    {
        "name": "render_stats_markdown",
        "description": "Render an opening statistics report as a concise Markdown dashboard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pgn_text": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["pgn_text"],
        },
    },
]


def _extract_moves(movetext: str) -> list[str]:
    no_comments = re.sub(r"\{[^}]*\}", " ", movetext)
    no_semi = re.sub(r";[^\n]*", " ", no_comments)
    cleaned = no_semi
    while "(" in cleaned and ")" in cleaned:
        updated = re.sub(r"\([^()]*\)", " ", cleaned)
        if updated == cleaned:
            break
        cleaned = updated
    moves: list[str] = []
    for tok in cleaned.split():
        if tok in RESULT_TOKENS:
            continue
        if re.fullmatch(r"\d+\.+", tok) or re.fullmatch(r"\$\d+", tok):
            continue
        stripped = re.sub(r"^\d+\.+", "", tok)
        if stripped:
            moves.append(stripped)
    return moves


def _split_games(pgn_text: str) -> list[dict[str, Any]]:
    lines = pgn_text.replace("\r\n", "\n").split("\n")
    games: list[dict[str, Any]] = []
    headers: dict[str, str] = {}
    body: list[str] = []
    in_body = False

    def flush() -> None:
        if not headers and not any(ln.strip() for ln in body):
            return
        mv_text = " ".join(body)
        moves = _extract_moves(mv_text)
        res = headers.get("Result", "*")
        if res == "*":
            for tok in reversed(mv_text.split()):
                if tok in RESULT_TOKENS:
                    res = tok
                    break
        plies = len(moves)
        full_moves = (plies + 1) // 2
        ended_checkmate = bool(moves and moves[-1].endswith("#"))
        opening_plies = min(plies, 20)
        middlegame_plies = max(0, min(plies, 80) - 20)
        endgame_plies = max(0, plies - 80)
        games.append(
            {
                "event": headers.get("Event", "Unknown"),
                "white": headers.get("White", "Unknown"),
                "black": headers.get("Black", "Unknown"),
                "eco": headers.get("ECO", "???"),
                "opening": headers.get("Opening", "Unspecified"),
                "result": res,
                "termination": "checkmate" if ended_checkmate else headers.get("Termination", "normal").lower(),
                "ply_count": plies,
                "full_moves": full_moves,
                "phases": {
                    "opening_plies": opening_plies,
                    "middlegame_plies": middlegame_plies,
                    "endgame_plies": endgame_plies,
                },
                "first_moves": moves[:6],
            }
        )

    for line in lines:
        s = line.strip()
        m = re.fullmatch(r'\[([A-Za-z0-9_]+)\s+"([^"]*)"\]', s)
        if m:
            if in_body:
                flush()
                headers = {}
                body = []
                in_body = False
            headers[m.group(1)] = m.group(2)
        elif s:
            in_body = True
            body.append(s)
    flush()
    return games


def parse_pgn_collection(pgn_text: str) -> dict[str, Any]:
    """Parse one or more PGN games into structured analytics records."""
    if not pgn_text.strip():
        raise ValueError("pgn_text cannot be empty.")
    games = _split_games(pgn_text)
    if not games:
        raise ValueError("No valid PGN games detected.")
    results = Counter(g["result"] for g in games)
    avg_moves = round(sum(g["full_moves"] for g in games) / len(games), 2)
    return {
        "game_count": len(games),
        "result_counts": dict(results),
        "average_full_moves": avg_moves,
        "games": games,
    }


def _length_bucket(full_moves: int) -> str:
    if full_moves <= 20:
        return "01-20"
    if full_moves <= 40:
        return "21-40"
    if full_moves <= 60:
        return "41-60"
    return "61+"


def analyze_opening_stats(pgn_text: str, min_games_for_gap: int = 2) -> dict[str, Any]:
    """Aggregate ECO and opening win/draw/loss splits and identify weak lines."""
    parsed = parse_pgn_collection(pgn_text)
    buckets: dict[tuple[str, str], dict[str, Any]] = defaultdict(
        lambda: {"games": 0, "white_wins": 0, "draws": 0, "black_wins": 0, "total_moves": 0}
    )
    length_hist: Counter[str] = Counter()
    for g in parsed["games"]:
        key = (g["eco"], g["opening"])
        b = buckets[key]
        b["games"] += 1
        b["total_moves"] += g["full_moves"]
        if g["result"] == "1-0":
            b["white_wins"] += 1
        elif g["result"] == "0-1":
            b["black_wins"] += 1
        elif g["result"] == "1/2-1/2":
            b["draws"] += 1
        length_hist[_length_bucket(g["full_moves"])] += 1

    rows: list[dict[str, Any]] = []
    repertoire_gaps: list[str] = []
    for (eco, name), b in buckets.items():
        cnt = b["games"]
        white_score = (b["white_wins"] + 0.5 * b["draws"]) / cnt
        row = {
            "eco": eco,
            "opening": name,
            "games": cnt,
            "white_wins": b["white_wins"],
            "draws": b["draws"],
            "black_wins": b["black_wins"],
            "white_score_pct": round(white_score * 100.0, 1),
            "avg_moves": round(b["total_moves"] / cnt, 1),
        }
        rows.append(row)
        if cnt >= min_games_for_gap and white_score < 0.35:
            repertoire_gaps.append(f"{eco} {name} (white score {row['white_score_pct']}%)")

    rows.sort(key=lambda r: (-r["games"], -r["white_score_pct"], r["eco"]))
    return {
        "total_games": parsed["game_count"],
        "unique_openings": len(rows),
        "average_moves": parsed["average_full_moves"],
        "length_histogram": dict(sorted(length_hist.items())),
        "openings": rows,
        "repertoire_gaps": repertoire_gaps,
    }


def compute_player_report(pgn_text: str, player: str) -> dict[str, Any]:
    """Build a White/Black split scorecard for a single player."""
    target = player.strip().lower()
    if not target:
        raise ValueError("player name cannot be empty.")
    parsed = parse_pgn_collection(pgn_text)
    stats = {
        "white": {"games": 0, "wins": 0, "draws": 0, "losses": 0},
        "black": {"games": 0, "wins": 0, "draws": 0, "losses": 0},
    }
    terminations: Counter[str] = Counter()
    total_moves = 0
    matched = 0
    for g in parsed["games"]:
        is_w = g["white"].strip().lower() == target
        is_b = g["black"].strip().lower() == target
        if not (is_w or is_b):
            continue
        matched += 1
        total_moves += g["full_moves"]
        terminations[g["termination"]] += 1
        side = "white" if is_w else "black"
        stats[side]["games"] += 1
        res = g["result"]
        if res == "1/2-1/2":
            stats[side]["draws"] += 1
        elif (is_w and res == "1-0") or (is_b and res == "0-1"):
            stats[side]["wins"] += 1
        elif res in ("1-0", "0-1"):
            stats[side]["losses"] += 1

    def score_pct(bucket: dict[str, int]) -> float:
        if bucket["games"] == 0:
            return 0.0
        return round(((bucket["wins"] + 0.5 * bucket["draws"]) / bucket["games"]) * 100.0, 1)

    total_wins = stats["white"]["wins"] + stats["black"]["wins"]
    total_draws = stats["white"]["draws"] + stats["black"]["draws"]
    total_losses = stats["white"]["losses"] + stats["black"]["losses"]
    overall_pct = round(((total_wins + 0.5 * total_draws) / max(1, matched)) * 100.0, 1) if matched else 0.0
    return {
        "player": player,
        "games_played": matched,
        "wins": total_wins,
        "draws": total_draws,
        "losses": total_losses,
        "overall_score_pct": overall_pct,
        "average_moves": round(total_moves / max(1, matched), 1) if matched else 0.0,
        "as_white": {**stats["white"], "score_pct": score_pct(stats["white"])},
        "as_black": {**stats["black"], "score_pct": score_pct(stats["black"])},
        "terminations": dict(terminations),
    }


def render_stats_markdown(pgn_text: str, title: str = "Chess PGN Opening Report") -> dict[str, Any]:
    """Render aggregated opening stats as a Markdown summary table."""
    stats = analyze_opening_stats(pgn_text)
    lines = [
        f"# {title}",
        "",
        f"- Total games: **{stats['total_games']}**",
        f"- Unique openings: **{stats['unique_openings']}**",
        f"- Average length: **{stats['average_moves']}** moves",
        "",
        "| ECO | Opening | Games | W / D / L | White Score | Avg Moves |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in stats["openings"]:
        wdl = f"{row['white_wins']} / {row['draws']} / {row['black_wins']}"
        lines.append(f"| {row['eco']} | {row['opening']} | {row['games']} | {wdl} | {row['white_score_pct']}% | {row['avg_moves']} |")
    return {"title": title, "total_games": stats["total_games"], "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding PGN stats function."""
    args = arguments or {}
    if name == "parse_pgn_collection":
        return parse_pgn_collection(pgn_text=str(args["pgn_text"]))
    if name == "analyze_opening_stats":
        return analyze_opening_stats(
            pgn_text=str(args["pgn_text"]),
            min_games_for_gap=int(args.get("min_games_for_gap", 2)),
        )
    if name == "compute_player_report":
        return compute_player_report(pgn_text=str(args["pgn_text"]), player=str(args["player"]))
    if name == "render_stats_markdown":
        return render_stats_markdown(
            pgn_text=str(args["pgn_text"]),
            title=str(args.get("title", "Chess PGN Opening Report")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chess PGN Opening, Accuracy & Phase Stats CLI")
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
