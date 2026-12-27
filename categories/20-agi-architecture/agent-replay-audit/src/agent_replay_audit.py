"""Agent trajectory trace auditor for infinite loops, redundant retries, latency bottlenecks, and wasted tokens."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-agent-replay-audit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_trace",
        "description": "Audit agent trajectory steps or JSONL trace text for loops, redundant retries, error streaks, and wasted tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}, "description": "List of trace step dicts."},
                "jsonl": {"type": "string", "description": "Optional JSONL string of trace steps."},
                "repeat_threshold": {"type": "integer", "default": 2},
                "error_streak_threshold": {"type": "integer", "default": 3},
            },
        },
    },
    {
        "name": "profile_latency",
        "description": "Compute per-tool latency stats (total, mean, p95, error rate) and identify bottlenecks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "jsonl": {"type": "string"},
            },
        },
    },
    {
        "name": "build_replay_summary",
        "description": "Produce a compact replay timeline annotated with loop, retry, and error findings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "jsonl": {"type": "string"},
                "max_entries": {"type": "integer", "default": 50},
            },
        },
    },
    {
        "name": "diff_traces",
        "description": "Compare baseline and candidate agent traces across tokens, latency, steps, loops, and errors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_steps": {"type": "array", "items": {"type": "object"}},
                "candidate_steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["baseline_steps", "candidate_steps"],
        },
    },
]


def _load_steps(steps: list[dict[str, Any]] | None = None, jsonl: str | None = None) -> list[dict[str, Any]]:
    raw_list: list[dict[str, Any]] = []
    if steps is not None:
        if not isinstance(steps, list):
            raise ValueError("steps must be a list")
        raw_list = steps
    elif jsonl is not None:
        if not isinstance(jsonl, str):
            raise ValueError("jsonl must be a string")
        for line_no, line in enumerate(jsonl.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON on line {line_no}: {exc.msg}") from exc
            if not isinstance(parsed, dict):
                raise ValueError(f"trace line {line_no} must be a JSON object")
            raw_list.append(parsed)
    else:
        raise ValueError("Provide either steps or jsonl")

    if not raw_list:
        raise ValueError("trace contains no steps")

    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_list, start=1):
        tool = str(item.get("tool", item.get("action", "llm")))
        args_obj = item.get("args", item.get("input", {}))
        args_str = json.dumps(args_obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        sig = hashlib.sha256(f"{tool}:{args_str}".encode("utf-8")).hexdigest()[:12]
        status = str(item.get("status", "error" if item.get("error") else "ok")).lower()
        normalized.append(
            {
                "step": int(item.get("step", idx)),
                "tool": tool,
                "signature": sig,
                "status": status,
                "latency_ms": max(0.0, float(item.get("latency_ms", 0.0))),
                "tokens": max(0, int(item.get("tokens", item.get("total_tokens", 0)))),
                "error": str(item.get("error", "")) if item.get("error") else "",
            }
        )
    return normalized


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(math.ceil(pct * len(ordered))) - 1))
    return ordered[idx]


def audit_trace(
    steps: list[dict[str, Any]] | None = None,
    jsonl: str | None = None,
    repeat_threshold: int = 2,
    error_streak_threshold: int = 3,
) -> dict[str, Any]:
    """Detect repeated identical calls, periodic loops, error streaks, and wasted tokens."""
    norm = _load_steps(steps, jsonl)
    findings: list[dict[str, Any]] = []
    wasted_tokens = 0
    wasted_latency_ms = 0.0
    seen_counts: Counter[str] = Counter()
    first_seen_step: dict[str, int] = {}

    # 1. Duplicate identical calls & redundant retries.
    for item in norm:
        sig = item["signature"]
        seen_counts[sig] += 1
        if sig not in first_seen_step:
            first_seen_step[sig] = item["step"]
        elif seen_counts[sig] >= repeat_threshold:
            wasted_tokens += item["tokens"]
            wasted_latency_ms += item["latency_ms"]
            findings.append(
                {
                    "kind": "redundant_call",
                    "severity": "high" if seen_counts[sig] >= repeat_threshold + 1 else "medium",
                    "step": item["step"],
                    "tool": item["tool"],
                    "occurrence": seen_counts[sig],
                    "first_step": first_seen_step[sig],
                    "wasted_tokens": item["tokens"],
                    "message": f"Tool '{item['tool']}' invoked with identical args {seen_counts[sig]} times.",
                }
            )

    # 2. Periodic loop detection (period 1, 2, or 3 repeated consecutively).
    sigs = [item["signature"] for item in norm]
    detected_periods: set[tuple[int, int]] = set()
    for period in (1, 2, 3):
        for i in range(len(sigs) - 2 * period + 1):
            pat = sigs[i : i + period]
            if pat == sigs[i + period : i + 2 * period]:
                key = (period, i)
                if key not in detected_periods:
                    detected_periods.add(key)
                    findings.append(
                        {
                            "kind": "periodic_loop",
                            "severity": "critical",
                            "start_step": norm[i]["step"],
                            "end_step": norm[i + 2 * period - 1]["step"],
                            "period": period,
                            "tools": [norm[j]["tool"] for j in range(i, i + period)],
                            "message": f"Detected repeating cycle of length {period} starting at step {norm[i]['step']}.",
                        }
                    )

    # 3. Error streaks.
    streak = 0
    streak_start = 0
    for item in norm:
        if item["status"] in {"error", "failed", "timeout"}:
            if streak == 0:
                streak_start = item["step"]
            streak += 1
            if streak == error_streak_threshold:
                findings.append(
                    {
                        "kind": "error_streak",
                        "severity": "high",
                        "start_step": streak_start,
                        "step": item["step"],
                        "streak_length": streak,
                        "message": f"Hit {streak} consecutive errors starting at step {streak_start}.",
                    }
                )
        else:
            streak = 0

    total_tokens = sum(i["tokens"] for i in norm)
    total_latency = sum(i["latency_ms"] for i in norm)
    error_count = sum(1 for i in norm if i["status"] in {"error", "failed", "timeout"})
    loop_count = sum(1 for f in findings if f["kind"] == "periodic_loop")
    health_score = max(
        0,
        100
        - loop_count * 25
        - sum(1 for f in findings if f["kind"] == "error_streak") * 20
        - sum(1 for f in findings if f["kind"] == "redundant_call") * 8,
    )

    return {
        "plugin_id": PLUGIN_ID,
        "step_count": len(norm),
        "total_tokens": total_tokens,
        "total_latency_ms": round(total_latency, 2),
        "error_count": error_count,
        "loop_count": loop_count,
        "wasted_tokens": wasted_tokens,
        "wasted_token_ratio": round(wasted_tokens / total_tokens, 4) if total_tokens > 0 else 0.0,
        "wasted_latency_ms": round(wasted_latency_ms, 2),
        "health_score": health_score,
        "finding_count": len(findings),
        "findings": findings,
    }


def profile_latency(
    steps: list[dict[str, Any]] | None = None,
    jsonl: str | None = None,
) -> dict[str, Any]:
    """Aggregate latency and error profiles per tool."""
    norm = _load_steps(steps, jsonl)
    by_tool: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in norm:
        by_tool[item["tool"]].append(item)

    total_lat = sum(i["latency_ms"] for i in norm) or 1.0
    rows: list[dict[str, Any]] = []
    for tool_name, items in by_tool.items():
        lats = [i["latency_ms"] for i in items]
        errs = sum(1 for i in items if i["status"] in {"error", "failed", "timeout"})
        t_sum = sum(lats)
        rows.append(
            {
                "tool": tool_name,
                "calls": len(items),
                "errors": errs,
                "error_rate": round(errs / len(items), 4),
                "total_latency_ms": round(t_sum, 2),
                "share_of_total_latency": round(t_sum / total_lat, 4),
                "mean_latency_ms": round(statistics.mean(lats), 2),
                "p95_latency_ms": round(_percentile(lats, 0.95), 2),
                "max_latency_ms": round(max(lats), 2),
                "total_tokens": sum(i["tokens"] for i in items),
            }
        )

    rows.sort(key=lambda r: (-r["total_latency_ms"], -r["calls"], r["tool"]))
    return {
        "plugin_id": PLUGIN_ID,
        "total_calls": len(norm),
        "total_latency_ms": round(sum(i["latency_ms"] for i in norm), 2),
        "top_bottleneck": rows[0]["tool"] if rows else None,
        "tools": rows,
    }


def build_replay_summary(
    steps: list[dict[str, Any]] | None = None,
    jsonl: str | None = None,
    max_entries: int = 50,
) -> dict[str, Any]:
    """Generate a compact replay timeline annotated with detected anomalies."""
    norm = _load_steps(steps, jsonl)
    audit = audit_trace(steps=steps, jsonl=jsonl)
    step_flags: dict[int, list[str]] = defaultdict(list)
    for f in audit["findings"]:
        if "step" in f:
            step_flags[int(f["step"])].append(f["kind"])
        elif "start_step" in f:
            step_flags[int(f["start_step"])].append(f["kind"])

    timeline = []
    for item in norm[: max(1, max_entries)]:
        timeline.append(
            {
                "step": item["step"],
                "tool": item["tool"],
                "status": item["status"],
                "latency_ms": item["latency_ms"],
                "tokens": item["tokens"],
                "flags": sorted(set(step_flags.get(item["step"], []))),
            }
        )

    tips: list[str] = []
    if audit["loop_count"] > 0:
        tips.append("Add a per-signature call guard or loop breaker to halt repeating cycles.")
    if audit["wasted_token_ratio"] >= 0.2:
        tips.append("Enable tool-result caching for identical tool+args invocations.")
    if audit["error_count"] > 0:
        tips.append("Review failing tool error messages and add capped exponential retry backoff.")

    return {
        "plugin_id": PLUGIN_ID,
        "health_score": audit["health_score"],
        "shown_steps": len(timeline),
        "total_steps": len(norm),
        "recommendations": tips,
        "timeline": timeline,
    }


def diff_traces(baseline_steps: list[dict[str, Any]], candidate_steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare baseline and candidate execution traces."""
    base = audit_trace(steps=baseline_steps)
    cand = audit_trace(steps=candidate_steps)
    verdict = "improved"
    if cand["loop_count"] > base["loop_count"] or cand["error_count"] > base["error_count"]:
        verdict = "regressed"
    elif cand["total_tokens"] > base["total_tokens"] * 1.15 and cand["health_score"] <= base["health_score"]:
        verdict = "regressed"
    elif cand["health_score"] == base["health_score"] and cand["total_tokens"] == base["total_tokens"]:
        verdict = "unchanged"

    return {
        "plugin_id": PLUGIN_ID,
        "verdict": verdict,
        "step_delta": cand["step_count"] - base["step_count"],
        "token_delta": cand["total_tokens"] - base["total_tokens"],
        "latency_delta_ms": round(cand["total_latency_ms"] - base["total_latency_ms"], 2),
        "loop_delta": cand["loop_count"] - base["loop_count"],
        "error_delta": cand["error_count"] - base["error_count"],
        "health_score_delta": cand["health_score"] - base["health_score"],
        "baseline_summary": {"steps": base["step_count"], "tokens": base["total_tokens"], "loops": base["loop_count"], "errors": base["error_count"], "health_score": base["health_score"]},
        "candidate_summary": {"steps": cand["step_count"], "tokens": cand["total_tokens"], "loops": cand["loop_count"], "errors": cand["error_count"], "health_score": cand["health_score"]},
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_trace":
        return audit_trace(
            steps=args.get("steps"),
            jsonl=args.get("jsonl"),
            repeat_threshold=int(args.get("repeat_threshold", 2)),
            error_streak_threshold=int(args.get("error_streak_threshold", 3)),
        )
    if name == "profile_latency":
        return profile_latency(steps=args.get("steps"), jsonl=args.get("jsonl"))
    if name == "build_replay_summary":
        return build_replay_summary(
            steps=args.get("steps"),
            jsonl=args.get("jsonl"),
            max_entries=int(args.get("max_entries", 50)),
        )
    if name == "diff_traces":
        return diff_traces(
            baseline_steps=args["baseline_steps"],
            candidate_steps=args["candidate_steps"],
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Agent Trajectory Trace & Loop Auditor CLI")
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
