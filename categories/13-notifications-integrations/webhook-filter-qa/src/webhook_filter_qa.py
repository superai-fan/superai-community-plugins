"""Webhook Event Filter & Subscription Rule QA (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-filter-qa"


def _normalize_catalog(catalog: list[str]) -> list[str]:
    if not isinstance(catalog, list) or not catalog:
        raise ValueError("catalog must be a non-empty list of event names.")
    return sorted({str(e).strip() for e in catalog if str(e).strip()})


def _normalize_subscriptions(subscriptions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(subscriptions, list) or not subscriptions:
        raise ValueError("subscriptions must be a non-empty list.")
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, entry in enumerate(subscriptions):
        if not isinstance(entry, dict):
            raise ValueError(f"Subscription entry {idx} must be an object.")
        sid = str(entry.get("id", f"sub-{idx + 1}")).strip()
        if sid in seen:
            raise ValueError(f"Duplicate subscription id: {sid}")
        seen.add(sid)
        endpoint = str(entry.get("endpoint", f"https://hooks.example.org/{sid}")).strip()
        raw_pats = entry.get("patterns", [])
        if not isinstance(raw_pats, list):
            raise ValueError(f"Subscription '{sid}' patterns must be a list.")
        patterns = [str(p).strip() for p in raw_pats if str(p).strip()]
        exclude_raw = entry.get("exclude", [])
        excludes = [str(p).strip() for p in exclude_raw if str(p).strip()] if isinstance(exclude_raw, list) else []
        result.append(
            {
                "id": sid,
                "endpoint": endpoint,
                "patterns": patterns,
                "exclude": excludes,
            }
        )
    return result


def _matched_events(sub: dict[str, Any], catalog: list[str]) -> list[str]:
    hits: set[str] = set()
    for event in catalog:
        included = any(fnmatch.fnmatchcase(event, pat) for pat in sub["patterns"])
        if not included:
            continue
        excluded = any(fnmatch.fnmatchcase(event, ex) for ex in sub["exclude"])
        if not excluded:
            hits.add(event)
    return sorted(hits)


def evaluate_subscription_filters(
    catalog: list[str],
    subscriptions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Evaluate webhook subscription filters against an event catalog."""
    events = _normalize_catalog(catalog)
    subs = _normalize_subscriptions(subscriptions)

    dead_patterns: list[dict[str, str]] = []
    broad_wildcards: list[dict[str, str]] = []
    empty_subscriptions: list[str] = []
    covered_events: set[str] = set()
    sub_reports: list[dict[str, Any]] = []

    for sub in subs:
        if not sub["patterns"]:
            empty_subscriptions.append(sub["id"])
        matched = _matched_events(sub, events)
        covered_events.update(matched)
        for pat in sub["patterns"]:
            if pat in ("*", "**", "*.*"):
                broad_wildcards.append({"subscription_id": sub["id"], "pattern": pat})
            if not any(fnmatch.fnmatchcase(ev, pat) for ev in events):
                dead_patterns.append({"subscription_id": sub["id"], "pattern": pat})
        sub_reports.append(
            {
                "id": sub["id"],
                "endpoint": sub["endpoint"],
                "pattern_count": len(sub["patterns"]),
                "matched_count": len(matched),
                "matched_events": matched,
                "coverage_pct": round((len(matched) / len(events)) * 100.0, 2),
            }
        )

    uncovered = sorted(set(events) - covered_events)
    health = max(
        0,
        100 - len(dead_patterns) * 12 - len(broad_wildcards) * 20 - len(empty_subscriptions) * 25,
    )
    return {
        "catalog_size": len(events),
        "subscription_count": len(subs),
        "health_score": health,
        "dead_patterns": dead_patterns,
        "broad_wildcards": broad_wildcards,
        "empty_subscriptions": empty_subscriptions,
        "uncovered_events": uncovered,
        "subscriptions": sub_reports,
    }


