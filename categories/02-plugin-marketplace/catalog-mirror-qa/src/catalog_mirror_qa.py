"""Multi-region registry mirror consistency verifier.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-catalog-mirror-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compare_mirror_digests",
        "description": "Compare primary artifact digests against mirror regions for missing, mismatched, or extra entries.",
        "inputSchema": {
            "type": "object",
            "required": ["primary", "mirrors"],
            "properties": {
                "primary": {"type": "object"},
                "mirrors": {"type": "array"},
            },
        },
    },
    {
        "name": "audit_mirror_lag",
        "description": "Evaluate mirror sync lag seconds against warning and stale SLA thresholds.",
        "inputSchema": {
            "type": "object",
            "required": ["mirrors"],
            "properties": {
                "mirrors": {"type": "array"},
                "warn_lag_seconds": {"type": "integer"},
                "max_lag_seconds": {"type": "integer"},
            },
        },
    },
    {
        "name": "check_failover_readiness",
        "description": "Verify digest integrity and lag SLA to report failover-eligible mirrors and quorum readiness.",
        "inputSchema": {
            "type": "object",
            "required": ["primary", "mirrors"],
            "properties": {
                "primary": {"type": "object"},
                "mirrors": {"type": "array"},
                "max_lag_seconds": {"type": "integer"},
                "min_ready_mirrors": {"type": "integer"},
            },
        },
    },
    {
        "name": "plan_resync_batch",
        "description": "Build a prioritized artifact resync plan with estimated transfer bytes per mirror region.",
        "inputSchema": {
            "type": "object",
            "required": ["primary", "mirrors"],
            "properties": {
                "primary": {"type": "object"},
                "mirrors": {"type": "array"},
            },
        },
    },
    {
        "name": "render_mirror_qa_report",
        "description": "Render a Markdown multi-region mirror consistency and failover-readiness report.",
        "inputSchema": {
            "type": "object",
            "required": ["primary", "mirrors"],
            "properties": {
                "primary": {"type": "object"},
                "mirrors": {"type": "array"},
                "max_lag_seconds": {"type": "integer"},
                "title": {"type": "string"},
            },
        },
    },
]


def _normalize_artifacts(raw: Any, label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(raw, dict):
        raise ValueError(f"'{label}' must be an object mapping artifact_id -> digest/info.")
    out: dict[str, dict[str, Any]] = {}
    for key, val in raw.items():
        aid = str(key).strip()
        if not aid:
            continue
        if isinstance(val, str):
            out[aid] = {"sha256": val.strip().lower(), "bytes": 0}
        elif isinstance(val, dict):
            digest = str(val.get("sha256") or val.get("digest") or "").strip().lower()
            size = max(0, int(val.get("bytes", 0)))
            out[aid] = {"sha256": digest, "bytes": size}
        else:
            raise ValueError(f"Artifact {aid!r} in '{label}' must be a string or object.")
    return out


def _compare_one_mirror(primary: dict[str, dict[str, Any]], mirror: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(mirror, dict):
        raise ValueError("Each mirror entry must be an object.")
    region = str(mirror.get("region") or mirror.get("id") or "").strip()
    if not region:
        raise ValueError("Each mirror requires 'region' or 'id'.")
    artifacts = _normalize_artifacts(mirror.get("artifacts", {}), f"mirror[{region}].artifacts")
    p_keys = set(primary.keys())
    m_keys = set(artifacts.keys())
    missing = sorted(p_keys - m_keys)
    extra = sorted(m_keys - p_keys)
    mismatched: list[dict[str, str]] = []
    matched = 0
    for key in sorted(p_keys & m_keys):
        if primary[key]["sha256"] == artifacts[key]["sha256"]:
            matched += 1
        else:
            mismatched.append(
                {"artifact": key, "primary_sha256": primary[key]["sha256"], "mirror_sha256": artifacts[key]["sha256"]}
            )
    consistent = not missing and not mismatched and not extra
    return {
        "region": region,
        "consistent": consistent,
        "matched_count": matched,
        "missing": missing,
        "mismatched": mismatched,
        "extra": extra,
        "drift_count": len(missing) + len(mismatched) + len(extra),
    }


def _tool_compare_mirror_digests(args: dict[str, Any]) -> dict[str, Any]:
    primary = _normalize_artifacts(args.get("primary"), "primary")
    mirrors = args.get("mirrors")
    if not isinstance(mirrors, list):
        raise ValueError("'mirrors' must be a list.")
    results = [_compare_one_mirror(primary, m) for m in mirrors]
    consistent_count = sum(1 for r in results if r["consistent"])
    return {
        "primary_artifact_count": len(primary),
        "mirrors": results,
        "summary": {
            "mirror_count": len(results),
            "consistent_count": consistent_count,
            "drifted_count": len(results) - consistent_count,
            "all_consistent": consistent_count == len(results),
        },
    }


def _tool_audit_mirror_lag(args: dict[str, Any]) -> dict[str, Any]:
    mirrors = args.get("mirrors")
    if not isinstance(mirrors, list):
        raise ValueError("'mirrors' must be a list.")
    warn_lag = max(1, int(args.get("warn_lag_seconds", 60)))
    max_lag = max(warn_lag, int(args.get("max_lag_seconds", 300)))

    rows: list[dict[str, Any]] = []
    counts = {"synced": 0, "lagging": 0, "stale": 0}
    for mirror in mirrors:
        if not isinstance(mirror, dict):
            raise ValueError("Each mirror entry must be an object.")
        region = str(mirror.get("region") or mirror.get("id") or "").strip()
        if not region:
            raise ValueError("Each mirror requires 'region' or 'id'.")
        lag = max(0, int(mirror.get("lag_seconds", 0)))
        if lag > max_lag:
            status = "stale"
        elif lag > warn_lag:
            status = "lagging"
        else:
            status = "synced"
        counts[status] += 1
        rows.append({"region": region, "lag_seconds": lag, "status": status})

    max_seen = max((r["lag_seconds"] for r in rows), default=0)
    return {
        "warn_lag_seconds": warn_lag,
        "max_lag_seconds": max_lag,
        "mirrors": rows,
        "summary": {
            "mirror_count": len(rows),
            "max_lag_observed": max_seen,
            "status_counts": counts,
        },
    }


def _tool_check_failover_readiness(args: dict[str, Any]) -> dict[str, Any]:
    primary = _normalize_artifacts(args.get("primary"), "primary")
    mirrors = args.get("mirrors")
    if not isinstance(mirrors, list):
        raise ValueError("'mirrors' must be a list.")
    max_lag = max(1, int(args.get("max_lag_seconds", 300)))
    min_ready = max(1, int(args.get("min_ready_mirrors", 2)))

    evaluations: list[dict[str, Any]] = []
    ready_regions: list[str] = []
    for mirror in mirrors:
        cmp_res = _compare_one_mirror(primary, mirror)
        lag = max(0, int(mirror.get("lag_seconds", 0)))
        blockers: list[str] = []
        if cmp_res["mismatched"]:
            blockers.append(f"digest_mismatch:{len(cmp_res['mismatched'])}")
        if cmp_res["missing"]:
            blockers.append(f"missing_artifacts:{len(cmp_res['missing'])}")
        if lag > max_lag:
            blockers.append(f"lag_exceeded:{lag}s>{max_lag}s")
        eligible = len(blockers) == 0
        if eligible:
            ready_regions.append(cmp_res["region"])
        evaluations.append(
            {
                "region": cmp_res["region"],
                "lag_seconds": lag,
                "eligible": eligible,
                "blockers": blockers,
            }
        )

    return {
        "ready_regions": sorted(ready_regions),
        "evaluations": evaluations,
        "quorum_met": len(ready_regions) >= min_ready,
        "summary": {
            "total_mirrors": len(evaluations),
            "ready_count": len(ready_regions),
            "min_ready_required": min_ready,
        },
    }


def _tool_plan_resync_batch(args: dict[str, Any]) -> dict[str, Any]:
    primary = _normalize_artifacts(args.get("primary"), "primary")
    mirrors = args.get("mirrors")
    if not isinstance(mirrors, list):
        raise ValueError("'mirrors' must be a list.")

    plans: list[dict[str, Any]] = []
    total_bytes = 0
    total_tasks = 0
    for mirror in mirrors:
        cmp_res = _compare_one_mirror(primary, mirror)
        tasks: list[dict[str, Any]] = []
        for item in cmp_res["mismatched"]:
            aid = item["artifact"]
            tasks.append({"artifact": aid, "action": "overwrite_corrupt", "priority": 1, "bytes": primary[aid]["bytes"]})
        for aid in cmp_res["missing"]:
            tasks.append({"artifact": aid, "action": "fetch_missing", "priority": 2, "bytes": primary[aid]["bytes"]})
        for aid in cmp_res["extra"]:
            tasks.append({"artifact": aid, "action": "prune_extra", "priority": 3, "bytes": 0})
        region_bytes = sum(t["bytes"] for t in tasks)
        total_bytes += region_bytes
        total_tasks += len(tasks)
        plans.append({"region": cmp_res["region"], "task_count": len(tasks), "transfer_bytes": region_bytes, "tasks": tasks})

    return {
        "plans": plans,
        "summary": {
            "mirror_count": len(plans),
            "total_tasks": total_tasks,
            "total_transfer_bytes": total_bytes,
        },
    }


def _tool_render_mirror_qa_report(args: dict[str, Any]) -> dict[str, Any]:
    failover = _tool_check_failover_readiness(args)
    resync = _tool_plan_resync_batch(args)
    title = str(args.get("title") or "Registry Mirror Consistency Report").strip()
    lines = [
        f"# {title}",
        "",
        f"- Failover Quorum: **{'MET' if failover['quorum_met'] else 'AT_RISK'}** "
        f"({failover['summary']['ready_count']}/{failover['summary']['total_mirrors']} ready)",
        f"- Resync Tasks: **{resync['summary']['total_tasks']}** (`{resync['summary']['total_transfer_bytes']}` bytes)",
        "",
        "## Mirror Evaluations",
        "",
    ]
    for ev in failover["evaluations"]:
        state = "READY" if ev["eligible"] else "BLOCKED"
        detail = f" ({', '.join(ev['blockers'])})" if ev["blockers"] else ""
        lines.append(f"- `{ev['region']}`: **{state}**, lag `{ev['lag_seconds']}s`{detail}")
    return {"markdown": "\n".join(lines) + "\n", "quorum_met": failover["quorum_met"]}


_DISPATCH = {
    "compare_mirror_digests": _tool_compare_mirror_digests,
    "audit_mirror_lag": _tool_audit_mirror_lag,
    "check_failover_readiness": _tool_check_failover_readiness,
    "plan_resync_batch": _tool_plan_resync_batch,
    "render_mirror_qa_report": _tool_render_mirror_qa_report,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="catalog-mirror-qa")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
