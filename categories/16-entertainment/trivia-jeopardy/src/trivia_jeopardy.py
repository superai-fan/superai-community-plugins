"""Pure-Python category-grid trivia board validator, score ledger engine, wager advisor, and HTML exporter."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-trivia-jeopardy"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_trivia_board",
        "description": "Validate a multi-category value-grid trivia board for completeness, monotonic values, and Daily Doubles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "categories": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {name, clues: [{value, prompt, answer, daily_double?}]}.",
                },
            },
            "required": ["categories"],
        },
    },
    {
        "name": "score_game_ledger",
        "description": "Replay quiz-show scoring events (correct/wrong/pass/wager) across teams and produce standings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "teams": {"type": "array", "items": {"type": "string"}},
                "events": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {team, value, outcome: 'correct'|'wrong'|'pass', wager?}.",
                },
            },
            "required": ["teams", "events"],
        },
    },
    {
        "name": "recommend_final_wager",
        "description": "Compute strategic final-round wager bounds (cover bet, lockout status, safe range) from team scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scores": {"type": "object", "description": "Map of team -> current score."},
                "player": {"type": "string", "description": "Team name to advise."},
            },
            "required": ["scores", "player"],
        },
    },
    {
        "name": "export_board_html",
        "description": "Render a category-grid trivia board as standalone zero-CDN HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "categories": {"type": "array", "items": {"type": "object"}},
                "answered_keys": {"type": "array", "items": {"type": "string"}, "description": "List of 'cat_idx:row_idx' already played."},
                "title": {"type": "string"},
            },
            "required": ["categories"],
        },
    },
]


def validate_trivia_board(categories: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit category-grid trivia board completeness, value order, and Daily Double placement."""
    if not categories:
        raise ValueError("categories list cannot be empty.")
    issues: list[dict[str, str]] = []
    seen_cats: set[str] = set()
    seen_prompts: set[str] = set()
    row_counts: set[int] = set()
    daily_doubles = 0
    total_clues = 0
    total_pool_value = 0

    for ci, cat in enumerate(categories):
        name = str(cat.get("name", "")).strip()
        if not name:
            issues.append({"severity": "error", "code": "empty_category", "message": f"Category #{ci + 1} has empty name."})
        elif name.lower() in seen_cats:
            issues.append({"severity": "error", "code": "duplicate_category", "message": f"Duplicate category '{name}'."})
        seen_cats.add(name.lower())

        clues = list(cat.get("clues", []) or [])
        row_counts.add(len(clues))
        prev_val = -1
        for ri, clue in enumerate(clues):
            total_clues += 1
            val = int(clue.get("value", 0))
            prompt = str(clue.get("prompt", "")).strip()
            answer = str(clue.get("answer", "")).strip()
            if val <= 0:
                issues.append({"severity": "error", "code": "invalid_value", "message": f"{name}[{ri}] value must be > 0."})
            elif val <= prev_val:
                issues.append({"severity": "warning", "code": "non_increasing_value", "message": f"{name}[{ri}] value ({val}) does not exceed previous ({prev_val})."})
            prev_val = val
            total_pool_value += max(0, val)
            if not prompt:
                issues.append({"severity": "error", "code": "empty_prompt", "message": f"{name}[{ri}] missing prompt."})
            elif prompt.lower() in seen_prompts:
                issues.append({"severity": "warning", "code": "duplicate_prompt", "message": f"Duplicate clue prompt in '{name}'."})
            seen_prompts.add(prompt.lower())
            if not answer:
                issues.append({"severity": "error", "code": "empty_answer", "message": f"{name}[{ri}] missing answer."})
            if bool(clue.get("daily_double", False)):
                daily_doubles += 1

    if len(row_counts) > 1:
        issues.append({"severity": "warning", "code": "uneven_grid", "message": f"Categories have uneven clue counts: {sorted(row_counts)}."})
    if daily_doubles > 2:
        issues.append({"severity": "warning", "code": "many_daily_doubles", "message": f"Board has {daily_doubles} Daily Doubles (typical max is 2)."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "category_count": len(categories),
        "total_clues": total_clues,
        "daily_double_count": daily_doubles,
        "total_board_value": total_pool_value,
        "issues": issues,
    }


def score_game_ledger(teams: list[str], events: list[dict[str, Any]]) -> dict[str, Any]:
    """Replay quiz-show buzz/wager events and compute final team standings."""
    if not teams:
        raise ValueError("teams list cannot be empty.")
    stats: dict[str, dict[str, Any]] = {
        str(t): {"team": str(t), "score": 0, "correct": 0, "wrong": 0, "passes": 0, "streak": 0, "max_streak": 0}
        for t in teams
    }
    ledger: list[dict[str, Any]] = []
    for idx, ev in enumerate(events, start=1):
        team = str(ev.get("team", "")).strip()
        if team not in stats:
            raise ValueError(f"Unknown team in event #{idx}: {team!r}")
        outcome = str(ev.get("outcome", "pass")).strip().lower()
        stake = int(ev["wager"]) if ev.get("wager") is not None else int(ev.get("value", 0))
        if stake < 0:
            raise ValueError(f"Event #{idx} wager/value cannot be negative.")
        st = stats[team]
        if outcome == "correct":
            st["score"] += stake
            st["correct"] += 1
            st["streak"] += 1
            st["max_streak"] = max(st["max_streak"], st["streak"])
            delta = stake
        elif outcome == "wrong":
            st["score"] -= stake
            st["wrong"] += 1
            st["streak"] = 0
            delta = -stake
        elif outcome == "pass":
            st["passes"] += 1
            delta = 0
        else:
            raise ValueError(f"Unsupported outcome {outcome!r}.")
        ledger.append({"index": idx, "team": team, "outcome": outcome, "delta": delta, "score_after": st["score"]})

    standings = sorted(stats.values(), key=lambda r: (-r["score"], -r["correct"], r["team"]))
    for rank, row in enumerate(standings, start=1):
        row["rank"] = rank
    top_score = standings[0]["score"]
    tied_leaders = [r["team"] for r in standings if r["score"] == top_score]
    return {
        "team_count": len(teams),
        "event_count": len(events),
        "standings": standings,
        "tied_for_first": len(tied_leaders) > 1,
        "leaders": tied_leaders,
        "ledger": ledger,
    }


def recommend_final_wager(scores: dict[str, int], player: str) -> dict[str, Any]:
    """Compute strategic final-round wager advice based on current scores."""
    if player not in scores:
        raise ValueError(f"Player {player!r} not found in scores.")
    if len(scores) < 2:
        raise ValueError("At least 2 players are required for wager strategy.")
    my_score = int(scores[player])
    opponents = sorted(((k, int(v)) for k, v in scores.items() if k != player), key=lambda kv: -kv[1])
    top_opp_name, top_opp_score = opponents[0]

    if my_score <= 0:
        return {
            "player": player,
            "current_score": my_score,
            "status": "ineligible_non_positive",
            "recommended_wager": 0,
            "min_wager": 0,
            "max_wager": 0,
            "note": "Non-positive scores cannot place a final wager.",
        }

    is_leader = my_score >= top_opp_score
    if is_leader:
        lockout = my_score > 2 * top_opp_score and top_opp_score > 0
        if lockout or top_opp_score <= 0:
            max_safe = max(0, my_score - (2 * max(0, top_opp_score)) - 1)
            return {
                "player": player,
                "current_score": my_score,
                "top_opponent": top_opp_name,
                "top_opponent_score": top_opp_score,
                "status": "runaway_lockout",
                "recommended_wager": 0,
                "max_safe_wager": max_safe,
                "note": "Guaranteed win with 0 wager (or up to max_safe_wager).",
            }
        cover = max(0, min(my_score, (2 * top_opp_score) - my_score + 1))
        return {
            "player": player,
            "current_score": my_score,
            "top_opponent": top_opp_name,
            "top_opponent_score": top_opp_score,
            "status": "leader_cover_needed",
            "recommended_wager": cover,
            "cover_bet": cover,
            "note": f"Wager {cover} to stay ahead by 1 if {top_opp_name} doubles up.",
        }

    gap = top_opp_score - my_score
    return {
        "player": player,
        "current_score": my_score,
        "top_opponent": top_opp_name,
        "top_opponent_score": top_opp_score,
        "status": "trailing",
        "recommended_wager": min(my_score, max(0, gap + 1)) if my_score >= gap else my_score,
        "deficit": gap,
        "note": f"Trailing {top_opp_name} by {gap}; bet to pass leader if leader stays conservative or goes wrong.",
    }


def export_board_html(
    categories: list[dict[str, Any]],
    answered_keys: list[str] | None = None,
    title: str = "Trivia Board",
) -> dict[str, Any]:
    """Render a standalone zero-CDN HTML category-grid trivia board."""
    if not categories:
        raise ValueError("categories cannot be empty.")
    answered = set(answered_keys or [])
    max_rows = max((len(c.get("clues", []) or []) for c in categories), default=0)
    heads = "".join(f"<th>{html.escape(str(c.get('name', '')))}</th>" for c in categories)
    body_rows: list[str] = []
    for r in range(max_rows):
        cells: list[str] = []
        for ci, c in enumerate(categories):
            clues = list(c.get("clues", []) or [])
            if r >= len(clues):
                cells.append("<td class='done'></td>")
                continue
            key = f"{ci}:{r}"
            val = html.escape(str(clues[r].get("value", 0)))
            cls = "done" if key in answered else "open"
            label = "—" if key in answered else f"${val}"
            cells.append(f"<td class='{cls}'>{label}</td>")
        body_rows.append("<tr>" + "".join(cells) + "</tr>")
    esc_title = html.escape(title, quote=True)
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{esc_title}</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 24px; background: #0f172a; color: #f8fafc; }}
  table {{ width: 100%; border-collapse: separate; border-spacing: 6px; }}
  th {{ background: #1e3a8a; padding: 14px 8px; border-radius: 6px; text-transform: uppercase; letter-spacing: .04em; }}
  td {{ text-align: center; padding: 18px 8px; border-radius: 6px; font-size: 22px; font-weight: 800; }}
  td.open {{ background: #1d4ed8; color: #fde047; }}
  td.done {{ background: #1e293b; color: #475569; }}
</style>
</head>
<body>
<h1>{esc_title}</h1>
<table><thead><tr>{heads}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>
</body>
</html>"""
    return {"title": title, "category_count": len(categories), "rows": max_rows, "zero_cdn": True, "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding trivia board function."""
    args = arguments or {}
    if name == "validate_trivia_board":
        return validate_trivia_board(categories=list(args["categories"]))
    if name == "score_game_ledger":
        return score_game_ledger(teams=list(args["teams"]), events=list(args["events"]))
    if name == "recommend_final_wager":
        return recommend_final_wager(scores=dict(args["scores"]), player=str(args["player"]))
    if name == "export_board_html":
        return export_board_html(
            categories=list(args["categories"]),
            answered_keys=args.get("answered_keys"),
            title=str(args.get("title", "Trivia Board")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Category-Grid Trivia Board & Score Engine CLI")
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
