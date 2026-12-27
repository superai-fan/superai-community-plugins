"""Pure-stdlib API deprecation and sunsetting lifecycle toolkit (RFC 8594)."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-api-version-skill"

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MIN_NOTICE_DAYS = {"public": 180, "partner": 90, "internal": 30}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_deprecation_headers",
        "description": "Generate RFC 8594 Deprecation, Sunset, and Link HTTP headers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "deprecation_date": {"type": "string"},
                "sunset_date": {"type": "string"},
                "successor_url": {"type": "string"},
                "docs_url": {"type": "string"},
            },
            "required": ["deprecation_date", "sunset_date"],
        },
    },
    {
        "name": "plan_sunset_timeline",
        "description": "Compute deprecation milestones and validate minimum compatibility window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "announce_date": {"type": "string"},
                "sunset_date": {"type": "string"},
                "tier": {"type": "string", "enum": ["public", "partner", "internal"]},
            },
            "required": ["announce_date", "sunset_date"],
        },
    },
    {
        "name": "audit_consumer_impact",
        "description": "Summarize migrated vs unmigrated API consumers and residual traffic risk.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "consumers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["consumers"],
        },
    },
    {
        "name": "build_migration_checklist",
        "description": "Generate a structured API deprecation and sunset checklist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_version": {"type": "string"},
                "new_version": {"type": "string"},
                "tier": {"type": "string", "enum": ["public", "partner", "internal"]},
            },
            "required": ["old_version", "new_version"],
        },
    },
    {
        "name": "render_deprecation_notice",
        "description": "Render a bilingual EN/ZH Markdown deprecation and sunset announcement.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "api_name": {"type": "string"},
                "old_version": {"type": "string"},
                "new_version": {"type": "string"},
                "announce_date": {"type": "string"},
                "sunset_date": {"type": "string"},
                "tier": {"type": "string", "enum": ["public", "partner", "internal"]},
                "successor_url": {"type": "string"},
                "docs_url": {"type": "string"},
                "consumers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["api_name", "old_version", "new_version", "announce_date", "sunset_date"],
        },
    },
]


def _parse_iso_date(raw: str, label: str) -> date:
    if not _ISO_DATE_RE.match(str(raw).strip()):
        raise ValueError(f"{label} must be YYYY-MM-DD")
    return date.fromisoformat(str(raw).strip())


def build_deprecation_headers(
    deprecation_date: str,
    sunset_date: str,
    successor_url: str = "",
    docs_url: str = "",
) -> dict[str, Any]:
    """Generate RFC 8594 Sunset, Deprecation, and Link HTTP response headers."""
    dep_dt = _parse_iso_date(deprecation_date, "deprecation_date")
    sun_dt = _parse_iso_date(sunset_date, "sunset_date")
    if sun_dt <= dep_dt:
        raise ValueError("sunset_date must be after deprecation_date")

    dep_ts = int(datetime(dep_dt.year, dep_dt.month, dep_dt.day, tzinfo=timezone.utc).timestamp())
    sun_http = format_datetime(datetime(sun_dt.year, sun_dt.month, sun_dt.day, 23, 59, 59, tzinfo=timezone.utc), usegmt=True)
    headers: dict[str, str] = {
        "Deprecation": f"@{dep_ts}",
        "Sunset": sun_http,
    }
    links: list[str] = []
    if successor_url.strip():
        links.append(f'<{successor_url.strip()}>; rel="successor-version"')
    if docs_url.strip():
        links.append(f'<{docs_url.strip()}>; rel="deprecation"; type="text/html"')
    if links:
        headers["Link"] = ", ".join(links)

    return {
        "deprecation_date": dep_dt.isoformat(),
        "sunset_date": sun_dt.isoformat(),
        "window_days": (sun_dt - dep_dt).days,
        "headers": headers,
    }


def plan_sunset_timeline(
    announce_date: str,
    sunset_date: str,
    tier: str = "public",
) -> dict[str, Any]:
    """Compute lifecycle milestones and validate minimum notice window."""
    t = tier.strip().lower()
    if t not in _MIN_NOTICE_DAYS:
        raise ValueError("tier must be public, partner, or internal")
    ann_dt = _parse_iso_date(announce_date, "announce_date")
    sun_dt = _parse_iso_date(sunset_date, "sunset_date")
    total_days = (sun_dt - ann_dt).days
    if total_days <= 0:
        raise ValueError("sunset_date must be after announce_date")

    min_days = _MIN_NOTICE_DAYS[t]
    compliant = total_days >= min_days
    header_dt = ann_dt + timedelta(days=min(7, max(1, total_days // 10)))
    brownout_1 = sun_dt - timedelta(days=min(30, max(3, total_days // 3)))
    brownout_2 = sun_dt - timedelta(days=min(7, max(1, total_days // 10)))

    milestones = [
        {"stage": "announcement", "date": ann_dt.isoformat(), "action": "Publish bilingual deprecation notice and migration guide."},
        {"stage": "headers_live", "date": header_dt.isoformat(), "action": "Enable RFC 8594 Deprecation, Sunset, and Link headers."},
        {"stage": "brownout_1", "date": brownout_1.isoformat(), "action": "Run announced 1-hour brownout to surface stale integrations."},
        {"stage": "brownout_2", "date": brownout_2.isoformat(), "action": "Run final 4-hour brownout and confirm residual traffic drop."},
        {"stage": "sunset", "date": sun_dt.isoformat(), "action": "Return 410 Gone and retire legacy routing."},
    ]
    return {
        "tier": t,
        "total_days": total_days,
        "min_required_days": min_days,
        "window_compliant": compliant,
        "earliest_compliant_sunset": (ann_dt + timedelta(days=min_days)).isoformat(),
        "milestones": milestones,
    }


def audit_consumer_impact(consumers: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize consumer migration progress and high-touch outreach list."""
    if not isinstance(consumers, list):
        raise ValueError("consumers must be a list")
    total_calls = 0
    unmigrated_calls = 0
    migrated = 0
    outreach: list[dict[str, Any]] = []

    for entry in consumers:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name", "consumer")).strip()
        calls = max(0, int(entry.get("calls_per_day", 0)))
        done = bool(entry.get("migrated", False))
        total_calls += calls
        if done:
            migrated += 1
        else:
            unmigrated_calls += calls
            outreach.append({
                "name": name,
                "calls_per_day": calls,
                "contact": str(entry.get("contact", "unassigned")),
                "priority": "high" if calls >= 10000 else ("medium" if calls >= 1000 else "low"),
            })

    outreach.sort(key=lambda x: (-x["calls_per_day"], x["name"]))
    pct_remaining = round((unmigrated_calls / total_calls) * 100.0, 2) if total_calls > 0 else 0.0
    safe_to_sunset = len(outreach) == 0 or pct_remaining < 1.0
    return {
        "total_consumers": len(consumers),
        "migrated_count": migrated,
        "unmigrated_count": len(outreach),
        "total_calls_per_day": total_calls,
        "unmigrated_calls_per_day": unmigrated_calls,
        "unmigrated_traffic_pct": pct_remaining,
        "safe_to_sunset": safe_to_sunset,
        "outreach_list": outreach,
    }


