"""Feature-flag and remote-config registry auditor and rollout evaluator (pure stdlib)."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-remote-config-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_feature_flags",
        "description": "Audit feature-flag registries for stale, expired, dead-segment, and kill-switch risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "flags": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string"},
                "stale_days": {"type": "integer"},
                "active_segments": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["flags"],
        },
    },
    {
        "name": "detect_flag_cycles",
        "description": "Detect circular depends_on links and missing prerequisite flag keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "flags": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["flags"],
        },
    },
    {
        "name": "simulate_flag_eval",
        "description": "Deterministically evaluate a feature flag for a user_id and segment.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "flags": {"type": "array", "items": {"type": "object"}},
                "flag_key": {"type": "string"},
                "user_id": {"type": "string"},
                "segment": {"type": "string"},
            },
            "required": ["flags", "flag_key", "user_id"],
        },
    },
    {
        "name": "render_flag_cleanup_md",
        "description": "Generate a Markdown feature-flag cleanup backlog report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "flags": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string"},
                "stale_days": {"type": "integer"},
            },
            "required": ["flags"],
        },
    },
]


def _parse_date(raw: Any, fallback: dt.date | None = None) -> dt.date | None:
    if raw is None or not str(raw).strip():
        return fallback
    text = str(raw).strip()
    if "T" in text:
        text = text.split("T", 1)[0]
    try:
        return dt.date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date: {raw}") from exc


def detect_flag_cycles(flags: list[dict[str, Any]]) -> dict[str, Any]:
    """Check flag dependency graphs for cycles and unknown prerequisites."""
    if not isinstance(flags, list):
        raise ValueError("flags must be a list")
    graph: dict[str, list[str]] = {}
    for idx, fl in enumerate(flags):
        if not isinstance(fl, dict) or not fl.get("key"):
            raise ValueError(f"flags[{idx}] must include key")
        k = str(fl["key"]).strip()
        deps = [str(d).strip() for d in (fl.get("depends_on") or []) if str(d).strip()]
        graph[k] = deps

    missing_deps: list[dict[str, str]] = []
    for k, deps in graph.items():
        for d in deps:
            if d not in graph:
                missing_deps.append({"flag": k, "missing_dependency": d})

    color: dict[str, int] = {k: 0 for k in graph}
    cycles: list[str] = []

    def _dfs(u: str) -> None:
        color[u] = 1
        for v in graph.get(u, []):
            if v not in color:
                continue
            if color[v] == 1:
                cycles.append(f"{u}->{v}")
            elif color[v] == 0:
                _dfs(v)
        color[u] = 2

    for k in graph:
        if color[k] == 0:
            _dfs(k)

    return {
        "plugin_id": PLUGIN_ID,
        "flag_count": len(graph),
        "has_cycle": len(cycles) > 0,
        "cycles": cycles,
        "missing_dependencies": missing_deps,
    }


def audit_feature_flags(
    flags: list[dict[str, Any]],
    reference_date: str | None = None,
    stale_days: int = 90,
    active_segments: list[str] | None = None,
) -> dict[str, Any]:
    """Audit feature flags for staleness, expiry, dead segments, and missing kill switches."""
    if not isinstance(flags, list) or stale_days < 1:
        raise ValueError("flags must be a list and stale_days >= 1")
    ref = _parse_date(reference_date, fallback=dt.date(2026, 12, 26))
    assert ref is not None
    seg_set = {str(s).strip() for s in active_segments} if active_segments is not None else None

    findings: list[dict[str, str]] = []
    for idx, fl in enumerate(flags):
        if not isinstance(fl, dict) or not fl.get("key"):
            raise ValueError(f"flags[{idx}] must include key")
        key = str(fl["key"]).strip()
        rollout = float(fl.get("rollout_pct", 0.0))
        owner = str(fl.get("owner") or "").strip()
        risk_tier = str(fl.get("risk_tier") or "normal").strip().lower()
        kill_switch = bool(fl.get("kill_switch", False))
        created = _parse_date(fl.get("created_at"))
        expires = _parse_date(fl.get("expires_at"))
        segments = [str(s).strip() for s in (fl.get("segments") or []) if str(s).strip()]

        if not owner:
            findings.append({"flag": key, "code": "FLG-001", "severity": "warning", "message": "Missing flag owner."})
        if expires is not None and expires < ref:
            findings.append({"flag": key, "code": "FLG-002", "severity": "high", "message": f"Flag expired on {expires.isoformat()}."})
        if rollout >= 100.0 and created is not None and (ref - created).days >= stale_days:
            findings.append({
                "flag": key,
                "code": "FLG-003",
                "severity": "warning",
                "message": f"Flag at 100% rollout for {(ref - created).days} days; schedule removal.",
            })
        if risk_tier in {"high", "critical"} and not kill_switch:
            findings.append({"flag": key, "code": "FLG-004", "severity": "critical", "message": "High-risk flag missing kill_switch."})
        if seg_set is not None:
            for seg in segments:
                if seg not in seg_set:
                    findings.append({"flag": key, "code": "FLG-005", "severity": "warning", "message": f"References inactive/unknown segment '{seg}'."})

    cyc = detect_flag_cycles(flags)
    for c in cyc["cycles"]:
        findings.append({"flag": c.split("->", 1)[0], "code": "FLG-006", "severity": "critical", "message": f"Cyclic dependency detected: {c}."})
    for m in cyc["missing_dependencies"]:
        findings.append({"flag": m["flag"], "code": "FLG-007", "severity": "high", "message": f"Missing prerequisite flag '{m['missing_dependency']}'."})

    crit = sum(1 for f in findings if f["severity"] == "critical")
    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if crit > 0 else ("warn" if high > 0 or warn > 0 else "pass")
    return {
        "plugin_id": PLUGIN_ID,
        "reference_date": ref.isoformat(),
        "flag_count": len(flags),
        "status": status,
        "critical_count": crit,
        "high_count": high,
        "warning_count": warn,
        "findings": findings,
    }


def _bucket_pct(flag_key: str, user_id: str) -> float:
    digest = hashlib.sha256(f"{flag_key}:{user_id}".encode("utf-8")).hexdigest()
    return (int(digest[:8], 16) % 10000) / 100.0


def simulate_flag_eval(
    flags: list[dict[str, Any]],
    flag_key: str,
    user_id: str,
    segment: str = "default",
) -> dict[str, Any]:
    """Deterministically evaluate a feature flag including prerequisite dependencies."""
    by_key = {str(f["key"]).strip(): f for f in flags if isinstance(f, dict) and f.get("key")}
    if flag_key not in by_key:
        raise ValueError(f"Unknown flag_key: {flag_key}")

    visiting: set[str] = set()

    def _eval(k: str) -> tuple[bool, str]:
        if k in visiting:
            return False, "cycle_detected"
        visiting.add(k)
        fl = by_key[k]
        for dep in (fl.get("depends_on") or []):
            dk = str(dep).strip()
            if dk not in by_key:
                visiting.discard(k)
                return False, f"missing_dependency:{dk}"
            ok, _ = _eval(dk)
            if not ok:
                visiting.discard(k)
                return False, f"prerequisite_off:{dk}"
        segs = [str(s).strip() for s in (fl.get("segments") or []) if str(s).strip()]
        if segs and segment not in segs:
            visiting.discard(k)
            return False, "segment_mismatch"
        rollout = float(fl.get("rollout_pct", 0.0))
        bucket = _bucket_pct(k, user_id)
        visiting.discard(k)
        if bucket < rollout:
            return True, f"bucket_{bucket:.2f}_in_{rollout:.1f}pct"
        return False, f"bucket_{bucket:.2f}_outside_{rollout:.1f}pct"

    enabled, reason = _eval(flag_key)
    return {
        "plugin_id": PLUGIN_ID,
        "flag_key": flag_key,
        "user_id": user_id,
        "segment": segment,
        "enabled": enabled,
        "bucket_pct": round(_bucket_pct(flag_key, user_id), 2),
        "reason": reason,
    }


def render_flag_cleanup_md(
    flags: list[dict[str, Any]],
    reference_date: str | None = None,
    stale_days: int = 90,
) -> dict[str, Any]:
    """Emit a Markdown cleanup report for feature-flag governance."""
    audit = audit_feature_flags(flags, reference_date=reference_date, stale_days=stale_days)
    lines = [
        f"# Feature-Flag Cleanup Report ({audit['reference_date']})",
        f"- **Status**: `{audit['status']}` (critical: {audit['critical_count']}, high: {audit['high_count']}, warning: {audit['warning_count']})",
        "",
        "| Severity | Code | Flag | Finding |",
        "| --- | --- | --- | --- |",
    ]
    for f in audit["findings"]:
        lines.append(f"| {f['severity']} | {f['code']} | `{f['flag']}` | {f['message']} |")
    return {"plugin_id": PLUGIN_ID, "status": audit["status"], "markdown_report": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for remote-config-qa."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_feature_flags":
        return audit_feature_flags(**args)
    if name == "detect_flag_cycles":
        return detect_flag_cycles(**args)
    if name == "simulate_flag_eval":
        return simulate_flag_eval(**args)
    if name == "render_flag_cleanup_md":
        return render_flag_cleanup_md(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Feature-flag and remote-config rollout auditor.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
