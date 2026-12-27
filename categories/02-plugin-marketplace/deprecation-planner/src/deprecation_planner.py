"""Pure-stdlib plugin tool/field deprecation lifecycle tracker and notice planner."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-deprecation-planner"

_SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?$")
_VALID_KINDS: frozenset[str] = frozenset({"tool", "field", "param", "endpoint", "plugin"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_deprecation_entries",
        "description": "Validate deprecation records, SemVer versions, ISO sunset dates, and replacement loops.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "evaluate_sunset_timeline",
        "description": "Classify deprecation entries against as_of_date with days remaining and urgency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string", "description": "ISO date YYYY-MM-DD."},
            },
            "required": ["entries", "as_of_date"],
        },
    },
    {
        "name": "compute_consumer_impact",
        "description": "Compute consumer blast-radius impact scores for deprecated items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "generate_notice_schedule",
        "description": "Generate T-90d, T-60d, T-30d, T-7d, and sunset milestone notification schedules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
            },
            "required": ["entries", "as_of_date"],
        },
    },
    {
        "name": "render_deprecation_bulletin",
        "description": "Render a bilingual EN/ZH Markdown deprecation and sunset notice bulletin.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["entries", "as_of_date"],
        },
    },
]


def _parse_iso_date(text: str) -> dt.date:
    if not isinstance(text, str) or not re.match(r"^\d{4}-\d{2}-\d{2}$", text.strip()):
        raise ValueError(f"Expected ISO date YYYY-MM-DD, got {text!r}")
    return dt.date.fromisoformat(text.strip())


def validate_deprecation_entries(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate deprecation entries and detect replacement cycles."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")
    errors: list[str] = []
    warnings: list[str] = []
    seen: set[str] = set()
    replacements: dict[str, str] = {}

    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"[{idx}]: entry must be an object")
            continue
        symbol = str(entry.get("symbol", "")).strip()
        if not symbol:
            errors.append(f"[{idx}]: missing required 'symbol'")
            continue
        if symbol in seen:
            errors.append(f"{symbol}: duplicate deprecation entry")
        seen.add(symbol)

        kind = str(entry.get("kind", "tool")).strip().lower()
        if kind not in _VALID_KINDS:
            warnings.append(f"{symbol}: unrecognized kind '{kind}'")

        dep_ver = str(entry.get("deprecated_in", "")).strip()
        if not dep_ver or not _SEMVER_RE.match(dep_ver):
            errors.append(f"{symbol}: invalid SemVer deprecated_in {dep_ver!r}")

        sunset = entry.get("sunset_date")
        if not sunset:
            errors.append(f"{symbol}: missing required 'sunset_date'")
        else:
            try:
                _parse_iso_date(str(sunset))
            except ValueError as exc:
                errors.append(f"{symbol}: {exc}")

        rep = str(entry.get("replacement", "")).strip()
        if rep:
            replacements[symbol] = rep
            if rep == symbol:
                errors.append(f"{symbol}: replacement cannot reference itself")
        else:
            warnings.append(f"{symbol}: no replacement specified")

    for sym in sorted(replacements):
        visited = {sym}
        cur = replacements[sym]
        while cur in replacements:
            if cur in visited:
                errors.append(f"{sym}: circular replacement chain detected involving '{cur}'")
                break
            visited.add(cur)
            cur = replacements[cur]

    return {
        "valid": len(errors) == 0,
        "entry_count": len(entries),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def evaluate_sunset_timeline(entries: list[dict[str, Any]], as_of_date: str) -> dict[str, Any]:
    """Evaluate days remaining and stage for each deprecation entry."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")
    today = _parse_iso_date(as_of_date)
    items: list[dict[str, Any]] = []
    counts = {"overdue": 0, "sunset_imminent": 0, "grace_period": 0, "upcoming": 0}

    for entry in entries:
        symbol = str(entry["symbol"]).strip()
        sunset = _parse_iso_date(str(entry["sunset_date"]))
        days_left = (sunset - today).days
        if days_left < 0:
            stage = "overdue"
        elif days_left <= 30:
            stage = "sunset_imminent"
        elif days_left <= 90:
            stage = "grace_period"
        else:
            stage = "upcoming"
        counts[stage] += 1
        items.append({
            "symbol": symbol,
            "kind": str(entry.get("kind", "tool")),
            "deprecated_in": str(entry.get("deprecated_in", "")),
            "sunset_date": sunset.isoformat(),
            "days_remaining": days_left,
            "stage": stage,
            "replacement": str(entry.get("replacement", "")).strip() or None,
        })

    items.sort(key=lambda i: (i["days_remaining"], i["symbol"]))
    return {
        "as_of_date": today.isoformat(),
        "total": len(items),
        "summary": counts,
        "entries": items,
    }


