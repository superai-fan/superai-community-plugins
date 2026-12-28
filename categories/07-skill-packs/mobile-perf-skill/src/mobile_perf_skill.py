"""Offline mobile performance and battery review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-perf-skill"

_VALID_CONFLICT_STRATEGIES = {"last_write_wins", "crdt", "server_wins", "client_merge", "prompt_user"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_startup_budget",
        "description": "Audit cold/warm start durations and blocking main-thread init phases.",
        "input_schema": {
            "type": "object",
            "properties": {
                "cold_start_ms": {"type": "number"},
                "cold_budget_ms": {"type": "number"},
                "warm_start_ms": {"type": "number"},
                "warm_budget_ms": {"type": "number"},
                "init_phases": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["cold_start_ms"],
        },
    },
    {
        "name": "audit_frame_and_memory",
        "description": "Evaluate p95 frame time, jank rate, peak memory headroom, and leak count.",
        "input_schema": {
            "type": "object",
            "properties": {
                "target_hz": {"type": "integer"},
                "p95_frame_ms": {"type": "number"},
                "jank_pct": {"type": "number"},
                "peak_memory_mb": {"type": "number"},
                "memory_budget_mb": {"type": "number"},
                "retained_leaks": {"type": "integer"},
            },
            "required": ["p95_frame_ms", "peak_memory_mb"],
        },
    },
    {
        "name": "audit_battery_background",
        "description": "Audit background sync batching, wakeups/hour, backoff, and sensor usage.",
        "input_schema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "max_wakeups_per_hour": {"type": "integer"},
            },
            "required": ["jobs"],
        },
    },
    {
        "name": "audit_offline_resilience",
        "description": "Check local cache, durable write queue, conflict strategy, and compression.",
        "input_schema": {
            "type": "object",
            "properties": {
                "offline_read_cache": {"type": "boolean"},
                "write_queue_persistent": {"type": "boolean"},
                "retry_with_backoff_jitter": {"type": "boolean"},
                "conflict_strategy": {"type": "string"},
                "payload_compression": {"type": "boolean"},
                "max_offline_queue_mb": {"type": "number"},
            },
            "required": [],
        },
    },
    {
        "name": "render_mobile_perf_report",
        "description": "Render a Markdown mobile performance and battery sign-off report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "app_name": {"type": "string"},
                "startup": {"type": "object"},
                "frame_memory": {"type": "object"},
                "battery_jobs": {"type": "array", "items": {"type": "object"}},
                "offline": {"type": "object"},
            },
            "required": ["app_name"],
        },
    },
]


def _audit_startup_budget(args: dict[str, Any]) -> dict[str, Any]:
    cold_ms = float(args.get("cold_start_ms", -1))
    cold_budget = float(args.get("cold_budget_ms", 1800.0))
    warm_ms = float(args.get("warm_start_ms", 0.0))
    warm_budget = float(args.get("warm_budget_ms", 600.0))
    phases = args.get("init_phases", [])
    if cold_ms < 0 or cold_budget <= 0 or warm_ms < 0 or warm_budget <= 0:
        raise ValueError("startup times must be non-negative and budgets positive")
    if not isinstance(phases, list):
        raise ValueError("init_phases must be a list")

    blockers: list[str] = []
    warnings: list[str] = []
    heavy_main: list[dict[str, Any]] = []

    if cold_ms > cold_budget:
        blockers.append(f"Cold start ({cold_ms}ms) exceeds budget ({cold_budget}ms).")
    elif cold_ms > cold_budget * 0.85:
        warnings.append(f"Cold start ({cold_ms}ms) is within 15% of budget ({cold_budget}ms).")

    if warm_ms > warm_budget:
        blockers.append(f"Warm start ({warm_ms}ms) exceeds budget ({warm_budget}ms).")
    elif warm_ms > warm_budget * 0.85:
        warnings.append(f"Warm start ({warm_ms}ms) is close to budget ({warm_budget}ms).")

    for ph in phases:
        if not isinstance(ph, dict) or not ph.get("name"):
            raise ValueError("each init_phase requires a name")
        pname = str(ph["name"]).strip()
        dur = float(ph.get("duration_ms", 0.0))
        on_main = bool(ph.get("on_main_thread", False))
        blocking_io = bool(ph.get("blocking_io", False))
        if on_main and blocking_io:
            blockers.append(f"Init phase '{pname}' performs blocking I/O on the main thread.")
        if on_main and dur >= 150.0:
            heavy_main.append({"name": pname, "duration_ms": dur})
            warnings.append(f"Main-thread phase '{pname}' takes {dur}ms; defer off main thread.")

    heavy_main.sort(key=lambda x: x["duration_ms"], reverse=True)
    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "PASS")
    return {
        "status": status,
        "cold_start_ms": cold_ms,
        "cold_budget_ms": cold_budget,
        "cold_headroom_ms": round(cold_budget - cold_ms, 1),
        "warm_start_ms": warm_ms,
        "warm_budget_ms": warm_budget,
        "heavy_main_thread_phases": heavy_main,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_frame_and_memory(args: dict[str, Any]) -> dict[str, Any]:
    target_hz = int(args.get("target_hz", 60))
    if target_hz not in (60, 90, 120):
        raise ValueError("target_hz must be 60, 90, or 120")
    p95_ms = float(args.get("p95_frame_ms", -1))
    jank_pct = float(args.get("jank_pct", 0.0))
    peak_mem = float(args.get("peak_memory_mb", -1))
    mem_budget = float(args.get("memory_budget_mb", 300.0))
    leaks = int(args.get("retained_leaks", 0))
    if p95_ms < 0 or peak_mem < 0 or mem_budget <= 0 or jank_pct < 0 or leaks < 0:
        raise ValueError("metrics must be non-negative and memory_budget_mb positive")

    frame_budget = round(1000.0 / target_hz, 2)
    mem_util_pct = round((peak_mem / mem_budget) * 100.0, 1)
    blockers: list[str] = []
    warnings: list[str] = []

    if p95_ms > frame_budget * 1.25:
        blockers.append(f"p95 frame time ({p95_ms}ms) exceeds {target_hz}Hz budget ({frame_budget}ms) by >25%.")
    elif p95_ms > frame_budget:
        warnings.append(f"p95 frame time ({p95_ms}ms) slightly exceeds {target_hz}Hz target ({frame_budget}ms).")

    if jank_pct > 5.0:
        blockers.append(f"Jank rate ({jank_pct}%) exceeds hard ceiling (5.0%).")
    elif jank_pct > 2.0:
        warnings.append(f"Jank rate ({jank_pct}%) above smooth target (2.0%).")

    if peak_mem > mem_budget:
        blockers.append(f"Peak memory ({peak_mem}MB) exceeds budget ({mem_budget}MB).")
    elif mem_util_pct >= 85.0:
        warnings.append(f"Peak memory utilization is {mem_util_pct}% (>= 85%).")

    if leaks > 0:
        blockers.append(f"Detected {leaks} retained memory leak(s); resolve before release.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "PASS")
    return {
        "status": status,
        "target_hz": target_hz,
        "frame_budget_ms": frame_budget,
        "p95_frame_ms": p95_ms,
        "jank_pct": jank_pct,
        "peak_memory_mb": peak_mem,
        "memory_budget_mb": mem_budget,
        "memory_utilization_pct": mem_util_pct,
        "retained_leaks": leaks,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_battery_background(args: dict[str, Any]) -> dict[str, Any]:
    jobs = args.get("jobs")
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("jobs must be a non-empty list")
    max_wakeups = int(args.get("max_wakeups_per_hour", 6))

    total_wakeups = 0
    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for job in jobs:
        if not isinstance(job, dict) or not job.get("name"):
            raise ValueError("each background job requires a name")
        jname = str(job["name"]).strip()
        wakeups = int(job.get("wakeups_per_hour", 0))
        if wakeups < 0:
            raise ValueError(f"wakeups_per_hour for '{jname}' must be non-negative")
        batched = bool(job.get("batched", False))
        backoff = bool(job.get("exponential_backoff", False))
        heavy_upload = bool(job.get("heavy_transfer", False))
        wifi_only = bool(job.get("unmetered_only", False))
        high_acc_gps = bool(job.get("continuous_high_accuracy_gps", False))
        total_wakeups += wakeups

        issues: list[str] = []
        if high_acc_gps:
            issues.append("continuous_high_accuracy_gps")
            blockers.append(f"Job '{jname}' uses continuous high-accuracy GPS in background.")
        if not batched and wakeups > 2:
            issues.append("unbatched_background_sync")
            warnings.append(f"Job '{jname}' triggers {wakeups}/hr without batching/coalescing.")
        if not backoff:
            issues.append("missing_exponential_backoff")
            warnings.append(f"Job '{jname}' lacks exponential backoff on retry.")
        if heavy_upload and not wifi_only:
            issues.append("heavy_transfer_on_cellular")
            warnings.append(f"Job '{jname}' performs heavy transfers without unmetered/Wi-Fi constraint.")

        details.append({"name": jname, "wakeups_per_hour": wakeups, "batched": batched, "issues": issues})

    if total_wakeups > max_wakeups * 2:
        blockers.append(f"Total background wakeups ({total_wakeups}/hr) far exceed cap ({max_wakeups}/hr).")
    elif total_wakeups > max_wakeups:
        warnings.append(f"Total background wakeups ({total_wakeups}/hr) exceed cap ({max_wakeups}/hr).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "PASS")
    return {
        "status": status,
        "total_wakeups_per_hour": total_wakeups,
        "max_wakeups_per_hour": max_wakeups,
        "blockers": blockers,
        "warnings": warnings,
        "jobs": details,
    }


def _audit_offline_resilience(args: dict[str, Any]) -> dict[str, Any]:
    read_cache = bool(args.get("offline_read_cache", False))
    write_queue = bool(args.get("write_queue_persistent", False))
    jitter_retry = bool(args.get("retry_with_backoff_jitter", False))
    conflict = str(args.get("conflict_strategy", "")).strip().lower()
    compression = bool(args.get("payload_compression", False))
    queue_cap = float(args.get("max_offline_queue_mb", 0.0))

    blockers: list[str] = []
    warnings: list[str] = []

    if not read_cache:
        warnings.append("Enable offline read cache so cold offline launches stay usable.")
    if not write_queue:
        blockers.append("Offline writes are not persisted in a durable queue (risk of data loss).")
    if not jitter_retry:
        warnings.append("Add backoff + jitter to offline queue flushes to prevent reconnect bursts.")
    if conflict not in _VALID_CONFLICT_STRATEGIES:
        warnings.append(f"Specify conflict_strategy from {sorted(_VALID_CONFLICT_STRATEGIES)}.")
    if not compression:
        warnings.append("Enable payload compression (e.g., gzip/brotli) to lower radio energy use.")
    if queue_cap <= 0:
        warnings.append("Define max_offline_queue_mb to cap local storage growth while offline.")

    score = 0
    score += 20 if read_cache else 0
    score += 25 if write_queue else 0
    score += 15 if jitter_retry else 0
    score += 15 if conflict in _VALID_CONFLICT_STRATEGIES else 0
    score += 15 if compression else 0
    score += 10 if queue_cap > 0 else 0

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "PASS")
    return {
        "status": status,
        "resilience_score": score,
        "conflict_strategy": conflict or "unspecified",
        "blockers": blockers,
        "warnings": warnings,
    }


def _render_mobile_perf_report(args: dict[str, Any]) -> dict[str, Any]:
    app_name = str(args.get("app_name", "")).strip()
    if not app_name:
        raise ValueError("app_name is required")

    sections: list[str] = [f"# Mobile Performance & Battery Review: {app_name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("startup"), dict):
        r = _audit_startup_budget(args["startup"])
        statuses.append(r["status"])
        sections.extend([
            "## 1. Startup Budget",
            f"- Status: **{r['status']}** (cold `{r['cold_start_ms']}/{r['cold_budget_ms']}ms`, warm `{r['warm_start_ms']}/{r['warm_budget_ms']}ms`)",
            "",
        ])

    if isinstance(args.get("frame_memory"), dict):
        r = _audit_frame_and_memory(args["frame_memory"])
        statuses.append(r["status"])
        sections.extend([
            "## 2. Frame Pacing & Memory",
            f"- Status: **{r['status']}** (p95 `{r['p95_frame_ms']}ms` vs `{r['frame_budget_ms']}ms`, jank `{r['jank_pct']}%`, mem `{r['peak_memory_mb']}/{r['memory_budget_mb']}MB`)",
            "",
        ])

    if args.get("battery_jobs"):
        r = _audit_battery_background({"jobs": args["battery_jobs"]})
        statuses.append(r["status"])
        sections.extend([
            "## 3. Battery & Background Sync",
            f"- Status: **{r['status']}** (`{r['total_wakeups_per_hour']}` wakeups/hr vs cap `{r['max_wakeups_per_hour']}`)",
            "",
        ])

    if isinstance(args.get("offline"), dict):
        r = _audit_offline_resilience(args["offline"])
        statuses.append(r["status"])
        sections.extend([
            "## 4. Offline Resilience",
            f"- Status: **{r['status']}** (score `{r['resilience_score']}/100`)",
            "",
        ])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "PASS")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "app_name": app_name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_startup_budget": _audit_startup_budget,
    "audit_frame_and_memory": _audit_frame_and_memory,
    "audit_battery_background": _audit_battery_background,
    "audit_offline_resilience": _audit_offline_resilience,
    "render_mobile_perf_report": _render_mobile_perf_report,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="mobile-perf-skill")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
