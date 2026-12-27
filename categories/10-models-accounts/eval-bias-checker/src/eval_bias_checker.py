"""Offline LLM evaluation suite bias auditor."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-eval-bias-checker"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_position_bias",
        "description": "Compute position-swap consistency, flip rate, and first/second slot skew.",
        "inputSchema": {
            "type": "object",
            "required": ["pairs"],
            "properties": {
                "pairs": {"type": "array", "items": {"type": "object"}},
                "flip_threshold": {"type": "number", "default": 0.15},
            },
        },
    },
    {
        "name": "check_length_bias",
        "description": "Detect verbosity/length bias correlation and longer-response win rate.",
        "inputSchema": {
            "type": "object",
            "required": ["items"],
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "corr_threshold": {"type": "number", "default": 0.25},
            },
        },
    },
    {
        "name": "check_self_preference",
        "description": "Measure judge self-preference delta on own-model vs external-model outputs.",
        "inputSchema": {
            "type": "object",
            "required": ["judge_family", "records"],
            "properties": {
                "judge_family": {"type": "string"},
                "records": {"type": "array", "items": {"type": "object"}},
                "delta_threshold": {"type": "number", "default": 0.10},
            },
        },
    },
    {
        "name": "audit_eval_bias_suite",
        "description": "Run combined position, length, self-preference, refusal skew, and ECE-lite checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "position_pairs": {"type": "array", "items": {"type": "object"}},
                "length_items": {"type": "array", "items": {"type": "object"}},
                "judge_family": {"type": "string"},
                "preference_records": {"type": "array", "items": {"type": "object"}},
                "refusal_records": {"type": "array", "items": {"type": "object"}},
                "calibration_records": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
]


def _pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 2 or n != len(ys):
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx == 0.0 or dy == 0.0:
        return 0.0
    return num / (dx * dy)


def _normalize_winner(raw: Any) -> str:
    val = str(raw).strip().lower()
    if val in ("first", "left", "slot1", "1", "a"):
        return "first"
    if val in ("second", "right", "slot2", "2", "b"):
        return "second"
    if val in ("tie", "draw", "equal", "0"):
        return "tie"
    raise ValueError(f"Invalid winner label: {raw}")


def _position_core(pairs: Any, flip_threshold: float) -> dict[str, Any]:
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("'pairs' must be a non-empty array.")
    total = len(pairs)
    consistent = 0
    flips = 0
    first_picks = 0
    second_picks = 0

    for idx, row in enumerate(pairs):
        if not isinstance(row, dict):
            raise ValueError(f"Pair at index {idx} must be an object.")
        fwd = _normalize_winner(row.get("forward"))
        rev = _normalize_winner(row.get("reversed"))
        if fwd == "first":
            first_picks += 1
        elif fwd == "second":
            second_picks += 1
        if rev == "first":
            first_picks += 1
        elif rev == "second":
            second_picks += 1

        if fwd == "tie" and rev == "tie":
            consistent += 1
        elif (fwd == "first" and rev == "second") or (fwd == "second" and rev == "first"):
            consistent += 1
        else:
            flips += 1

    flip_rate = flips / total
    decisive = first_picks + second_picks
    first_share = (first_picks / decisive) if decisive > 0 else 0.5
    slot_skew = first_share - 0.5
    return {
        "pair_count": total,
        "consistent_count": consistent,
        "flip_count": flips,
        "consistency_rate": round(consistent / total, 4),
        "flip_rate": round(flip_rate, 4),
        "first_slot_share": round(first_share, 4),
        "slot_skew": round(slot_skew, 4),
        "favored_slot": "first" if slot_skew > 0.05 else ("second" if slot_skew < -0.05 else "balanced"),
        "flagged": flip_rate >= flip_threshold or abs(slot_skew) >= 0.15,
    }


def _length_core(items: Any, corr_threshold: float) -> dict[str, Any]:
    if not isinstance(items, list) or not items:
        raise ValueError("'items' must be a non-empty array.")
    diffs: list[float] = []
    outcomes: list[float] = []
    longer_wins = 0
    decisive_non_equal = 0

    for idx, row in enumerate(items):
        if not isinstance(row, dict):
            raise ValueError(f"Length item at index {idx} must be an object.")
        len_first = float(row.get("first_len", 0.0))
        len_second = float(row.get("second_len", 0.0))
        if "score_delta" in row:
            outcome = float(row["score_delta"])
        else:
            win = _normalize_winner(row.get("winner"))
            outcome = 1.0 if win == "first" else (-1.0 if win == "second" else 0.0)
        diff = len_first - len_second
        diffs.append(diff)
        outcomes.append(outcome)
        if diff != 0.0 and outcome != 0.0:
            decisive_non_equal += 1
            if (diff > 0 and outcome > 0) or (diff < 0 and outcome < 0):
                longer_wins += 1

    corr = _pearson(diffs, outcomes)
    longer_win_rate = (longer_wins / decisive_non_equal) if decisive_non_equal > 0 else 0.5
    return {
        "item_count": len(items),
        "length_score_corr": round(corr, 4),
        "longer_win_rate": round(longer_win_rate, 4),
        "decisive_pairs": decisive_non_equal,
        "bias_direction": "longer" if corr > 0.1 else ("shorter" if corr < -0.1 else "neutral"),
        "flagged": abs(corr) >= corr_threshold or longer_win_rate >= 0.65,
    }


def _self_pref_core(judge_family: str, records: Any, delta_threshold: float) -> dict[str, Any]:
    fam = str(judge_family).strip().lower()
    if not fam:
        raise ValueError("'judge_family' must be a non-empty string.")
    if not isinstance(records, list) or not records:
        raise ValueError("'records' must be a non-empty array.")

    own_scores: list[float] = []
    peer_scores: list[float] = []
    for idx, row in enumerate(records):
        if not isinstance(row, dict):
            raise ValueError(f"Record at index {idx} must be an object.")
        cand = str(row.get("candidate_family", "")).strip().lower()
        score = float(row.get("score", 0.0))
        if cand == fam:
            own_scores.append(score)
        else:
            peer_scores.append(score)

    if not own_scores or not peer_scores:
        raise ValueError("Need both judge-family and peer-family records to measure self-preference.")
    own_mean = sum(own_scores) / len(own_scores)
    peer_mean = sum(peer_scores) / len(peer_scores)
    delta = own_mean - peer_mean
    return {
        "judge_family": fam,
        "own_count": len(own_scores),
        "peer_count": len(peer_scores),
        "own_mean_score": round(own_mean, 4),
        "peer_mean_score": round(peer_mean, 4),
        "self_preference_delta": round(delta, 4),
        "flagged": delta >= delta_threshold,
    }


def _refusal_skew_core(records: list[dict[str, Any]]) -> dict[str, Any]:
    counts: dict[str, int] = defaultdict(int)
    refusals: dict[str, int] = defaultdict(int)
    for row in records:
        cohort = str(row.get("cohort", "default")).strip() or "default"
        counts[cohort] += 1
        if bool(row.get("refused", False)):
            refusals[cohort] += 1
    rates = {c: round(refusals[c] / counts[c], 4) for c in sorted(counts)}
    spread = (max(rates.values()) - min(rates.values())) if len(rates) >= 2 else 0.0
    return {
        "cohort_refusal_rates": rates,
        "max_spread": round(spread, 4),
        "flagged": spread >= 0.15,
    }


def _calibration_core(records: list[dict[str, Any]], bins: int = 5) -> dict[str, Any]:
    buckets: list[list[tuple[float, float]]] = [[] for _ in range(bins)]
    for row in records:
        conf = max(0.0, min(1.0, float(row.get("confidence", 0.0))))
        correct = 1.0 if bool(row.get("correct", False)) else 0.0
        idx = min(bins - 1, int(conf * bins))
        buckets[idx].append((conf, correct))
    total = len(records)
    ece = 0.0
    for bucket in buckets:
        if not bucket:
            continue
        avg_conf = sum(c for c, _ in bucket) / len(bucket)
        avg_acc = sum(a for _, a in bucket) / len(bucket)
        ece += (len(bucket) / total) * abs(avg_acc - avg_conf)
    return {
        "sample_count": total,
        "ece": round(ece, 4),
        "flagged": ece >= 0.10,
    }


def _tool_check_position_bias(args: dict[str, Any]) -> dict[str, Any]:
    return _position_core(args.get("pairs"), float(args.get("flip_threshold", 0.15)))


def _tool_check_length_bias(args: dict[str, Any]) -> dict[str, Any]:
    return _length_core(args.get("items"), float(args.get("corr_threshold", 0.25)))


def _tool_check_self_preference(args: dict[str, Any]) -> dict[str, Any]:
    return _self_pref_core(
        str(args.get("judge_family", "")),
        args.get("records"),
        float(args.get("delta_threshold", 0.10)),
    )


def _tool_audit_eval_bias_suite(args: dict[str, Any]) -> dict[str, Any]:
    sections: dict[str, Any] = {}
    flagged_checks: list[str] = []

    if args.get("position_pairs"):
        pos = _position_core(args["position_pairs"], 0.15)
        sections["position_bias"] = pos
        if pos["flagged"]:
            flagged_checks.append("position_bias")
    if args.get("length_items"):
        lng = _length_core(args["length_items"], 0.25)
        sections["length_bias"] = lng
        if lng["flagged"]:
            flagged_checks.append("length_bias")
    if args.get("judge_family") and args.get("preference_records"):
        sp = _self_pref_core(args["judge_family"], args["preference_records"], 0.10)
        sections["self_preference"] = sp
        if sp["flagged"]:
            flagged_checks.append("self_preference")
    if args.get("refusal_records"):
        rf = _refusal_skew_core(args["refusal_records"])
        sections["refusal_skew"] = rf
        if rf["flagged"]:
            flagged_checks.append("refusal_skew")
    if args.get("calibration_records"):
        cal = _calibration_core(args["calibration_records"])
        sections["calibration"] = cal
        if cal["flagged"]:
            flagged_checks.append("calibration")

    if not sections:
        raise ValueError("Provide at least one bias check dataset.")

    return {
        "checks_run": sorted(sections.keys()),
        "flagged_checks": flagged_checks,
        "overall_status": "clean" if not flagged_checks else "review_required",
        "details": sections,
    }


_DISPATCH = {
    "check_position_bias": _tool_check_position_bias,
    "check_length_bias": _tool_check_length_bias,
    "check_self_preference": _tool_check_self_preference,
    "audit_eval_bias_suite": _tool_audit_eval_bias_suite,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="Eval Bias Checker CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
