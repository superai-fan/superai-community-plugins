"""Pure-stdlib 5-field cron expander, collision detector, blackout checker, and stagger optimizer."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

PLUGIN_ID = "superai-cron-overlap-audit"

_MONTH_NAMES = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}
_DOW_NAMES = {"SUN": 0, "MON": 1, "TUE": 2, "WED": 3, "THU": 4, "FRI": 5, "SAT": 6}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "expand_cron",
        "description": "Expand a 5-field cron expression over a time horizon into UTC ISO timestamps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expr": {"type": "string"},
                "start_iso": {"type": "string"},
                "horizon_hours": {"type": "number", "minimum": 0.1, "maximum": 744},
                "max_runs": {"type": "integer", "minimum": 1, "maximum": 5000},
            },
            "required": ["expr", "start_iso"],
        },
    },
    {
        "name": "detect_collisions",
        "description": "Detect minute-level concurrent job spikes and thundering-herd schedules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "start_iso": {"type": "string"},
                "horizon_hours": {"type": "number", "minimum": 0.5, "maximum": 168},
                "max_concurrent": {"type": "integer", "minimum": 1},
            },
            "required": ["jobs", "start_iso"],
        },
    },
    {
        "name": "check_blackout_windows",
        "description": "Check scheduled cron runs against maintenance or blackout time windows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "blackouts": {"type": "array", "items": {"type": "object"}},
                "start_iso": {"type": "string"},
                "horizon_hours": {"type": "number", "minimum": 0.5, "maximum": 168},
            },
            "required": ["jobs", "blackouts", "start_iso"],
        },
    },
    {
        "name": "suggest_stagger",
        "description": "Suggest staggered minute offsets to flatten concurrent cron job spikes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "start_iso": {"type": "string"},
                "horizon_hours": {"type": "number", "minimum": 1, "maximum": 48},
            },
            "required": ["jobs", "start_iso"],
        },
    },
    {
        "name": "audit_cron_suite",
        "description": "Run combined collision, blackout, and hygiene scoring on a cron suite.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "start_iso": {"type": "string"},
                "horizon_hours": {"type": "number", "minimum": 0.5, "maximum": 168},
                "max_concurrent": {"type": "integer", "minimum": 1},
                "blackouts": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["jobs", "start_iso"],
        },
    },
]


def _parse_iso(ts: str) -> datetime:
    raw = str(ts).strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(second=0, microsecond=0)


def _parse_token(tok: str, lo: int, hi: int, names: dict[str, int] | None = None, is_dow: bool = False) -> set[int]:
    tok = tok.strip().upper()
    if "/" in tok:
        base, step_s = tok.split("/", 1)
        step = int(step_s)
        if step < 1:
            raise ValueError(f"cron step must be >= 1: '{tok}'")
    else:
        base, step = tok, 1

    def to_int(val: str) -> int:
        if names and val in names:
            return names[val]
        n = int(val)
        if is_dow and n == 7:
            return 0
        return n

    if base == "*":
        r_lo, r_hi = lo, hi
    elif "-" in base:
        a, b = base.split("-", 1)
        r_lo, r_hi = to_int(a), to_int(b)
    else:
        single = to_int(base)
        if not (lo <= single <= hi):
            raise ValueError(f"cron value {single} out of range [{lo}, {hi}]")
        if "/" in tok:
            r_lo, r_hi = single, hi
        else:
            return {single}

    if not (lo <= r_lo <= r_hi <= hi):
        raise ValueError(f"cron range [{r_lo}, {r_hi}] out of bounds [{lo}, {hi}]")
    return set(range(r_lo, r_hi + 1, step))


def _parse_field(field: str, lo: int, hi: int, names: dict[str, int] | None = None, is_dow: bool = False) -> set[int]:
    vals: set[int] = set()
    for part in field.split(","):
        if not part.strip():
            raise ValueError(f"empty item in cron field '{field}'")
        vals.update(_parse_token(part, lo, hi, names=names, is_dow=is_dow))
    return vals


def _parse_cron(expr: str) -> dict[str, Any]:
    parts = expr.strip().split()
    if len(parts) != 5:
        raise ValueError(f"expected 5-field cron expression, got {len(parts)} fields: '{expr}'")
    return {
        "minutes": _parse_field(parts[0], 0, 59),
        "hours": _parse_field(parts[1], 0, 23),
        "dom": _parse_field(parts[2], 1, 31),
        "months": _parse_field(parts[3], 1, 12, names=_MONTH_NAMES),
        "dow": _parse_field(parts[4], 0, 6, names=_DOW_NAMES, is_dow=True),
        "dom_star": parts[2].strip() == "*",
        "dow_star": parts[4].strip() == "*",
        "raw_parts": parts,
    }


def _cron_matches(parsed: dict[str, Any], dt: datetime) -> bool:
    if dt.month not in parsed["months"] or dt.hour not in parsed["hours"] or dt.minute not in parsed["minutes"]:
        return False
    # Python weekday(): Mon=0..Sun=6; cron dow: Sun=0..Sat=6.
    cron_dow = (dt.weekday() + 1) % 7
    dom_match = dt.day in parsed["dom"]
    dow_match = cron_dow in parsed["dow"]
    if parsed["dom_star"] and parsed["dow_star"]:
        return True
    if parsed["dom_star"]:
        return dow_match
    if parsed["dow_star"]:
        return dom_match
    return dom_match or dow_match


def expand_cron(
    expr: str,
    start_iso: str,
    horizon_hours: float = 24.0,
    max_runs: int = 1000,
) -> dict[str, Any]:
    """Expand a 5-field cron expression over horizon_hours into UTC ISO timestamps."""
    if not (0.0 < horizon_hours <= 744.0):
        raise ValueError("horizon_hours must be in (0, 744]")
    parsed = _parse_cron(expr)
    start = _parse_iso(start_iso)
    total_mins = int(horizon_hours * 60)
    runs: list[str] = []

    for offset in range(total_mins):
        dt = start + timedelta(minutes=offset)
        if _cron_matches(parsed, dt):
            runs.append(dt.isoformat())
            if len(runs) >= max_runs:
                break

    return {
        "expr": expr,
        "start_iso": start.isoformat(),
        "horizon_hours": horizon_hours,
        "run_count": len(runs),
        "truncated": len(runs) >= max_runs,
        "runs": runs,
    }


def detect_collisions(
    jobs: list[dict[str, Any]],
    start_iso: str,
    horizon_hours: float = 24.0,
    max_concurrent: int = 2,
) -> dict[str, Any]:
    """Detect minute-level concurrent job spikes across cron definitions."""
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("jobs must be a non-empty list")
    if max_concurrent < 1:
        raise ValueError("max_concurrent must be >= 1")

    by_minute: dict[str, list[str]] = {}
    top_of_hour_jobs = 0
    for idx, job in enumerate(jobs):
        jid = str(job.get("id") or f"job_{idx + 1}")
        expr = str(job["expr"])
        parsed = _parse_cron(expr)
        if 0 in parsed["minutes"] and len(parsed["minutes"]) <= 4:
            top_of_hour_jobs += 1
        exp = expand_cron(expr, start_iso, horizon_hours=horizon_hours, max_runs=2000)
        for ts in exp["runs"]:
            by_minute.setdefault(ts, []).append(jid)

    collisions = [
        {"at_iso": ts, "count": len(jids), "jobs": sorted(jids)}
        for ts, jids in sorted(by_minute.items())
        if len(jids) > max_concurrent
    ]
    peak = max((len(v) for v in by_minute.values()), default=0)
    return {
        "job_count": len(jobs),
        "max_concurrent_allowed": max_concurrent,
        "peak_concurrent": peak,
        "collision_minute_count": len(collisions),
        "top_of_hour_job_count": top_of_hour_jobs,
        "collisions": collisions[:50],
    }


def check_blackout_windows(
    jobs: list[dict[str, Any]],
    blackouts: list[dict[str, Any]],
    start_iso: str,
    horizon_hours: float = 24.0,
) -> dict[str, Any]:
    """Check cron schedules against maintenance/blackout windows."""
    if not isinstance(jobs, list) or not isinstance(blackouts, list):
        raise ValueError("jobs and blackouts must be lists")

    windows: list[tuple[str, datetime, datetime]] = []
    for idx, bw in enumerate(blackouts):
        name = str(bw.get("name") or f"blackout_{idx + 1}")
        w_start = _parse_iso(str(bw["start_iso"]))
        w_end = _parse_iso(str(bw["end_iso"]))
        if w_end <= w_start:
            raise ValueError(f"blackout '{name}': end_iso must be > start_iso")
        windows.append((name, w_start, w_end))

    impacts: list[dict[str, Any]] = []
    for idx, job in enumerate(jobs):
        jid = str(job.get("id") or f"job_{idx + 1}")
        exp = expand_cron(str(job["expr"]), start_iso, horizon_hours=horizon_hours, max_runs=2000)
        for ts in exp["runs"]:
            dt = _parse_iso(ts)
            for name, w_start, w_end in windows:
                if w_start <= dt < w_end:
                    impacts.append({"job": jid, "at_iso": ts, "blackout": name})

    return {
        "blackout_count": len(windows),
        "impacted_run_count": len(impacts),
        "impacted_jobs": sorted({i["job"] for i in impacts}),
        "impacts": impacts[:100],
    }


def suggest_stagger(
    jobs: list[dict[str, Any]],
    start_iso: str,
    horizon_hours: float = 24.0,
) -> dict[str, Any]:
    """Suggest staggered minute offsets to flatten peak cron concurrency."""
    before = detect_collisions(jobs, start_iso, horizon_hours=horizon_hours, max_concurrent=1)
    recommendations: list[dict[str, Any]] = []
    staggered_jobs: list[dict[str, Any]] = []
    used_offsets: dict[int, int] = {}

    for idx, job in enumerate(jobs):
        jid = str(job.get("id") or f"job_{idx + 1}")
        expr = str(job["expr"])
        parts = expr.strip().split()
        if len(parts) != 5:
            raise ValueError(f"job '{jid}': invalid cron expression '{expr}'")
        min_field = parts[0]
        if min_field.isdigit():
            # Assign deterministic spread avoiding crowded minutes.
            base_m = int(min_field)
            offset = (idx * 7) % 60
            new_m = (base_m + offset) % 60
            while used_offsets.get(new_m, 0) >= 1 and len(used_offsets) < 60:
                new_m = (new_m + 1) % 60
            used_offsets[new_m] = used_offsets.get(new_m, 0) + 1
            new_expr = " ".join([str(new_m)] + parts[1:])
        else:
            new_expr = expr
        staggered_jobs.append({"id": jid, "expr": new_expr})
        recommendations.append({"id": jid, "original_expr": expr, "suggested_expr": new_expr, "changed": new_expr != expr})

    after = detect_collisions(staggered_jobs, start_iso, horizon_hours=horizon_hours, max_concurrent=1)
    return {
        "peak_before": before["peak_concurrent"],
        "peak_after": after["peak_concurrent"],
        "collisions_before": before["collision_minute_count"],
        "collisions_after": after["collision_minute_count"],
        "recommendations": recommendations,
    }


def audit_cron_suite(
    jobs: list[dict[str, Any]],
    start_iso: str,
    horizon_hours: float = 24.0,
    max_concurrent: int = 2,
    blackouts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run combined collision, blackout, and hygiene scoring on a cron suite."""
    col = detect_collisions(jobs, start_iso, horizon_hours=horizon_hours, max_concurrent=max_concurrent)
    bw = check_blackout_windows(jobs, blackouts or [], start_iso, horizon_hours=horizon_hours)
    score = 100
    findings: list[dict[str, str]] = []
    if col["collision_minute_count"] > 0:
        score -= min(40, 10 + col["collision_minute_count"] * 5)
        findings.append({"severity": "high", "code": "cron_collisions", "message": f"Found {col['collision_minute_count']} minutes exceeding max_concurrent={max_concurrent}."})
    if col["top_of_hour_job_count"] >= 3:
        score -= 15
        findings.append({"severity": "medium", "code": "thundering_herd_hour", "message": f"{col['top_of_hour_job_count']} jobs trigger on minute :00."})
    if bw["impacted_run_count"] > 0:
        score -= min(30, bw["impacted_run_count"] * 5)
        findings.append({"severity": "medium", "code": "blackout_overlap", "message": f"{bw['impacted_run_count']} runs fall inside blackout windows."})

    score = max(0, score)
    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {
        "score": score,
        "verdict": verdict,
        "collisions": col,
        "blackouts": bw,
        "findings": findings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "expand_cron":
            result = expand_cron(
                expr=str(args["expr"]),
                start_iso=str(args["start_iso"]),
                horizon_hours=float(args.get("horizon_hours", 24.0)),
                max_runs=int(args.get("max_runs", 1000)),
            )
        elif tool_name == "detect_collisions":
            result = detect_collisions(
                jobs=args["jobs"],
                start_iso=str(args["start_iso"]),
                horizon_hours=float(args.get("horizon_hours", 24.0)),
                max_concurrent=int(args.get("max_concurrent", 2)),
            )
        elif tool_name == "check_blackout_windows":
            result = check_blackout_windows(
                jobs=args["jobs"],
                blackouts=args["blackouts"],
                start_iso=str(args["start_iso"]),
                horizon_hours=float(args.get("horizon_hours", 24.0)),
            )
        elif tool_name == "suggest_stagger":
            result = suggest_stagger(
                jobs=args["jobs"],
                start_iso=str(args["start_iso"]),
                horizon_hours=float(args.get("horizon_hours", 24.0)),
            )
        elif tool_name == "audit_cron_suite":
            result = audit_cron_suite(
                jobs=args["jobs"],
                start_iso=str(args["start_iso"]),
                horizon_hours=float(args.get("horizon_hours", 24.0)),
                max_concurrent=int(args.get("max_concurrent", 2)),
                blackouts=args.get("blackouts"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Cron overlap and thundering-herd auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
