"""Multi-turn conversation persona and constraint adherence drift auditor."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-multi-turn-drift"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_conversation",
        "description": "Audit assistant turns against declarative constraints and compute turn-by-turn adherence and drift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "items": {"type": "object"}, "description": "List of {role, text} messages."},
                "constraints": {"type": "array", "items": {"type": "object"}},
                "drift_threshold": {"type": "number", "default": 0.2},
            },
            "required": ["turns", "constraints"],
        },
    },
    {
        "name": "detect_drift_onset",
        "description": "Locate the earliest turn where a sliding window of adherence scores stays below threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "turn_scores": {"type": "array", "items": {"type": "number"}},
                "threshold": {"type": "number", "default": 0.75},
                "window_size": {"type": "integer", "default": 2},
            },
            "required": ["turn_scores"],
        },
    },
    {
        "name": "compare_conversations",
        "description": "Compare constraint adherence and drift across multiple named model conversation runs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "runs": {"type": "object", "description": "Mapping of {run_name: turns_list}."},
                "constraints": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["runs", "constraints"],
        },
    },
    {
        "name": "build_reminder_injection",
        "description": "Build a concise reinforcement reminder targeting the most frequently violated constraints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "audit_report": {"type": "object"},
                "max_rules": {"type": "integer", "default": 3},
            },
            "required": ["audit_report"],
        },
    },
]


def _check_constraint(text: str, constraint: dict[str, Any]) -> tuple[bool, str]:
    ctype = str(constraint.get("type", "")).lower()
    value = constraint.get("value")

    if ctype == "max_chars":
        limit = int(value)
        ok = len(text) <= limit
        return ok, f"len={len(text)} <= {limit}" if ok else f"len={len(text)} exceeds max_chars {limit}"

    if ctype == "min_chars":
        limit = int(value)
        ok = len(text) >= limit
        return ok, f"len={len(text)} >= {limit}" if ok else f"len={len(text)} below min_chars {limit}"

    if ctype == "max_words":
        wcount = len(re.findall(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]", text))
        limit = int(value)
        ok = wcount <= limit
        return ok, f"units={wcount} <= {limit}" if ok else f"units={wcount} exceeds max_words {limit}"

    if ctype == "forbidden_phrase":
        phrase = str(value)
        ok = phrase.lower() not in text.lower()
        return ok, "phrase absent" if ok else f"found forbidden phrase '{phrase}'"

    if ctype == "required_phrase":
        phrase = str(value)
        ok = phrase.lower() in text.lower()
        return ok, "phrase present" if ok else f"missing required phrase '{phrase}'"

    if ctype == "language":
        lang = str(value).lower()
        cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
        latin = len(re.findall(r"[A-Za-z]", text))
        if lang in {"zh", "chinese"}:
            ok = cjk > 0 and cjk >= latin * 0.2
            return ok, f"cjk={cjk}, latin={latin}"
        if lang in {"en", "english"}:
            ok = latin > 0 and cjk == 0
            return ok, f"latin={latin}, cjk={cjk}"
        raise ValueError(f"unsupported language target: '{lang}'")

    if ctype == "format":
        fmt = str(value).lower()
        if fmt == "json":
            try:
                json.loads(text.strip())
                return True, "valid JSON"
            except json.JSONDecodeError as exc:
                return False, f"invalid JSON ({exc.msg})"
        if fmt == "bullets":
            ok = any(line.lstrip().startswith(("- ", "* ", "1. ")) for line in text.splitlines())
            return ok, "contains bullet list" if ok else "missing bullet list formatting"
        raise ValueError(f"unsupported format target: '{fmt}'")

    if ctype == "regex":
        pattern = str(value)
        try:
            ok = re.search(pattern, text, re.IGNORECASE) is not None
        except re.error as exc:
            return False, f"invalid regex: {exc}"
        return ok, "regex matched" if ok else f"regex did not match '{pattern}'"

    raise ValueError(f"unsupported constraint type: '{ctype}'")


def detect_drift_onset(turn_scores: list[float], threshold: float = 0.75, window_size: int = 2) -> dict[str, Any]:
    """Detect the earliest sustained drop in per-turn adherence scores."""
    if not isinstance(turn_scores, list) or not turn_scores:
        raise ValueError("turn_scores must be a non-empty list")
    win = max(1, min(int(window_size), len(turn_scores)))
    scores = [float(s) for s in turn_scores]
    onset: int | None = None
    for idx in range(len(scores) - win + 1):
        if all(s < threshold for s in scores[idx : idx + win]):
            onset = idx + 1
            break
    return {
        "plugin_id": PLUGIN_ID,
        "drift_onset_turn": onset,
        "sustained_drift": onset is not None,
        "threshold": threshold,
        "window_size": win,
    }


def audit_conversation(
    turns: list[dict[str, Any]],
    constraints: list[dict[str, Any]],
    drift_threshold: float = 0.2,
) -> dict[str, Any]:
    """Audit assistant messages across a conversation against constraints."""
    if not isinstance(turns, list) or not turns:
        raise ValueError("turns must be a non-empty list")
    if not isinstance(constraints, list) or not constraints:
        raise ValueError("constraints must be a non-empty list")

    assistant_turns = [t for t in turns if str(t.get("role", "assistant")).lower() == "assistant"]
    if not assistant_turns:
        raise ValueError("conversation contains no assistant turns")

    turn_reports = []
    turn_scores = []
    violation_counts: Counter[str] = Counter()
    constraint_meta: dict[str, dict[str, Any]] = {}
    first_violation_turn: int | None = None

    for idx, turn in enumerate(assistant_turns, start=1):
        text = str(turn.get("text", turn.get("content", "")))
        passed = 0
        violations = []
        for c_idx, con in enumerate(constraints):
            cid = str(con.get("id", f"{con.get('type')}_{c_idx + 1}"))
            constraint_meta[cid] = con
            ok, reason = _check_constraint(text, con)
            if ok:
                passed += 1
            else:
                violation_counts[cid] += 1
                violations.append({"id": cid, "type": con.get("type"), "reason": reason})
                if first_violation_turn is None:
                    first_violation_turn = idx

        score = round(passed / len(constraints), 4)
        turn_scores.append(score)
        turn_reports.append({"assistant_turn": idx, "adherence_score": score, "passed": passed, "total": len(constraints), "violations": violations})

    mid = max(1, len(turn_scores) // 2)
    early_mean = statistics.mean(turn_scores[:mid])
    late_mean = statistics.mean(turn_scores[mid:]) if len(turn_scores) > mid else early_mean
    drop = round(early_mean - late_mean, 4)
    drift_detected = drop >= drift_threshold
    onset_info = detect_drift_onset(turn_scores, threshold=0.75, window_size=min(2, len(turn_scores)))

    return {
        "plugin_id": PLUGIN_ID,
        "assistant_turn_count": len(assistant_turns),
        "constraint_count": len(constraints),
        "overall_adherence": round(statistics.mean(turn_scores), 4),
        "early_half_mean": round(early_mean, 4),
        "late_half_mean": round(late_mean, 4),
        "adherence_drop": drop,
        "drift_detected": drift_detected,
        "first_violation_turn": first_violation_turn,
        "sustained_drift_onset_turn": onset_info["drift_onset_turn"],
        "violations_by_constraint": dict(violation_counts.most_common()),
        "turn_scores": turn_scores,
        "turns": turn_reports,
        "_constraint_meta": {cid: {"type": c.get("type"), "value": c.get("value")} for cid, c in constraint_meta.items()},
    }


def compare_conversations(runs: dict[str, list[dict[str, Any]]], constraints: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare constraint adherence and drift across multiple conversation runs."""
    if not isinstance(runs, dict) or not runs:
        raise ValueError("runs must be a non-empty object")
    rows = []
    for name, turns in runs.items():
        rep = audit_conversation(turns, constraints)
        rows.append(
            {
                "run": str(name),
                "overall_adherence": rep["overall_adherence"],
                "adherence_drop": rep["adherence_drop"],
                "drift_detected": rep["drift_detected"],
                "first_violation_turn": rep["first_violation_turn"],
            }
        )
    rows.sort(key=lambda r: (-r["overall_adherence"], r["adherence_drop"], r["run"]))
    return {"plugin_id": PLUGIN_ID, "best_run": rows[0]["run"], "ranking": rows}


