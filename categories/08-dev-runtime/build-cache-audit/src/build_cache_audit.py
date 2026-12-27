"""Pure-stdlib offline CI and container build-cache hit-rate and invalidation auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-build-cache-audit"

_VOLATILE_PATTERNS: tuple[tuple[str, str, str], ...] = (
    (r"(?:\d{4}-\d{2}-\d{2}|\bdate\b|timestamp|epoch|\$\{?now)", "timestamp", "Avoid date/timestamp components in cache keys; hash lockfiles instead."),
    (r"(?:github\.sha|commit_sha|git_sha|\bsha\b|\b[0-9a-f]{40}\b)", "commit_sha", "Per-commit SHAs bust caches on every push; use lockfile hashes with restore-keys."),
    (r"(?:random|uuid|\brun_id\b|build_number|job_id)", "volatile_id", "Unique run/build IDs guarantee cache misses; key on deterministic inputs."),
    (r":latest\b", "unpinned_tag", "Unpinned ':latest' tag drifts silently; pin exact versions or digests."),
    (r"\*\.\*|\*\*", "broad_glob", "Overly broad glob hashes may include unrelated files and trigger churn."),
)

_BUILDKIT_STEP_RE = re.compile(r"^#\d+\s+\[([^\]]+)\]\s+(.+?)(?:\s+([\d.]+)s)?$", re.MULTILINE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_cache_events",
        "description": "Compute hit rate, wasted time, byte savings, and cascade invalidations from cache events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "description": "List of {step, hit, duration_s, bytes?, cache_key?} objects."},
            },
            "required": ["events"],
        },
    },
    {
        "name": "parse_build_log",
        "description": "Parse BuildKit-style build logs into normalized cache event objects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {"type": "string"},
            },
            "required": ["log_text"],
        },
    },
    {
        "name": "audit_cache_keys",
        "description": "Audit CI cache keys for volatile patterns (timestamps, SHAs, run IDs, :latest).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "keys": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["keys"],
        },
    },
    {
        "name": "rank_cache_fixes",
        "description": "Rank build steps by highest ROI to optimize based on miss frequency and wasted time.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array"},
                "top_n": {"type": "integer"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "compare_snapshots",
        "description": "Compare baseline vs candidate cache event lists and report hit-rate and time deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "array"},
                "candidate": {"type": "array"},
            },
            "required": ["baseline", "candidate"],
        },
    },
]


def _validate_events(events: Any) -> list[dict[str, Any]]:
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list")
    norm: list[dict[str, Any]] = []
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"Event at index {idx} must be an object")
        step = str(ev.get("step") or f"step-{idx + 1}")
        hit = bool(ev.get("hit", False))
        dur = max(0.0, float(ev.get("duration_s", 0.0)))
        nbytes = max(0, int(ev.get("bytes", 0)))
        key = str(ev.get("cache_key", ""))
        norm.append({"step": step, "hit": hit, "duration_s": dur, "bytes": nbytes, "cache_key": key})
    return norm


def analyze_cache_events(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyze cache hit rates, wasted seconds, byte savings, and per-step stats."""
    norm = _validate_events(events)
    hits = sum(1 for e in norm if e["hit"])
    misses = len(norm) - hits
    hit_rate = round((hits / len(norm)) * 100.0, 2)
    saved_s = round(sum(e["duration_s"] for e in norm if e["hit"]), 3)
    wasted_s = round(sum(e["duration_s"] for e in norm if not e["hit"]), 3)
    saved_bytes = sum(e["bytes"] for e in norm if e["hit"])
    missed_bytes = sum(e["bytes"] for e in norm if not e["hit"])

    by_step: dict[str, dict[str, Any]] = defaultdict(lambda: {"hits": 0, "misses": 0, "wasted_s": 0.0, "saved_s": 0.0, "bytes_saved": 0})
    for e in norm:
        bucket = by_step[e["step"]]
        if e["hit"]:
            bucket["hits"] += 1
            bucket["saved_s"] += e["duration_s"]
            bucket["bytes_saved"] += e["bytes"]
        else:
            bucket["misses"] += 1
            bucket["wasted_s"] += e["duration_s"]

    step_rows: list[dict[str, Any]] = []
    for step, st in sorted(by_step.items()):
        total = st["hits"] + st["misses"]
        step_rows.append({
            "step": step,
            "hits": st["hits"],
            "misses": st["misses"],
            "hit_rate_pct": round((st["hits"] / total) * 100.0, 2),
            "wasted_s": round(st["wasted_s"], 3),
            "saved_s": round(st["saved_s"], 3),
            "bytes_saved": st["bytes_saved"],
        })

    # Detect cascade invalidation: first miss followed by consecutive downstream misses.
    cascade_indices: list[str] = []
    seen_miss = False
    for e in norm:
        if not e["hit"] and not seen_miss:
            seen_miss = True
            cascade_indices.append(e["step"])
        elif not e["hit"] and seen_miss:
            cascade_indices.append(e["step"])
        else:
            seen_miss = False
            if len(cascade_indices) >= 2:
                break
            cascade_indices = []
    cascade = cascade_indices if len(cascade_indices) >= 2 else []

    grade = "A" if hit_rate >= 85 else "B" if hit_rate >= 70 else "C" if hit_rate >= 50 else "D" if hit_rate >= 30 else "F"
    return {
        "total_events": len(norm),
        "hits": hits,
        "misses": misses,
        "hit_rate_pct": hit_rate,
        "grade": grade,
        "saved_s": saved_s,
        "wasted_s": wasted_s,
        "saved_bytes": saved_bytes,
        "missed_bytes": missed_bytes,
        "cascade_miss_run": cascade,
        "steps": step_rows,
    }