def build_migration_checklist(
    old_version: str,
    new_version: str,
    tier: str = "public",
) -> dict[str, Any]:
    """Generate a structured API deprecation and sunset checklist."""
    if not old_version.strip() or not new_version.strip():
        raise ValueError("old_version and new_version must be non-empty")
    items = [
        f"Publish side-by-side schema diff from `{old_version}` to `{new_version}`.",
        f"Deploy RFC 8594 `Deprecation`, `Sunset`, and `Link` headers on `{old_version}` routes.",
        f"Provide tested client examples and migration guide targeting `{new_version}`.",
        "Instrument dashboards splitting traffic by API version and consumer ID.",
        "Notify active unmigrated consumers prior to each brownout window.",
        "Verify unmigrated traffic falls below 1% before switching responses to `410 Gone`.",
    ]
    if tier == "public":
        items.append("Confirm developer portal changelog and RSS/email announcement are live.")
    return {
        "old_version": old_version.strip(),
        "new_version": new_version.strip(),
        "tier": tier,
        "checklist": [{"item": text, "done": False} for text in items],
    }


def render_deprecation_notice(
    api_name: str,
    old_version: str,
    new_version: str,
    announce_date: str,
    sunset_date: str,
    tier: str = "public",
    successor_url: str = "https://api.example.com/v2",
    docs_url: str = "https://example.com/docs/migration",
    consumers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Render a bilingual EN/ZH Markdown deprecation announcement."""
    if not api_name.strip():
        raise ValueError("api_name must be non-empty")
    headers = build_deprecation_headers(announce_date, sunset_date, successor_url=successor_url, docs_url=docs_url)
    timeline = plan_sunset_timeline(announce_date, sunset_date, tier=tier)
    impact = audit_consumer_impact(consumers or [])
    checklist = build_migration_checklist(old_version, new_version, tier=tier)

    lines: list[str] = [
        f"# API Deprecation Notice: {api_name.strip()} `{old_version}` -> `{new_version}`",
        f"# API 弃用公告：{api_name.strip()} `{old_version}` 迁移至 `{new_version}`",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Tier | `{tier}` |",
        f"| Announce Date / 公告日期 | `{announce_date}` |",
        f"| Sunset Date / 下线日期 | `{sunset_date}` ({timeline['total_days']} days) |",
        f"| Window Compliant | {'yes' if timeline['window_compliant'] else 'no (min ' + str(timeline['min_required_days']) + 'd)'} |",
        f"| Safe to Sunset | {'yes' if impact['safe_to_sunset'] else 'no (' + str(impact['unmigrated_count']) + ' unmigrated)'} |",
        "",
        "## RFC 8594 Response Headers",
        "```http",
    ]
    for hk, hv in headers["headers"].items():
        lines.append(f"{hk}: {hv}")
    lines.extend([
        "```",
        "",
        "## Sunset Timeline / 下线时间线",
        "| Stage | Date | Action |",
        "| --- | --- | --- |",
    ])
    for ms in timeline["milestones"]:
        lines.append(f"| `{ms['stage']}` | `{ms['date']}` | {ms['action']} |")

    lines.extend(["", "## Migration Checklist / 迁移清单"])
    for chk in checklist["checklist"]:
        lines.append(f"- [ ] {chk['item']}")

    return {
        "markdown": "\n".join(lines) + "\n",
        "headers": headers,
        "timeline": timeline,
        "impact": impact,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "build_deprecation_headers":
            result = build_deprecation_headers(
                payload["deprecation_date"],
                payload["sunset_date"],
                str(payload.get("successor_url", "")),
                str(payload.get("docs_url", "")),
            )
        elif name == "plan_sunset_timeline":
            result = plan_sunset_timeline(payload["announce_date"], payload["sunset_date"], str(payload.get("tier", "public")))
        elif name == "audit_consumer_impact":
            result = audit_consumer_impact(payload["consumers"])
        elif name == "build_migration_checklist":
            result = build_migration_checklist(payload["old_version"], payload["new_version"], str(payload.get("tier", "public")))
        elif name == "render_deprecation_notice":
            result = render_deprecation_notice(
                api_name=payload["api_name"],
                old_version=payload["old_version"],
                new_version=payload["new_version"],
                announce_date=payload["announce_date"],
                sunset_date=payload["sunset_date"],
                tier=str(payload.get("tier", "public")),
                successor_url=str(payload.get("successor_url", "https://api.example.com/v2")),
                docs_url=str(payload.get("docs_url", "https://example.com/docs/migration")),
                consumers=payload.get("consumers"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="API deprecation and sunset lifecycle skill")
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