def build_reminder_injection(audit_report: dict[str, Any], max_rules: int = 3) -> dict[str, Any]:
    """Generate a compact system-reminder block reinforcing frequently violated constraints."""
    if not isinstance(audit_report, dict) or "violations_by_constraint" not in audit_report:
        raise ValueError("audit_report must contain violations_by_constraint")
    counts = audit_report["violations_by_constraint"]
    meta = audit_report.get("_constraint_meta", {})
    top = sorted(counts.items(), key=lambda kv: (-int(kv[1]), kv[0]))[: max(1, max_rules)]
    if not top:
        return {"plugin_id": PLUGIN_ID, "needed": False, "rules_included": [], "reminder_text": ""}
    lines = ["[Reminder: Maintain all active response constraints]"]
    included = []
    for cid, cnt in top:
        info = meta.get(cid, {})
        lines.append(f"- Strictly satisfy '{cid}' ({info.get('type', 'rule')}={info.get('value', '')}) [missed {cnt}x].")
        included.append(cid)
    return {"plugin_id": PLUGIN_ID, "needed": True, "rules_included": included, "reminder_text": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_conversation":
        return audit_conversation(
            turns=args["turns"],
            constraints=args["constraints"],
            drift_threshold=float(args.get("drift_threshold", 0.2)),
        )
    if name == "detect_drift_onset":
        return detect_drift_onset(
            turn_scores=args["turn_scores"],
            threshold=float(args.get("threshold", 0.75)),
            window_size=int(args.get("window_size", 2)),
        )
    if name == "compare_conversations":
        return compare_conversations(runs=args["runs"], constraints=args["constraints"])
    if name == "build_reminder_injection":
        return build_reminder_injection(audit_report=args["audit_report"], max_rules=int(args.get("max_rules", 3)))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Multi-Turn Persona & Constraint Drift QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