def detect_duplicate_deliveries(
    catalog: list[str],
    subscriptions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Detect events matched by multiple subscriptions targeting the same endpoint."""
    events = _normalize_catalog(catalog)
    subs = _normalize_subscriptions(subscriptions)

    by_endpoint: dict[str, dict[str, list[str]]] = {}
    for sub in subs:
        ep = sub["endpoint"]
        ep_map = by_endpoint.setdefault(ep, {})
        for ev in _matched_events(sub, events):
            ep_map.setdefault(ev, []).append(sub["id"])

    overlaps: list[dict[str, Any]] = []
    for ep, ev_map in sorted(by_endpoint.items()):
        for ev, sub_ids in sorted(ev_map.items()):
            if len(sub_ids) > 1:
                overlaps.append(
                    {
                        "endpoint": ep,
                        "event": ev,
                        "subscription_ids": sorted(sub_ids),
                        "delivery_multiplier": len(sub_ids),
                    }
                )

    return {
        "has_duplicates": len(overlaps) > 0,
        "duplicate_count": len(overlaps),
        "overlaps": overlaps,
    }


def optimize_filter_list(
    catalog: list[str],
    patterns: list[str],
) -> dict[str, Any]:
    """Prune dead and shadowed webhook filter patterns while preserving matched events."""
    events = _normalize_catalog(catalog)
    cleaned = [str(p).strip() for p in patterns if str(p).strip()]
    if not cleaned:
        raise ValueError("patterns must be a non-empty list.")

    coverage_map: list[tuple[str, frozenset[str]]] = []
    removed_dead: list[str] = []
    for pat in cleaned:
        matched = frozenset(ev for ev in events if fnmatch.fnmatchcase(ev, pat))
        if not matched:
            removed_dead.append(pat)
        else:
            coverage_map.append((pat, matched))

    coverage_map.sort(key=lambda item: (-len(item[1]), len(item[0]), item[0]))
    kept: list[str] = []
    removed_redundant: list[str] = []
    covered: set[str] = set()

    for pat, matched in coverage_map:
        if matched.issubset(covered):
            removed_redundant.append(pat)
            continue
        kept.append(pat)
        covered.update(matched)

    return {
        "original_count": len(cleaned),
        "optimized_count": len(kept),
        "matched_event_count": len(covered),
        "optimized_patterns": kept,
        "removed_dead": removed_dead,
        "removed_redundant": removed_redundant,
    }


def render_filter_audit_md(
    catalog: list[str],
    subscriptions: list[dict[str, Any]],
    title: str = "Webhook Subscription Filter Audit",
) -> dict[str, Any]:
    """Render a Markdown audit report of webhook subscription filters and overlaps."""
    eval_res = evaluate_subscription_filters(catalog, subscriptions)
    dup_res = detect_duplicate_deliveries(catalog, subscriptions)

    lines = [
        f"# {title}",
        "",
        f"- **Catalog Events**: {eval_res['catalog_size']}",
        f"- **Subscriptions**: {eval_res['subscription_count']}",
        f"- **Health Score**: {eval_res['health_score']}/100",
        f"- **Broad Wildcards**: {len(eval_res['broad_wildcards'])}",
        f"- **Dead Patterns**: {len(eval_res['dead_patterns'])}",
        f"- **Duplicate Endpoint Deliveries**: {dup_res['duplicate_count']}",
        "",
        "## Subscription Coverage",
        "",
        "| Subscription | Endpoint | Matched | Coverage |",
        "| --- | --- | ---: | ---: |",
    ]
    for sub in eval_res["subscriptions"]:
        lines.append(
            f"| {sub['id']} | `{sub['endpoint']}` | {sub['matched_count']} | {sub['coverage_pct']}% |"
        )

    if eval_res["dead_patterns"]:
        lines.extend(["", "## Dead Patterns", ""])
        for item in eval_res["dead_patterns"]:
            lines.append(f"- `{item['subscription_id']}`: `{item['pattern']}` matches 0 events.")

    if dup_res["overlaps"]:
        lines.extend(["", "## Duplicate Deliveries", ""])
        for ov in dup_res["overlaps"]:
            lines.append(
                f"- `{ov['event']}` -> `{ov['endpoint']}` matched by {', '.join(ov['subscription_ids'])}"
            )

    return {
        "title": title,
        "health_score": eval_res["health_score"],
        "duplicate_count": dup_res["duplicate_count"],
        "markdown": "\n".join(lines),
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_subscription_filters",
        "description": "Evaluate webhook event filter patterns against a catalog to catch dead rules and broad wildcards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "string"}},
                "subscriptions": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["catalog", "subscriptions"],
        },
    },
    {
        "name": "detect_duplicate_deliveries",
        "description": "Detect events matched by multiple subscriptions pointing to the same endpoint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "string"}},
                "subscriptions": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["catalog", "subscriptions"],
        },
    },
    {
        "name": "optimize_filter_list",
        "description": "Remove dead and redundant glob/exact webhook filter patterns preserving coverage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "string"}},
                "patterns": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["catalog", "patterns"],
        },
    },
    {
        "name": "render_filter_audit_md",
        "description": "Render a Markdown audit summary of webhook filter coverage, dead rules, and overlaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "string"}},
                "subscriptions": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Webhook Subscription Filter Audit"},
            },
            "required": ["catalog", "subscriptions"],
        },
    },
]

TOOL_HANDLERS = {
    "evaluate_subscription_filters": evaluate_subscription_filters,
    "detect_duplicate_deliveries": detect_duplicate_deliveries,
    "optimize_filter_list": optimize_filter_list,
    "render_filter_audit_md": render_filter_audit_md,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Webhook Event Filter & Subscription Rule QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
