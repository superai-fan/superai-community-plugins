"""Pure-stdlib offline registry artifact garbage-collection and retention planner."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-registry-gc-plan"

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_artifact_gc",
        "description": "Apply keep-last-N, min-age, and protected-channel retention rules to release artifacts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "artifacts": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
                "keep_last_n": {"type": "integer"},
                "min_age_days": {"type": "integer"},
                "protected_channels": {"type": "array", "items": {"type": "string"}},
                "pinned_keys": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["artifacts", "as_of_date"],
        },
    },
    {
        "name": "detect_orphan_blobs",
        "description": "Identify stored blobs unreferenced by any active manifest digest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stored_blobs": {"type": "array", "items": {"type": "object"}},
                "referenced_digests": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["stored_blobs", "referenced_digests"],
        },
    },
    {
        "name": "estimate_reclaimed_bytes",
        "description": "Estimate total retained vs reclaimable bytes and per-plugin savings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "keep": {"type": "array", "items": {"type": "object"}},
                "delete_candidates": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["keep", "delete_candidates"],
        },
    },
    {
        "name": "verify_gc_safety_guards",
        "description": "Check a proposed deletion plan against hard safety invariants.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "artifacts": {"type": "array", "items": {"type": "object"}},
                "delete_ids": {"type": "array", "items": {"type": "string"}},
                "protected_channels": {"type": "array", "items": {"type": "string"}},
                "pinned_keys": {"type": "array", "items": {"type": "string"}},
                "max_delete_ratio": {"type": "number"},
            },
            "required": ["artifacts", "delete_ids"],
        },
    },
    {
        "name": "render_gc_plan_report",
        "description": "Render a dry-run Markdown garbage-collection plan and safety sign-off summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "artifacts": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
                "keep_last_n": {"type": "integer"},
                "min_age_days": {"type": "integer"},
                "protected_channels": {"type": "array", "items": {"type": "string"}},
                "title": {"type": "string"},
            },
            "required": ["artifacts", "as_of_date"],
        },
    },
]


def _parse_date(val: Any) -> dt.date:
    txt = str(val or "").strip()
    if not _DATE_RE.match(txt):
        raise ValueError(f"Expected ISO date YYYY-MM-DD, got {val!r}")
    return dt.date.fromisoformat(txt)


def _artifact_key(item: dict[str, Any]) -> str:
    return str(item.get("id") or f"{item.get('plugin', 'unknown')}@{item.get('version', '0.0.0')}")


def plan_artifact_gc(
    artifacts: list[dict[str, Any]],
    as_of_date: str,
    keep_last_n: int = 3,
    min_age_days: int = 30,
    protected_channels: list[str] | None = None,
    pinned_keys: list[str] | None = None,
) -> dict[str, Any]:
    """Classify plugin release artifacts into keep vs delete_candidates."""
    if not isinstance(artifacts, list):
        raise ValueError("artifacts must be a list of objects")
    today = _parse_date(as_of_date)
    keep_n = max(1, int(keep_last_n))
    age_floor = max(0, int(min_age_days))
    prot_ch = {str(c).strip().lower() for c in (protected_channels or ["stable", "lts"])}
    pinned = {str(p).strip() for p in (pinned_keys or [])}

    by_plugin: dict[str, list[dict[str, Any]]] = {}
    for art in artifacts:
        if not isinstance(art, dict):
            raise ValueError("Each artifact must be an object")
        plugin = str(art.get("plugin", "unknown"))
        by_plugin.setdefault(plugin, []).append(art)

    keep: list[dict[str, Any]] = []
    delete_candidates: list[dict[str, Any]] = []
    for plugin, group in sorted(by_plugin.items()):
        ordered = sorted(
            group,
            key=lambda a: (str(a.get("published_at", "")), str(a.get("version", ""))),
            reverse=True,
        )
        for rank, art in enumerate(ordered):
            key = _artifact_key(art)
            channel = str(art.get("channel", "")).strip().lower()
            pub = _parse_date(art["published_at"])
            age_days = (today - pub).days
            size_bytes = max(0, int(art.get("size_bytes", 0)))

            reason = None
            if rank < keep_n:
                reason = f"keep_last_{keep_n}"
            elif channel in prot_ch:
                reason = f"protected_channel:{channel}"
            elif key in pinned:
                reason = "pinned_consumer"
            elif age_days < age_floor:
                reason = f"younger_than_{age_floor}d"

            record = {
                "id": key,
                "plugin": plugin,
                "version": str(art.get("version", "")),
                "channel": channel,
                "age_days": age_days,
                "size_bytes": size_bytes,
                "reason": reason or "expired_retention",
            }
            if reason:
                keep.append(record)
            else:
                delete_candidates.append(record)

    return {
        "as_of_date": today.isoformat(),
        "keep_count": len(keep),
        "delete_count": len(delete_candidates),
        "keep": keep,
        "delete_candidates": delete_candidates,
    }


def detect_orphan_blobs(
    stored_blobs: list[dict[str, Any]],
    referenced_digests: list[str],
) -> dict[str, Any]:
    """Identify content-addressed blobs not referenced by any active manifest."""
    if not isinstance(stored_blobs, list) or not isinstance(referenced_digests, list):
        raise ValueError("stored_blobs and referenced_digests must be lists")
    refs = {str(d).strip().lower() for d in referenced_digests if str(d).strip()}
    orphans: list[dict[str, Any]] = []
    orphan_bytes = 0
    total_bytes = 0

    for blob in stored_blobs:
        if not isinstance(blob, dict) or not blob.get("digest"):
            raise ValueError("Each blob must be an object with 'digest'")
        digest = str(blob["digest"]).strip().lower()
        sz = max(0, int(blob.get("size_bytes", 0)))
        total_bytes += sz
        if digest not in refs:
            orphan_bytes += sz
            orphans.append({"digest": digest, "size_bytes": sz})

    orphans.sort(key=lambda b: (-b["size_bytes"], b["digest"]))
    return {
        "total_blobs": len(stored_blobs),
        "orphan_count": len(orphans),
        "total_bytes": total_bytes,
        "orphan_bytes": orphan_bytes,
        "orphans": orphans,
    }


def estimate_reclaimed_bytes(
    keep: list[dict[str, Any]],
    delete_candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute retained vs reclaimable byte totals and per-plugin savings."""
    if not isinstance(keep, list) or not isinstance(delete_candidates, list):
        raise ValueError("keep and delete_candidates must be lists")
    kept_bytes = sum(max(0, int(x.get("size_bytes", 0))) for x in keep)
    reclaim_bytes = sum(max(0, int(x.get("size_bytes", 0))) for x in delete_candidates)
    total = kept_bytes + reclaim_bytes
    per_plugin: dict[str, int] = {}
    for item in delete_candidates:
        plugin = str(item.get("plugin", "unknown"))
        per_plugin[plugin] = per_plugin.get(plugin, 0) + max(0, int(item.get("size_bytes", 0)))

    top_savings = [
        {"plugin": p, "reclaimed_bytes": b}
        for p, b in sorted(per_plugin.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    return {
        "total_bytes": total,
        "retained_bytes": kept_bytes,
        "reclaimed_bytes": reclaim_bytes,
        "freed_pct": round((reclaim_bytes / total) * 100.0, 2) if total > 0 else 0.0,
        "per_plugin_savings": top_savings,
    }


def verify_gc_safety_guards(
    artifacts: list[dict[str, Any]],
    delete_ids: list[str],
    protected_channels: list[str] | None = None,
    pinned_keys: list[str] | None = None,
    max_delete_ratio: float = 0.8,
) -> dict[str, Any]:
    """Verify hard safety guards over a proposed deletion list."""
    if not isinstance(artifacts, list) or not isinstance(delete_ids, list):
        raise ValueError("artifacts and delete_ids must be lists")
    prot_ch = {str(c).strip().lower() for c in (protected_channels or ["stable", "lts"])}
    pinned = {str(p).strip() for p in (pinned_keys or [])}
    del_set = {str(d).strip() for d in delete_ids}
    violations: list[dict[str, str]] = []

    by_plugin: dict[str, list[dict[str, Any]]] = {}
    for art in artifacts:
        by_plugin.setdefault(str(art.get("plugin", "unknown")), []).append(art)

    latest_ids: set[str] = set()
    for group in by_plugin.values():
        newest = max(group, key=lambda a: (str(a.get("published_at", "")), str(a.get("version", ""))))
        latest_ids.add(_artifact_key(newest))

    for art in artifacts:
        key = _artifact_key(art)
        if key not in del_set:
            continue
        if key in latest_ids:
            violations.append({"id": key, "reason": "cannot_delete_latest_release"})
        if key in pinned:
            violations.append({"id": key, "reason": "cannot_delete_pinned_consumer"})
        ch = str(art.get("channel", "")).strip().lower()
        if ch in prot_ch:
            violations.append({"id": key, "reason": f"cannot_delete_protected_channel:{ch}"})

    ratio = (len(del_set) / len(artifacts)) if artifacts else 0.0
    if ratio > float(max_delete_ratio):
        violations.append({"id": "*", "reason": f"delete_ratio_{ratio:.2f}_exceeds_{max_delete_ratio:.2f}"})

    return {
        "safe": len(violations) == 0,
        "delete_ratio": round(ratio, 4),
        "violation_count": len(violations),
        "violations": violations,
    }


def render_gc_plan_report(
    artifacts: list[dict[str, Any]],
    as_of_date: str,
    keep_last_n: int = 3,
    min_age_days: int = 30,
    protected_channels: list[str] | None = None,
    title: str = "Registry GC Dry-Run Plan",
) -> dict[str, Any]:
    """Render dry-run Markdown GC plan and safety verification."""
    plan = plan_artifact_gc(
        artifacts,
        as_of_date=as_of_date,
        keep_last_n=keep_last_n,
        min_age_days=min_age_days,
        protected_channels=protected_channels,
    )
    est = estimate_reclaimed_bytes(plan["keep"], plan["delete_candidates"])
    guards = verify_gc_safety_guards(
        artifacts,
        [d["id"] for d in plan["delete_candidates"]],
        protected_channels=protected_channels,
    )
    lines = [
        f"# {title}",
        "",
        f"- As of: `{plan['as_of_date']}` | Keep: {plan['keep_count']} | Delete Candidates: {plan['delete_count']}",
        f"- Reclaimable: **{est['reclaimed_bytes']}** bytes ({est['freed_pct']}%) | Safety Guards: `{'PASS' if guards['safe'] else 'BLOCK'}`",
    ]
    if plan["delete_candidates"]:
        lines.append("")
        lines.append("## Delete Candidates")
        for item in plan["delete_candidates"]:
            lines.append(f"- `{item['id']}` ({item['size_bytes']} bytes, age={item['age_days']}d)")

    return {
        "title": title,
        "safe": guards["safe"],
        "reclaimed_bytes": est["reclaimed_bytes"],
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "plan_artifact_gc":
            res = plan_artifact_gc(
                args["artifacts"],
                str(args["as_of_date"]),
                keep_last_n=int(args.get("keep_last_n", 3)),
                min_age_days=int(args.get("min_age_days", 30)),
                protected_channels=args.get("protected_channels"),
                pinned_keys=args.get("pinned_keys"),
            )
        elif tool_name == "detect_orphan_blobs":
            res = detect_orphan_blobs(args["stored_blobs"], args["referenced_digests"])
        elif tool_name == "estimate_reclaimed_bytes":
            res = estimate_reclaimed_bytes(args["keep"], args["delete_candidates"])
        elif tool_name == "verify_gc_safety_guards":
            res = verify_gc_safety_guards(
                args["artifacts"],
                args["delete_ids"],
                protected_channels=args.get("protected_channels"),
                pinned_keys=args.get("pinned_keys"),
                max_delete_ratio=float(args.get("max_delete_ratio", 0.8)),
            )
        elif tool_name == "render_gc_plan_report":
            res = render_gc_plan_report(
                args["artifacts"],
                str(args["as_of_date"]),
                keep_last_n=int(args.get("keep_last_n", 3)),
                min_age_days=int(args.get("min_age_days", 30)),
                protected_channels=args.get("protected_channels"),
                title=str(args.get("title", "Registry GC Dry-Run Plan")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Registry artifact garbage-collection planner")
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
