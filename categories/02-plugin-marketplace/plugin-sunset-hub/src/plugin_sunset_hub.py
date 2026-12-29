"""Pure-stdlib marketplace plugin EOL, redirect-chain, and sunset-gate dashboard."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-sunset-hub"

_VALID_STATUSES: frozenset[str] = frozenset({"announced", "grace_period", "archived", "extended"})
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_sunset_registry",
        "description": "Validate plugin EOL registry entries, dates, grace windows, and statuses.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "compute_migration_progress",
        "description": "Compute per-plugin and overall consumer migration percentages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "resolve_redirect_map",
        "description": "Flatten replacement slug redirect chains and flag cycles or dangling targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "active_slugs": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "evaluate_eol_gates",
        "description": "Evaluate archive readiness gates relative to as_of_date and migration threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
                "min_migration_pct": {"type": "number"},
            },
            "required": ["entries", "as_of_date"],
        },
    },
    {
        "name": "render_sunset_dashboard",
        "description": "Render a bilingual EN/ZH Markdown EOL and migration dashboard.",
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


def _parse_date(val: Any) -> dt.date:
    txt = str(val or "").strip()
    if not _DATE_RE.match(txt):
        raise ValueError(f"Expected ISO date YYYY-MM-DD, got {val!r}")
    return dt.date.fromisoformat(txt)


def validate_sunset_registry(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate EOL registry records."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")
    errors: list[str] = []
    warnings: list[str] = []
    seen: set[str] = set()

    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"[{idx}]: entry must be an object")
            continue
        slug = str(entry.get("slug", "")).strip()
        if not slug:
            errors.append(f"[{idx}]: missing required 'slug'")
            continue
        if slug in seen:
            errors.append(f"{slug}: duplicate sunset entry")
        seen.add(slug)

        status = str(entry.get("status", "announced")).strip().lower()
        if status not in _VALID_STATUSES:
            errors.append(f"{slug}: invalid status '{status}'")
        try:
            _parse_date(entry.get("eol_date"))
        except ValueError as exc:
            errors.append(f"{slug}: {exc}")

        grace = int(entry.get("grace_days", 0))
        if grace < 0:
            errors.append(f"{slug}: grace_days cannot be negative")
        if not str(entry.get("replacement_slug", "")).strip():
            warnings.append(f"{slug}: no replacement_slug configured")
        migrated = int(entry.get("migrated_users", 0))
        total = int(entry.get("total_users", 0))
        if total < 0 or migrated < 0 or (total > 0 and migrated > total):
            errors.append(f"{slug}: invalid user counts ({migrated}/{total})")

    return {
        "valid": len(errors) == 0,
        "entry_count": len(entries),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def compute_migration_progress(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute per-plugin and overall consumer migration %."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")
    total_all = 0
    migrated_all = 0
    rows: list[dict[str, Any]] = []

    for entry in entries:
        slug = str(entry["slug"]).strip()
        total = max(0, int(entry.get("total_users", 0)))
        migrated = max(0, min(total, int(entry.get("migrated_users", 0))))
        pct = round((migrated / total) * 100.0, 2) if total > 0 else 100.0
        total_all += total
        migrated_all += migrated
        rows.append({
            "slug": slug,
            "migrated_users": migrated,
            "total_users": total,
            "remaining_users": total - migrated,
            "migration_pct": pct,
        })

    overall_pct = round((migrated_all / total_all) * 100.0, 2) if total_all > 0 else 100.0
    rows.sort(key=lambda r: (r["migration_pct"], r["slug"]))
    return {
        "entry_count": len(rows),
        "total_users": total_all,
        "migrated_users": migrated_all,
        "remaining_users": total_all - migrated_all,
        "overall_migration_pct": overall_pct,
        "plugins": rows,
    }


def resolve_redirect_map(
    entries: list[dict[str, Any]],
    active_slugs: list[str] | None = None,
) -> dict[str, Any]:
    """Flatten replacement slug redirect chains and flag cycles/dangling targets."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")
    direct: dict[str, str] = {}
    for entry in entries:
        slug = str(entry["slug"]).strip()
        rep = str(entry.get("replacement_slug", "")).strip()
        if rep:
            direct[slug] = rep

    known_active = set(str(s).strip() for s in active_slugs) if active_slugs is not None else None
    resolved: dict[str, str] = {}
    cycles: list[list[str]] = []
    dangling: list[dict[str, str]] = []

    for slug in sorted(direct):
        chain = [slug]
        cur = direct[slug]
        found_cycle = False
        while cur in direct:
            if cur in chain:
                cycles.append(chain[chain.index(cur) :] + [cur])
                found_cycle = True
                break
            chain.append(cur)
            cur = direct[cur]
        if found_cycle:
            continue
        resolved[slug] = cur
        if known_active is not None and cur not in known_active:
            dangling.append({"from": slug, "target": cur})

    return {
        "redirect_count": len(resolved),
        "redirects": resolved,
        "cycles": cycles,
        "dangling": dangling,
        "valid": not cycles and not dangling,
    }


