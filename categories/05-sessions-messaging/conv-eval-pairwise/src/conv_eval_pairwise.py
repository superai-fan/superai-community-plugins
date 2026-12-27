"""Conv Eval Pairwise: A/B assistant grader, verbosity bias, position-swap flips, and win-rate tables."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-conv-eval-pairwise"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "grade_response_pair",
        "description": "Grade two candidate assistant responses on instruction adherence, formatting, and conciseness.",
        "parameters": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "User prompt text."},
                "response_left": {"type": "string", "description": "Left candidate response."},
                "response_right": {"type": "string", "description": "Right candidate response."},
                "required_terms": {"type": "array", "description": "Optional keywords that must appear."},
                "forbidden_terms": {"type": "array", "description": "Optional keywords that must not appear."},
                "required_format": {"type": "string", "enum": ["any", "bullets", "json", "numbered"], "description": "Expected output format."},
                "max_words": {"type": "integer", "description": "Optional word/char ceiling hint."},
            },
            "required": ["response_left", "response_right"],
        },
    },
    {
        "name": "detect_position_flips",
        "description": "Detect judge inconsistency when candidate display order is swapped (left/right vs right/left).",
        "parameters": {
            "type": "object",
            "properties": {
                "comparisons": {"type": "array", "description": "List with id, first_winner, swapped_winner (left/right/tie)."},
            },
            "required": ["comparisons"],
        },
    },
    {
        "name": "audit_verbosity_bias",
        "description": "Measure whether longer responses win disproportionately across pairwise judgements.",
        "parameters": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "description": "List with response_left, response_right, winner (left/right/tie)."},
            },
            "required": ["records"],
        },
    },
    {
        "name": "compute_win_rate_table",
        "description": "Aggregate pairwise outcomes into wins, losses, ties, and win-rate rankings per model.",
        "parameters": {
            "type": "object",
            "properties": {
                "matches": {"type": "array", "description": "List with model_left, model_right, winner (left/right/tie or model name)."},
            },
            "required": ["matches"],
        },
    },
    {
        "name": "render_pairwise_report",
        "description": "Render combined Markdown or JSON report for win rates, verbosity bias, and optional flips.",
        "parameters": {
            "type": "object",
            "properties": {
                "matches": {"type": "array", "description": "Match records (model_left, model_right, winner, optional response_left/right)."},
                "comparisons": {"type": "array", "description": "Optional position-swap records."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["matches"],
        },
    },
]

_BULLET_RE = re.compile(r"^\s*[-*•]\s+.+", re.MULTILINE)
_NUMBERED_RE = re.compile(r"^\s*\d+[.)]\s+.+", re.MULTILINE)
_WORD_RE = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]")


def _token_len(text: str) -> int:
    return len(_WORD_RE.findall(text or ""))


def _check_format(text: str, required_format: str) -> float:
    fmt = (required_format or "any").strip().lower()
    if fmt == "any":
        return 100.0
    if fmt == "bullets":
        return 100.0 if len(_BULLET_RE.findall(text)) >= 2 else 30.0
    if fmt == "numbered":
        return 100.0 if len(_NUMBERED_RE.findall(text)) >= 2 else 30.0
    if fmt == "json":
        cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.IGNORECASE).strip()
        try:
            json.loads(cleaned)
            return 100.0
        except json.JSONDecodeError:
            return 15.0
    raise ValueError(f"Unsupported required_format: {required_format}")


def _score_single(
    text: str,
    required_terms: list[str],
    forbidden_terms: list[str],
    required_format: str,
    max_words: int | None,
) -> dict[str, Any]:
    lowered = text.lower()
    if required_terms:
        req_hits = sum(1 for t in required_terms if str(t).strip().lower() in lowered)
        req_score = (req_hits / len(required_terms)) * 100.0
    else:
        req_score = 100.0 if text.strip() else 0.0

    forb_hits = sum(1 for t in forbidden_terms if str(t).strip() and str(t).strip().lower() in lowered)
    forb_penalty = min(60.0, forb_hits * 30.0)
    fmt_score = _check_format(text, required_format)

    tlen = _token_len(text)
    if max_words and max_words > 0:
        if tlen <= max_words:
            len_score = 100.0
        else:
            len_score = max(20.0, 100.0 - ((tlen - max_words) / max_words) * 80.0)
    else:
        len_score = 100.0 if tlen >= 5 else 50.0

    total = max(0.0, min(100.0, req_score * 0.45 + fmt_score * 0.35 + len_score * 0.20 - forb_penalty))
    return {
        "score": round(total, 2),
        "token_len": tlen,
        "required_score": round(req_score, 1),
        "format_score": round(fmt_score, 1),
        "length_score": round(len_score, 1),
        "forbidden_hits": forb_hits,
    }


def grade_response_pair(
    response_left: str,
    response_right: str,
    prompt: str = "",
    required_terms: list[str] | None = None,
    forbidden_terms: list[str] | None = None,
    required_format: str = "any",
    max_words: int | None = None,
) -> dict[str, Any]:
    if not isinstance(response_left, str) or not isinstance(response_right, str):
        raise ValueError("response_left and response_right must be strings.")
    req = list(required_terms or [])
    forb = list(forbidden_terms or [])
    sl = _score_single(response_left, req, forb, required_format, max_words)
    sr = _score_single(response_right, req, forb, required_format, max_words)
    diff = round(sl["score"] - sr["score"], 2)
    winner = "left" if diff >= 2.0 else ("right" if diff <= -2.0 else "tie")
    return {
        "prompt_preview": (prompt or "")[:80],
        "winner": winner,
        "margin": abs(diff),
        "left": sl,
        "right": sr,
    }


def _norm_side(val: Any) -> str:
    s = str(val or "").strip().lower()
    if s in {"left", "first", "l"}:
        return "left"
    if s in {"right", "second", "r"}:
        return "right"
    if s in {"tie", "draw", "equal"}:
        return "tie"
    raise ValueError(f"Invalid winner label: {val}")


def detect_position_flips(comparisons: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(comparisons, list) or not comparisons:
        raise ValueError("comparisons must be a non-empty list.")
    flips: list[dict[str, str]] = []
    consistent = 0
    for idx, raw in enumerate(comparisons, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"comparisons[{idx - 1}] must be an object.")
        cid = str(raw.get("id") or f"Q-{idx}")
        w1 = _norm_side(raw.get("first_winner"))
        # swapped_winner is mapped back into canonical left/right coordinates
        w2 = _norm_side(raw.get("swapped_winner"))
        if w1 == w2:
            consistent += 1
        else:
            flips.append({"id": cid, "first_winner": w1, "swapped_winner": w2})
    n = len(comparisons)
    return {
        "pair_count": n,
        "consistent_count": consistent,
        "flip_count": len(flips),
        "consistency_rate": round(consistent / n, 4),
        "flip_rate": round(len(flips) / n, 4),
        "flips": flips,
    }


def audit_verbosity_bias(records: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(records, list) or not records:
        raise ValueError("records must be a non-empty list.")
    decisive = 0
    longer_wins = 0
    shorter_wins = 0
    equal_len = 0
    for raw in records:
        if not isinstance(raw, dict):
            continue
        winner = _norm_side(raw.get("winner"))
        if winner == "tie":
            continue
        ll = _token_len(str(raw.get("response_left") or ""))
        lr = _token_len(str(raw.get("response_right") or ""))
        decisive += 1
        if ll == lr:
            equal_len += 1
        elif (winner == "left" and ll > lr) or (winner == "right" and lr > ll):
            longer_wins += 1
        else:
            shorter_wins += 1

    non_equal = longer_wins + shorter_wins
    longer_rate = round(longer_wins / non_equal, 4) if non_equal else 0.0
    if non_equal >= 3 and longer_rate >= 0.75:
        status = "high_verbosity_bias"
    elif non_equal >= 3 and longer_rate >= 0.60:
        status = "moderate_verbosity_bias"
    else:
        status = "balanced"
    return {
        "decisive_count": decisive,
        "longer_wins": longer_wins,
        "shorter_wins": shorter_wins,
        "equal_len_count": equal_len,
        "longer_win_rate": longer_rate,
        "bias_status": status,
    }


def compute_win_rate_table(matches: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(matches, list) or not matches:
        raise ValueError("matches must be a non-empty list.")
    stats: dict[str, dict[str, int]] = defaultdict(lambda: {"wins": 0, "losses": 0, "ties": 0, "games": 0})
    for raw in matches:
        if not isinstance(raw, dict):
            continue
        ml = str(raw.get("model_left") or "").strip()
        mr = str(raw.get("model_right") or "").strip()
        if not ml or not mr:
            raise ValueError("Each match requires model_left and model_right.")
        w_raw = str(raw.get("winner") or "").strip()
        if w_raw.lower() == ml.lower():
            side = "left"
        elif w_raw.lower() == mr.lower():
            side = "right"
        else:
            side = _norm_side(w_raw)

        stats[ml]["games"] += 1
        stats[mr]["games"] += 1
        if side == "left":
            stats[ml]["wins"] += 1
            stats[mr]["losses"] += 1
        elif side == "right":
            stats[mr]["wins"] += 1
            stats[ml]["losses"] += 1
        else:
            stats[ml]["ties"] += 1
            stats[mr]["ties"] += 1

    table: list[dict[str, Any]] = []
    for model, st in stats.items():
        eff_rate = (st["wins"] + 0.5 * st["ties"]) / max(1, st["games"])
        table.append({"model": model, **st, "win_rate": round(eff_rate, 4)})
    table.sort(key=lambda r: (-r["win_rate"], -r["wins"], r["model"]))
    return {"match_count": len(matches), "model_count": len(table), "leader": table[0]["model"], "table": table}


def render_pairwise_report(
    matches: list[dict[str, Any]],
    comparisons: list[dict[str, Any]] | None = None,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    table = compute_win_rate_table(matches)
    with_texts = [m for m in matches if isinstance(m, dict) and (m.get("response_left") or m.get("response_right"))]
    bias = audit_verbosity_bias(with_texts) if with_texts else None
    flips = detect_position_flips(comparisons) if comparisons else None
    payload = {"win_rates": table, "verbosity_bias": bias, "position_flips": flips}
    if fmt == "json":
        return {"format": "json", "report": payload}

    lines = ["# Pairwise Conversation Eval Report", "", f"- **Leader**: `{table['leader']}` ({table['match_count']} matches)", "", "| Model | Wins | Losses | Ties | Win Rate |", "| --- | --- | --- | --- | --- |"]
    for row in table["table"]:
        lines.append(f"| {row['model']} | {row['wins']} | {row['losses']} | {row['ties']} | {round(row['win_rate'] * 100, 1)}% |")
    if bias:
        lines.extend(["", f"- **Verbosity Bias**: `{bias['bias_status']}` (longer win rate {bias['longer_win_rate']})"])
    if flips:
        lines.append(f"- **Position Consistency**: {round(flips['consistency_rate'] * 100, 1)}% ({flips['flip_count']} flips)")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "grade_response_pair":
            res = grade_response_pair(
                params.get("response_left", ""), params.get("response_right", ""),
                params.get("prompt", ""), params.get("required_terms"),
                params.get("forbidden_terms"), params.get("required_format", "any"),
                params.get("max_words"),
            )
        elif name == "detect_position_flips":
            res = detect_position_flips(params.get("comparisons", []))
        elif name == "audit_verbosity_bias":
            res = audit_verbosity_bias(params.get("records", []))
        elif name == "compute_win_rate_table":
            res = compute_win_rate_table(params.get("matches", []))
        elif name == "render_pairwise_report":
            res = render_pairwise_report(params.get("matches", []), params.get("comparisons"), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Conv Eval Pairwise CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
