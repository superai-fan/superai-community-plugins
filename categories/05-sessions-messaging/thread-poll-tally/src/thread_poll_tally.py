"""Pure-stdlib conversation poll extractor and social-choice tally engine."""

from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-thread-poll-tally"

_OPT_RE = re.compile(r"^\s*(?:[-*]\s+)?([A-Za-z0-9]{1,2})[).]\s+(.+?)\s*$")
_SPEAKER_RE = re.compile(r"^\s*([A-Za-z\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff.\- ]{0,24})\s*[:：]\s*(.+?)\s*$")
_POLL_HDR_RE = re.compile(r"^\s*(?:poll|vote|投票)\s*[:：]\s*(.+?)\s*$", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_poll_messages",
        "description": "Extract poll options and deduplicated ballots from conversation messages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "options": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "tally_plurality_approval",
        "description": "Tally ballots using plurality (single first choice) or approval (all selected) rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "options": {"type": "array", "items": {"type": "string"}},
                "ballots": {"type": "array", "items": {"type": "object"}},
                "mode": {"type": "string", "enum": ["plurality", "approval"]},
            },
            "required": ["options", "ballots"],
        },
    },
    {
        "name": "tally_borda_count",
        "description": "Compute Borda count scores from ranked preference ballots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "options": {"type": "array", "items": {"type": "string"}},
                "ballots": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["options", "ballots"],
        },
    },
    {
        "name": "tally_instant_runoff",
        "description": "Run Instant-Runoff Voting (IRV) elimination rounds with tie detection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "options": {"type": "array", "items": {"type": "string"}},
                "ballots": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["options", "ballots"],
        },
    },
    {
        "name": "compare_voting_methods",
        "description": "Compare plurality, approval, Borda, and IRV results on the same ballot set.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "options": {"type": "array", "items": {"type": "string"}},
                "ballots": {"type": "array", "items": {"type": "object"}},
                "fmt": {"type": "string", "enum": ["json", "markdown"]},
                "title": {"type": "string"},
            },
            "required": ["options", "ballots"],
        },
    },
]


def _normalize_options(options: Any) -> list[str]:
    if not isinstance(options, list) or len(options) < 2:
        raise ValueError("options must be a list of at least 2 distinct choices")
    out: list[str] = []
    for raw in options:
        val = str(raw).strip()
        if val and val not in out:
            out.append(val)
    if len(out) < 2:
        raise ValueError("options must contain at least 2 unique non-empty choices")
    return out


def _dedupe_ballots(ballots: Any, valid_options: list[str]) -> list[dict[str, Any]]:
    if not isinstance(ballots, list) or not ballots:
        raise ValueError("ballots must be a non-empty list of objects")
    opt_lookup = {o.lower(): o for o in valid_options}
    latest: dict[str, list[str]] = {}
    order: list[str] = []
    for idx, b in enumerate(ballots, start=1):
        if not isinstance(b, dict):
            continue
        voter = str(b.get("voter") or f"voter_{idx}").strip()
        raw_choices = b.get("ranking") if "ranking" in b else b.get("choices", [])
        if isinstance(raw_choices, str):
            raw_choices = [raw_choices]
        clean: list[str] = []
        for ch in raw_choices:
            norm = opt_lookup.get(str(ch).strip().lower())
            if norm and norm not in clean:
                clean.append(norm)
        if not clean:
            continue
        if voter not in latest:
            order.append(voter)
        latest[voter] = clean
    if not latest:
        raise ValueError("no valid ballots matched the given options")
    return [{"voter": v, "ranking": latest[v]} for v in order]


def _winner_from_scores(scores: dict[str, int], total_weight: int) -> dict[str, Any]:
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    top_score = ordered[0][1]
    leaders = [k for k, v in ordered if v == top_score]
    is_tie = len(leaders) > 1
    second_score = ordered[1][1] if len(ordered) > 1 else 0
    margin = 0 if is_tie else (top_score - second_score)
    consensus = round((top_score / total_weight), 3) if total_weight > 0 else 0.0
    return {
        "winner": None if is_tie else leaders[0],
        "leaders": leaders,
        "is_tie": is_tie,
        "margin": margin,
        "consensus_ratio": consensus,
        "scores": dict(ordered),
    }