def parse_build_log(log_text: str) -> dict[str, Any]:
    """Parse BuildKit-style text build logs into cache event dicts."""
    if not isinstance(log_text, str) or not log_text.strip():
        raise ValueError("log_text must be a non-empty string")
    events: list[dict[str, Any]] = []
    for line in log_text.splitlines():
        s = line.strip()
        if not s:
            continue
        m = _BUILDKIT_STEP_RE.match(s)
        if m:
            step_lbl = m.group(1).strip()
            body = m.group(2).strip()
            is_cached = "CACHED" in body.upper()
            dur = float(m.group(3)) if m.group(3) else (0.0 if is_cached else 1.0)
            events.append({"step": step_lbl, "hit": is_cached, "duration_s": dur, "bytes": 0, "cache_key": ""})
        elif s.upper().startswith(("CACHED ", "MISS ")):
            is_cached = s.upper().startswith("CACHED ")
            rest = s.split(None, 1)[1].strip()
            dur_m = re.search(r"([\d.]+)s\b", rest)
            dur = float(dur_m.group(1)) if dur_m else (0.0 if is_cached else 1.0)
            events.append({"step": rest.split()[0], "hit": is_cached, "duration_s": dur, "bytes": 0, "cache_key": ""})

    if not events:
        raise ValueError("No BuildKit/cache step entries recognized in log_text")
    return {"event_count": len(events), "events": events}


def audit_cache_keys(keys: list[str]) -> dict[str, Any]:
    """Audit CI cache keys for volatile patterns causing needless misses."""
    if not isinstance(keys, list):
        raise ValueError("keys must be a list of strings")
    findings: list[dict[str, Any]] = []
    volatile_keys: set[str] = set()

    for raw in keys:
        key = str(raw)
        for pattern, kind, advice in _VOLATILE_PATTERNS:
            if re.search(pattern, key, re.IGNORECASE):
                volatile_keys.add(key)
                findings.append({"key": key, "kind": kind, "advice": advice})

    return {
        "checked_count": len(keys),
        "volatile_count": len(volatile_keys),
        "findings": findings,
    }


def rank_cache_fixes(events: list[dict[str, Any]], top_n: int = 5) -> dict[str, Any]:
    """Rank steps with the highest wasted duration and miss count."""
    analysis = analyze_cache_events(events)
    ranked = [s for s in analysis["steps"] if s["misses"] > 0]
    for row in ranked:
        row["roi_score"] = round(row["wasted_s"] * 1.5 + row["misses"] * 2.0, 2)
        row["recommendation"] = (
            "Separate volatile inputs into later steps and key cache on lockfile hash."
            if row["hit_rate_pct"] < 50
            else "Investigate intermittent invalidation and pin dependency inputs."
        )
    ranked.sort(key=lambda r: r["roi_score"], reverse=True)
    return {"total_steps_with_misses": len(ranked), "fixes": ranked[: max(1, int(top_n))]}


def compare_snapshots(baseline: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare baseline vs candidate cache snapshots."""
    b = analyze_cache_events(baseline)
    c = analyze_cache_events(candidate)
    hit_delta = round(c["hit_rate_pct"] - b["hit_rate_pct"], 2)
    time_delta = round(c["wasted_s"] - b["wasted_s"], 3)
    verdict = "improved" if (hit_delta > 0 or time_delta < 0) else ("regressed" if (hit_delta < 0 or time_delta > 0) else "unchanged")
    return {
        "verdict": verdict,
        "baseline_hit_rate_pct": b["hit_rate_pct"],
        "candidate_hit_rate_pct": c["hit_rate_pct"],
        "hit_rate_delta_pct": hit_delta,
        "baseline_wasted_s": b["wasted_s"],
        "candidate_wasted_s": c["wasted_s"],
        "wasted_s_delta": time_delta,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "analyze_cache_events":
            result = analyze_cache_events(payload["events"])
        elif name == "parse_build_log":
            result = parse_build_log(payload["log_text"])
        elif name == "audit_cache_keys":
            result = audit_cache_keys(payload["keys"])
        elif name == "rank_cache_fixes":
            result = rank_cache_fixes(payload["events"], top_n=int(payload.get("top_n", 5)))
        elif name == "compare_snapshots":
            result = compare_snapshots(payload["baseline"], payload["candidate"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline build cache hit-rate auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