def compute_consumer_impact(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Score migration risk and consumer blast radius for deprecated items."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")
    scored: list[dict[str, Any]] = []
    for entry in entries:
        symbol = str(entry["symbol"]).strip()
        consumers = max(0, int(entry.get("consumers", 0)))
        critical = max(0, int(entry.get("critical_consumers", 0)))
        has_replacement = bool(str(entry.get("replacement", "")).strip())

        score = min(100, consumers * 2 + critical * 15 + (0 if has_replacement else 30))
        if score >= 70:
            tier = "critical"
        elif score >= 40:
            tier = "high"
        elif score >= 15:
            tier = "medium"
        else:
            tier = "low"
        scored.append({
            "symbol": symbol,
            "consumers": consumers,
            "critical_consumers": critical,
            "has_replacement": has_replacement,
            "impact_score": score,
            "impact_tier": tier,
        })

    scored.sort(key=lambda s: (-s["impact_score"], s["symbol"]))
    return {"total": len(scored), "entries": scored}


def generate_notice_schedule(entries: list[dict[str, Any]], as_of_date: str) -> dict[str, Any]:
    """Generate staged notification milestones relative to each sunset date."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")
    today = _parse_iso_date(as_of_date)
    milestones_def = (("T-90d", 90), ("T-60d", 60), ("T-30d", 30), ("T-7d", 7), ("sunset", 0))
    events: list[dict[str, Any]] = []

    for entry in entries:
        symbol = str(entry["symbol"]).strip()
        sunset = _parse_iso_date(str(entry["sunset_date"]))
        for label, offset_days in milestones_def:
            send_on = sunset - dt.timedelta(days=offset_days)
            status = "due_now" if send_on == today else ("missed" if send_on < today else "scheduled")
            events.append({
                "symbol": symbol,
                "milestone": label,
                "date": send_on.isoformat(),
                "status": status,
            })

    events.sort(key=lambda e: (e["date"], e["symbol"], e["milestone"]))
    return {
        "as_of_date": today.isoformat(),
        "event_count": len(events),
        "pending_count": sum(1 for e in events if e["status"] in ("due_now", "scheduled")),
        "schedule": events,
    }


def render_deprecation_bulletin(
    entries: list[dict[str, Any]],
    as_of_date: str,
    title: str = "Deprecation & Sunset Bulletin",
) -> dict[str, Any]:
    """Render a bilingual EN/ZH Markdown deprecation notice bulletin."""
    timeline = evaluate_sunset_timeline(entries, as_of_date=as_of_date)
    impact = {e["symbol"]: e for e in compute_consumer_impact(entries)["entries"]}
    lines = [
        f"# {title}",
        "",
        f"- As of / 统计日期: `{timeline['as_of_date']}` | Total / 总数: {timeline['total']}",
        f"- Overdue / 已逾期: {timeline['summary']['overdue']} | Imminent (<=30d) / 即将日落: {timeline['summary']['sunset_imminent']}",
        "",
        "| Symbol / 符号 | Stage / 阶段 | Sunset / 日落日期 | Days / 剩余天数 | Replacement / 替代方案 | Impact / 影响 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in timeline["entries"]:
        rep = f"`{item['replacement']}`" if item["replacement"] else "_none / 无_"
        tier = impact[item["symbol"]]["impact_tier"]
        lines.append(
            f"| `{item['symbol']}` | `{item['stage']}` | {item['sunset_date']} | {item['days_remaining']} | {rep} | `{tier}` |"
        )

    return {
        "title": title,
        "as_of_date": timeline["as_of_date"],
        "entry_count": timeline["total"],
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_deprecation_entries":
            res = validate_deprecation_entries(args["entries"])
        elif tool_name == "evaluate_sunset_timeline":
            res = evaluate_sunset_timeline(args["entries"], str(args["as_of_date"]))
        elif tool_name == "compute_consumer_impact":
            res = compute_consumer_impact(args["entries"])
        elif tool_name == "generate_notice_schedule":
            res = generate_notice_schedule(args["entries"], str(args["as_of_date"]))
        elif tool_name == "render_deprecation_bulletin":
            res = render_deprecation_bulletin(
                args["entries"],
                str(args["as_of_date"]),
                title=str(args.get("title", "Deprecation & Sunset Bulletin")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Plugin deprecation lifecycle planner")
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