def parse_poll_messages(transcript: str, options: list[str] | None = None) -> dict[str, Any]:
    """Parse poll header, options, and voter ballots from transcript text."""
    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("transcript must be a non-empty string")
    question = ""
    option_codes: dict[str, str] = {}
    parsed_opts: list[str] = list(options) if options else []
    ballots_map: dict[str, list[str]] = {}
    voter_order: list[str] = []

    for raw in transcript.splitlines():
        line = raw.strip()
        if not line:
            continue
        mh = _POLL_HDR_RE.match(line)
        if mh:
            question = mh.group(1).strip()
            continue
        mo = _OPT_RE.match(line)
        if mo and not options:
            code, label = mo.group(1).strip().upper(), mo.group(2).strip()
            if code not in option_codes:
                option_codes[code] = code
                parsed_opts.append(code)
            continue
        ms = _SPEAKER_RE.match(line)
        if ms:
            voter = ms.group(1).strip()
            body = ms.group(2).strip()
            body = re.sub(r"^(?:vote|voting|i pick|select|投票|\+1)\s*", "", body, flags=re.IGNORECASE).strip()
            known = {o.upper(): o for o in parsed_opts}
            for code in option_codes:
                known[code] = code
            parts = [p.strip() for p in re.split(r"[>,，/|\s]+", body) if p.strip()]
            choices: list[str] = []
            for p in parts:
                up = p.upper()
                if up in known and known[up] not in choices:
                    choices.append(known[up])
            if choices:
                if voter not in ballots_map:
                    voter_order.append(voter)
                ballots_map[voter] = choices

    ballots = [{"voter": v, "ranking": ballots_map[v]} for v in voter_order]
    return {
        "question": question,
        "options": parsed_opts,
        "ballot_count": len(ballots),
        "ballots": ballots,
    }


def tally_plurality_approval(
    options: list[str],
    ballots: list[dict[str, Any]],
    mode: str = "plurality",
) -> dict[str, Any]:
    """Tally votes using plurality (first preference only) or approval (all listed)."""
    if mode not in ("plurality", "approval"):
        raise ValueError("mode must be 'plurality' or 'approval'")
    opts = _normalize_options(options)
    valid_ballots = _dedupe_ballots(ballots, opts)
    scores: dict[str, int] = {o: 0 for o in opts}
    for b in valid_ballots:
        if mode == "plurality":
            scores[b["ranking"][0]] += 1
        else:
            for choice in b["ranking"]:
                scores[choice] += 1
    outcome = _winner_from_scores(scores, len(valid_ballots))
    return {"method": mode, "voter_count": len(valid_ballots), **outcome}