def evaluate_eol_gates(
    entries: list[dict[str, Any]],
    as_of_date: str,
    min_migration_pct: float = 90.0,
) -> dict[str, Any]:
    """Determine archive readiness gates relative to as_of_date."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")
    today = _parse_date(as_of_date)
    thresh = float(min_migration_pct)
    mig_map = {r["slug"]: r for r in compute_migration_progress(entries)["plugins"]}
    results: list[dict[str, Any]] = []
    counts = {"ready_to_archive": 0, "blocked_low_migration": 0, "active_grace": 0, "scheduled": 0}

    for entry in entries:
        slug = str(entry["slug"]).strip()
        eol = _parse_date(entry["eol_date"])
        grace_days = max(0, int(entry.get("grace_days", 0)))
        grace_end = eol + dt.timedelta(days=grace_days)
        days_to_eol = (eol - today).days
        days_to_grace_end = (grace_end - today).days
        pct = mig_map[slug]["migration_pct"]

        if days_to_eol > 0:
            gate = "scheduled"
        elif days_to_grace_end > 0:
            gate = "active_grace"
        elif pct >= thresh:
            gate = "ready_to_archive"
        else:
            gate = "blocked_low_migration"
        counts[gate] += 1
        results.append({
            "slug": slug,
            "eol_date": eol.isoformat(),
            "grace_end": grace_end.isoformat(),
            "days_to_eol": days_to_eol,
            "migration_pct": pct,
            "gate": gate,
            "replacement_slug": str(entry.get("replacement_slug", "")).strip() or None,
        })

    results.sort(key=lambda r: (r["days_to_eol"], r["slug"]))
    return {
        "as_of_date": today.isoformat(),
        "min_migration_pct": thresh,
        "summary": counts,
        "entries": results,
    }


def render_sunset_dashboard(
    entries: list[dict[str, Any]],
    as_of_date: str,
    title: str = "Plugin Sunset Dashboard",
) -> dict[str, Any]:
    """Render bilingual EN/ZH Markdown sunset dashboard."""
    gates = evaluate_eol_gates(entries, as_of_date=as_of_date)
    mig = compute_migration_progress(entries)
    lines = [
        f"# {title}",
        "",
        f"- As of / 日期: `{gates['as_of_date']}` | Overall Migration / 总迁移率: **{mig['overall_migration_pct']}%**",
        f"- Ready to Archive / 可归档: {gates['summary']['ready_to_archive']} | Blocked / 阻塞: {gates['summary']['blocked_low_migration']}",
        "",
        "| Slug / 插件 | Gate / 状态 | EOL / 下线日 | Grace End / 宽限截止 | Migration / 迁移率 | Replacement / 替代 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in gates["entries"]:
        rep = f"`{item['replacement_slug']}`" if item["replacement_slug"] else "_none_"
        lines.append(
            f"| `{item['slug']}` | `{item['gate']}` | {item['eol_date']} | {item['grace_end']} | {item['migration_pct']}% | {rep} |"
        )
    return {
        "title": title,
        "overall_migration_pct": mig["overall_migration_pct"],
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_sunset_registry":
            res = validate_sunset_registry(args["entries"])
        elif tool_name == "compute_migration_progress":
            res = compute_migration_progress(args["entries"])
        elif tool_name == "resolve_redirect_map":
            res = resolve_redirect_map(args["entries"], active_slugs=args.get("active_slugs"))
        elif tool_name == "evaluate_eol_gates":
            res = evaluate_eol_gates(
                args["entries"],
                str(args["as_of_date"]),
                min_migration_pct=float(args.get("min_migration_pct", 90.0)),
            )
        elif tool_name == "render_sunset_dashboard":
            res = render_sunset_dashboard(
                args["entries"],
                str(args["as_of_date"]),
                title=str(args.get("title", "Plugin Sunset Dashboard")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Marketplace plugin EOL and sunset dashboard")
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
