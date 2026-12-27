"""Pure-stdlib notification deduplicator, quiet-hours router, and digest batch renderer."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-digest-batch-pack"

SEVERITY_RANK = {
    "critical": 4,
    "p0": 4,
    "urgent": 4,
    "high": 3,
    "p1": 3,
    "error": 3,
    "warning": 2,
    "warn": 2,
    "medium": 2,
    "p2": 2,
    "info": 1,
    "low": 1,
    "p3": 1,
}
DEFAULT_BYPASS = ("critical", "p0", "urgent")
DEFAULT_KEY_FIELDS = ("project", "category", "severity", "title")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "deduplicate_alerts",
        "description": "Collapse duplicate notification bursts within a time window into counted items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notifications": {"type": "array", "items": {"type": "object"}},
                "key_fields": {"type": "array", "items": {"type": "string"}},
                "window_seconds": {"type": "integer"},
            },
            "required": ["notifications"],
        },
    },
    {
        "name": "apply_quiet_hours",
        "description": "Split notifications into immediate priority-bypass vs deferred digest queues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notifications": {"type": "array", "items": {"type": "object"}},
                "quiet_start": {"type": "string"},
                "quiet_end": {"type": "string"},
                "bypass_severities": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["notifications"],
        },
    },
    {
        "name": "batch_into_digests",
        "description": "Deduplicate, group by project/category/severity, sort, and split into bounded batches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notifications": {"type": "array", "items": {"type": "object"}},
                "group_by": {"type": "string", "enum": ["project", "category", "severity"]},
                "max_per_batch": {"type": "integer"},
                "window_seconds": {"type": "integer"},
            },
            "required": ["notifications"],
        },
    },
    {
        "name": "render_digest_markdown",
        "description": "Render a crisp bilingual, EN, or ZH Markdown notification digest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notifications": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "locale": {"type": "string", "enum": ["bilingual", "en", "zh"]},
                "group_by": {"type": "string", "enum": ["project", "category", "severity"]},
                "max_items_per_group": {"type": "integer"},
            },
            "required": ["notifications"],
        },
    },
    {
        "name": "render_digest_text",
        "description": "Render a compact plain-text notification digest suitable for email or CLI.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notifications": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "group_by": {"type": "string", "enum": ["project", "category", "severity"]},
                "max_items_per_group": {"type": "integer"},
            },
            "required": ["notifications"],
        },
    },
]


def _parse_ts(val: Any) -> datetime | None:
    if val is None or str(val).strip() == "":
        return None
    raw = str(val).strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(raw)
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _parse_hhmm(val: str) -> int:
    parts = val.strip().split(":")
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        raise ValueError(f"Invalid HH:MM time string: {val!r}")
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"Time out of range: {val!r}")
    return hour * 60 + minute


def _in_quiet_window(minute_of_day: int, q_start: int, q_end: int) -> bool:
    if q_start == q_end:
        return False
    if q_start < q_end:
        return q_start <= minute_of_day < q_end
    return minute_of_day >= q_start or minute_of_day < q_end


def _norm_notification(raw: dict[str, Any]) -> dict[str, Any]:
    sev = str(raw.get("severity", "info")).strip().lower()
    return {
        "project": str(raw.get("project", "general")).strip() or "general",
        "category": str(raw.get("category", "system")).strip() or "system",
        "severity": sev,
        "severity_rank": SEVERITY_RANK.get(sev, 1),
        "title": str(raw.get("title", "Untitled alert")).strip() or "Untitled alert",
        "message": str(raw.get("message", "")).strip(),
        "fingerprint": str(raw.get("fingerprint", "")).strip() or None,
        "timestamp": raw.get("timestamp"),
        "_dt": _parse_ts(raw.get("timestamp")),
    }


def _compute_fingerprint(item: dict[str, Any], key_fields: tuple[str, ...]) -> str:
    if item["fingerprint"]:
        seed = item["fingerprint"]
    else:
        seed = "|".join(str(item.get(k, "")).strip().lower() for k in key_fields)
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]


def deduplicate_alerts(
    notifications: list[dict[str, Any]],
    key_fields: list[str] | None = None,
    window_seconds: int = 3600,
) -> dict[str, Any]:
    """Collapse duplicate notification bursts within a time window."""
    if not isinstance(notifications, list):
        raise ValueError("notifications must be a list of objects")
    if window_seconds < 0:
        raise ValueError("window_seconds cannot be negative")

    fields = tuple(str(f).strip() for f in (key_fields or DEFAULT_KEY_FIELDS) if str(f).strip())
    buckets: dict[str, list[dict[str, Any]]] = {}

    for raw in notifications:
        if not isinstance(raw, dict):
            raise ValueError("Each notification must be an object")
        norm = _norm_notification(raw)
        fp = _compute_fingerprint(norm, fields)
        existing_list = buckets.setdefault(fp, [])

        merged = False
        for group in existing_list:
            last_dt = group["_last_dt"]
            cur_dt = norm["_dt"]
            if last_dt is None or cur_dt is None or window_seconds == 0 or abs((cur_dt - last_dt).total_seconds()) <= window_seconds:
                group["count"] += 1
                if cur_dt is not None:
                    if group["_first_dt"] is None or cur_dt < group["_first_dt"]:
                        group["_first_dt"] = cur_dt
                    if group["_last_dt"] is None or cur_dt > group["_last_dt"]:
                        group["_last_dt"] = cur_dt
                if norm["severity_rank"] > group["severity_rank"]:
                    group["severity"] = norm["severity"]
                    group["severity_rank"] = norm["severity_rank"]
                if norm["message"] and norm["message"] not in group["sample_messages"] and len(group["sample_messages"]) < 3:
                    group["sample_messages"].append(norm["message"])
                merged = True
                break
        if not merged:
            existing_list.append({
                "fingerprint": fp,
                "project": norm["project"],
                "category": norm["category"],
                "severity": norm["severity"],
                "severity_rank": norm["severity_rank"],
                "title": norm["title"],
                "count": 1,
                "sample_messages": [norm["message"]] if norm["message"] else [],
                "_first_dt": norm["_dt"],
                "_last_dt": norm["_dt"],
            })

    collapsed: list[dict[str, Any]] = []
    for groups in buckets.values():
        for g in groups:
            collapsed.append({
                "fingerprint": g["fingerprint"],
                "project": g["project"],
                "category": g["category"],
                "severity": g["severity"],
                "severity_rank": g["severity_rank"],
                "title": g["title"],
                "count": g["count"],
                "first_seen": g["_first_dt"].strftime("%Y-%m-%dT%H:%M:%SZ") if g["_first_dt"] else None,
                "last_seen": g["_last_dt"].strftime("%Y-%m-%dT%H:%M:%SZ") if g["_last_dt"] else None,
                "sample_messages": g["sample_messages"],
            })

    collapsed.sort(key=lambda x: (-x["severity_rank"], -x["count"], x["project"], x["title"]))
    orig_count = len(notifications)
    out_count = len(collapsed)
    reduction = round(((orig_count - out_count) / orig_count) * 100.0, 1) if orig_count > 0 else 0.0

    return {
        "input_count": orig_count,
        "collapsed_count": out_count,
        "duplicates_removed": orig_count - out_count,
        "reduction_pct": reduction,
        "items": collapsed,
    }


def apply_quiet_hours(
    notifications: list[dict[str, Any]],
    quiet_start: str = "22:00",
    quiet_end: str = "08:00",
    bypass_severities: list[str] | None = None,
) -> dict[str, Any]:
    """Route notifications into immediate bypass vs deferred digest queues."""
    if not isinstance(notifications, list):
        raise ValueError("notifications must be a list of objects")
    q_start = _parse_hhmm(quiet_start)
    q_end = _parse_hhmm(quiet_end)
    bypass = {str(s).strip().lower() for s in (bypass_severities or DEFAULT_BYPASS)}

    send_now: list[dict[str, Any]] = []
    deferred: list[dict[str, Any]] = []
    bypassed_count = 0

    for raw in notifications:
        if not isinstance(raw, dict):
            raise ValueError("Each notification must be an object")
        norm = _norm_notification(raw)
        dt = norm["_dt"]
        in_quiet = _in_quiet_window(dt.hour * 60 + dt.minute, q_start, q_end) if dt is not None else False
        clean_item = {k: v for k, v in norm.items() if k != "_dt"}
        if not in_quiet:
            clean_item["route_reason"] = "outside_quiet_hours"
            send_now.append(clean_item)
        elif norm["severity"] in bypass:
            clean_item["route_reason"] = "priority_bypass"
            send_now.append(clean_item)
            bypassed_count += 1
        else:
            clean_item["route_reason"] = "deferred_quiet_hours"
            deferred.append(clean_item)

    return {
        "quiet_window": {"start": quiet_start, "end": quiet_end},
        "bypass_severities": sorted(bypass),
        "immediate_count": len(send_now),
        "deferred_count": len(deferred),
        "priority_bypass_count": bypassed_count,
        "immediate": send_now,
        "deferred": deferred,
    }


def batch_into_digests(
    notifications: list[dict[str, Any]],
    group_by: str = "project",
    max_per_batch: int = 10,
    window_seconds: int = 3600,
) -> dict[str, Any]:
    """Deduplicate, group, prioritize, and split alerts into bounded digest batches."""
    g_key = (group_by or "project").strip().lower()
    if g_key not in ("project", "category", "severity"):
        raise ValueError("group_by must be 'project', 'category', or 'severity'")
    if max_per_batch < 1:
        raise ValueError("max_per_batch must be >= 1")

    dedup = deduplicate_alerts(notifications, window_seconds=window_seconds)
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in dedup["items"]:
        grouped.setdefault(item[g_key], []).append(item)

    batches: list[dict[str, Any]] = []
    batch_idx = 1
    for group_name in sorted(grouped.keys()):
        items = grouped[group_name]
        for start in range(0, len(items), max_per_batch):
            chunk = items[start:start + max_per_batch]
            batches.append({
                "batch_id": f"batch-{batch_idx}",
                "group_by": g_key,
                "group": group_name,
                "item_count": len(chunk),
                "total_occurrences": sum(i["count"] for i in chunk),
                "max_severity": chunk[0]["severity"],
                "items": chunk,
            })
            batch_idx += 1

    return {
        "input_count": dedup["input_count"],
        "collapsed_count": dedup["collapsed_count"],
        "reduction_pct": dedup["reduction_pct"],
        "batch_count": len(batches),
        "batches": batches,
    }


def render_digest_markdown(
    notifications: list[dict[str, Any]],
    title: str = "Notification Digest",
    locale: str = "bilingual",
    group_by: str = "severity",
    max_items_per_group: int = 10,
) -> dict[str, Any]:
    """Render a crisp bilingual, EN, or ZH Markdown digest summary."""
    loc = (locale or "bilingual").strip().lower()
    if loc not in ("bilingual", "en", "zh"):
        raise ValueError("locale must be 'bilingual', 'en', or 'zh'")
    g_key = (group_by or "severity").strip().lower()
    if g_key not in ("project", "category", "severity"):
        raise ValueError("group_by must be 'project', 'category', or 'severity'")

    dedup = deduplicate_alerts(notifications)
    sev_counts: dict[str, int] = {}
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in dedup["items"]:
        sev_counts[item["severity"]] = sev_counts.get(item["severity"], 0) + item["count"]
        grouped.setdefault(item[g_key], []).append(item)

    if loc == "zh":
        meta_line = f"- 原始通知：{dedup['input_count']} | 去重后：{dedup['collapsed_count']} | 降噪率：{dedup['reduction_pct']}%"
        empty_msg = "当前周期无待处理通知。"
    elif loc == "en":
        meta_line = f"- Raw events: {dedup['input_count']} | Collapsed: {dedup['collapsed_count']} | Noise reduced: {dedup['reduction_pct']}%"
        empty_msg = "No notifications in this digest window."
    else:
        meta_line = (
            f"- Raw / 原始: {dedup['input_count']} | Collapsed / 去重后: {dedup['collapsed_count']} | "
            f"Reduced / 降噪: {dedup['reduction_pct']}%"
        )
        empty_msg = "No notifications in this window. / 当前周期无待处理通知。"

    lines = [f"# {title}", "", meta_line]
    if sev_counts:
        sev_summary = ", ".join(f"`{k}`: {v}" for k, v in sorted(sev_counts.items(), key=lambda kv: (-SEVERITY_RANK.get(kv[0], 1), kv[0])))
        lines.append(f"- Breakdown: {sev_summary}")
    lines.append("")

    if not dedup["items"]:
        lines.append(empty_msg)
    else:
        for group_name in sorted(grouped.keys(), key=lambda k: (-SEVERITY_RANK.get(k, 0), k) if g_key == "severity" else k):
            items = grouped[group_name]
            lines.append(f"## {group_name} ({len(items)})")
            for it in items[:max_items_per_group]:
                badge = f" ×{it['count']}" if it["count"] > 1 else ""
                lines.append(f"- **[{it['severity'].upper()}]** `{it['project']}` — {it['title']}{badge}")
            if len(items) > max_items_per_group:
                lines.append(f"- _...and {len(items) - max_items_per_group} more collapsed items_")
            lines.append("")

    return {"format": "markdown", "locale": loc, "collapsed_count": dedup["collapsed_count"], "content": "\n".join(lines).strip() + "\n"}


def render_digest_text(
    notifications: list[dict[str, Any]],
    title: str = "Notification Digest",
    group_by: str = "project",
    max_items_per_group: int = 10,
) -> dict[str, Any]:
    """Render a compact plain-text digest summary."""
    g_key = (group_by or "project").strip().lower()
    if g_key not in ("project", "category", "severity"):
        raise ValueError("group_by must be 'project', 'category', or 'severity'")
    dedup = deduplicate_alerts(notifications)
    lines = [f"{title} ({dedup['input_count']} -> {dedup['collapsed_count']} items, -{dedup['reduction_pct']}%)"]
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in dedup["items"]:
        grouped.setdefault(item[g_key], []).append(item)
    if not grouped:
        lines.append("(no notifications)")
    for gname in sorted(grouped):
        lines.append(f"[{gname}]")
        for it in grouped[gname][:max_items_per_group]:
            suffix = f" (x{it['count']})" if it["count"] > 1 else ""
            lines.append(f"  - [{it['severity'].upper()}] {it['title']}{suffix}")
    return {"format": "text", "collapsed_count": dedup["collapsed_count"], "content": "\n".join(lines) + "\n"}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "deduplicate_alerts":
            res = deduplicate_alerts(
                args["notifications"],
                args.get("key_fields"),
                int(args.get("window_seconds", 3600)),
            )
        elif tool_name == "apply_quiet_hours":
            res = apply_quiet_hours(
                args["notifications"],
                str(args.get("quiet_start", "22:00")),
                str(args.get("quiet_end", "08:00")),
                args.get("bypass_severities"),
            )
        elif tool_name == "batch_into_digests":
            res = batch_into_digests(
                args["notifications"],
                str(args.get("group_by", "project")),
                int(args.get("max_per_batch", 10)),
                int(args.get("window_seconds", 3600)),
            )
        elif tool_name == "render_digest_markdown":
            res = render_digest_markdown(
                args["notifications"],
                str(args.get("title", "Notification Digest")),
                str(args.get("locale", "bilingual")),
                str(args.get("group_by", "severity")),
                int(args.get("max_items_per_group", 10)),
            )
        elif tool_name == "render_digest_text":
            res = render_digest_text(
                args["notifications"],
                str(args.get("title", "Notification Digest")),
                str(args.get("group_by", "project")),
                int(args.get("max_items_per_group", 10)),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Notification digest batcher and deduplicator")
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