def tally_borda_count(
    options: list[str],
    ballots: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute Borda count scores where rank 0 earns (N-1) points down to 0."""
    opts = _normalize_options(options)
    valid_ballots = _dedupe_ballots(ballots, opts)
    n = len(opts)
    scores: dict[str, int] = {o: 0 for o in opts}
    for b in valid_ballots:
        for rank, choice in enumerate(b["ranking"]):
            scores[choice] += max(0, n - 1 - rank)
    max_possible = len(valid_ballots) * (n - 1)
    outcome = _winner_from_scores(scores, max_possible)
    return {"method": "borda", "voter_count": len(valid_ballots), **outcome}


def tally_instant_runoff(
    options: list[str],
    ballots: list[dict[str, Any]],
) -> dict[str, Any]:
    """Run Instant-Runoff Voting (IRV) with full elimination round trace."""
    opts = _normalize_options(options)
    valid_ballots = _dedupe_ballots(ballots, opts)
    active: list[str] = list(opts)
    rounds: list[dict[str, Any]] = []

    while active:
        counts: dict[str, int] = {o: 0 for o in active}
        exhausted = 0
        for b in valid_ballots:
            top = next((c for c in b["ranking"] if c in active), None)
            if top is None:
                exhausted += 1
            else:
                counts[top] += 1
        live_votes = sum(counts.values())
        ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        top_opt, top_votes = ordered[0]
        round_rec: dict[str, Any] = {
            "round": len(rounds) + 1,
            "counts": dict(ordered),
            "exhausted": exhausted,
            "eliminated": [],
        }

        if live_votes > 0 and top_votes > live_votes / 2.0:
            rounds.append(round_rec)
            return {
                "method": "irv",
                "voter_count": len(valid_ballots),
                "winner": top_opt,
                "leaders": [top_opt],
                "is_tie": False,
                "consensus_ratio": round(top_votes / live_votes, 3),
                "scores": dict(ordered),
                "rounds": rounds,
            }
        min_votes = ordered[-1][1]
        lowest = [k for k, v in ordered if v == min_votes]
        if len(lowest) == len(active):
            rounds.append(round_rec)
            return {
                "method": "irv",
                "voter_count": len(valid_ballots),
                "winner": None,
                "leaders": lowest,
                "is_tie": True,
                "consensus_ratio": round(top_votes / live_votes, 3) if live_votes else 0.0,
                "scores": dict(ordered),
                "rounds": rounds,
            }
        round_rec["eliminated"] = lowest
        rounds.append(round_rec)
        active = [o for o in active if o not in lowest]

    return {"method": "irv", "voter_count": len(valid_ballots), "winner": None, "leaders": [], "is_tie": True, "consensus_ratio": 0.0, "scores": {}, "rounds": rounds}


def compare_voting_methods(
    options: list[str],
    ballots: list[dict[str, Any]],
    fmt: str = "json",
    title: str = "Poll Tally Comparison",
) -> dict[str, Any]:
    """Compare plurality, approval, Borda, and IRV winners on the same ballots."""
    if fmt not in ("json", "markdown"):
        raise ValueError("fmt must be 'json' or 'markdown'")
    results = [
        tally_plurality_approval(options, ballots, mode="plurality"),
        tally_plurality_approval(options, ballots, mode="approval"),
        tally_borda_count(options, ballots),
        tally_instant_runoff(options, ballots),
    ]
    winners = [r["winner"] for r in results if r["winner"] is not None]
    winner_counts = collections.Counter(winners)
    consensus_winner = winner_counts.most_common(1)[0][0] if winner_counts else None
    unanimous = len(set(winners)) == 1 and len(winners) == len(results)

    if fmt == "json":
        return {
            "format": "json",
            "consensus_winner": consensus_winner,
            "unanimous": unanimous,
            "methods": results,
        }

    lines = [
        f"# {title}",
        f"- **Consensus Winner**: **{consensus_winner or 'TIE / NONE'}** | **Unanimous**: {unanimous}",
        "",
        "| Method | Winner | Tie | Consensus | Scores |",
        "| --- | --- | --- | ---: | --- |",
    ]
    for r in results:
        score_str = ", ".join(f"{k}:{v}" for k, v in r["scores"].items())
        lines.append(f"| {r['method']} | {r['winner'] or ', '.join(r['leaders'])} | {r['is_tie']} | {r['consensus_ratio']} | {score_str} |")
    return {
        "format": "markdown",
        "consensus_winner": consensus_winner,
        "unanimous": unanimous,
        "rendered": "\n".join(lines),
        "methods": results,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "parse_poll_messages":
            result = parse_poll_messages(payload["transcript"], payload.get("options"))
        elif name == "tally_plurality_approval":
            result = tally_plurality_approval(
                payload["options"],
                payload["ballots"],
                str(payload.get("mode", "plurality")),
            )
        elif name == "tally_borda_count":
            result = tally_borda_count(payload["options"], payload["ballots"])
        elif name == "tally_instant_runoff":
            result = tally_instant_runoff(payload["options"], payload["ballots"])
        elif name == "compare_voting_methods":
            result = compare_voting_methods(
                payload["options"],
                payload["ballots"],
                str(payload.get("fmt", "json")),
                str(payload.get("title", "Poll Tally Comparison")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Conversation poll extractor and tally engine")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
