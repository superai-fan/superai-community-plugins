"""Marketplace navigation shelf and search-facet generator.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import sys
from typing import Any

PLUGIN_ID = "superai-catalog-facet-gen"

_CURATED_SYNONYMS: list[tuple[str, list[str]]] = [
    ("audit", ["audit", "lint", "inspect", "verify", "审计", "检查", "校验"]),
    ("security", ["security", "zero-trust", "policy", "perm", "安全", "权限", "零信任"]),
    ("schema", ["schema", "manifest", "spec", "contract", "规范", "清单", "契约"]),
    ("search", ["search", "index", "facet", "catalog", "检索", "索引", "分面"]),
    ("planner", ["plan", "planner", "schedule", "roadmap", "规划", "排期", "路线"]),
    ("visual", ["svg", "chart", "plot", "badge", "可视化", "图表", "徽章"]),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_facet_taxonomy",
        "description": "Build category trees and execution_mode, compat, and tag facet counts from catalog entries.",
        "inputSchema": {
            "type": "object",
            "required": ["entries"],
            "properties": {
                "entries": {"type": "array"},
                "top_tags": {"type": "integer"},
            },
        },
    },
    {
        "name": "generate_starter_shelves",
        "description": "Curate themed marketplace starter shelves from INDEX.json entries.",
        "inputSchema": {
            "type": "object",
            "required": ["entries"],
            "properties": {
                "entries": {"type": "array"},
                "per_shelf": {"type": "integer"},
            },
        },
    },
    {
        "name": "build_synonym_packs",
        "description": "Generate bilingual search synonym expansion packs grounded in catalog tags.",
        "inputSchema": {
            "type": "object",
            "required": ["entries"],
            "properties": {
                "entries": {"type": "array"},
                "extra_groups": {"type": "array"},
            },
        },
    },
    {
        "name": "filter_by_facets",
        "description": "Filter catalog entries by facets and return matching items with updated facet counts.",
        "inputSchema": {
            "type": "object",
            "required": ["entries"],
            "properties": {
                "entries": {"type": "array"},
                "category": {"type": "string"},
                "execution_mode": {"type": "string"},
                "compat": {"type": "string"},
                "tag": {"type": "string"},
                "query": {"type": "string"},
                "verified_only": {"type": "boolean"},
            },
        },
    },
    {
        "name": "render_navigation_report",
        "description": "Render a Markdown marketplace navigation tree, starter shelves, and facet summary.",
        "inputSchema": {
            "type": "object",
            "required": ["entries"],
            "properties": {
                "entries": {"type": "array"},
                "title": {"type": "string"},
                "per_shelf": {"type": "integer"},
            },
        },
    },
]


def _normalize_entries(raw_entries: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_entries, list):
        raise ValueError("'entries' must be a list.")
    entries: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_entries):
        if not isinstance(item, dict):
            raise ValueError(f"Entry #{idx} must be an object.")
        slug = str(item.get("slug") or item.get("id") or "").strip()
        if not slug:
            raise ValueError(f"Entry #{idx} requires 'slug' or 'id'.")
        tags = sorted({str(t).strip().lower() for t in (item.get("intent_tags") or []) if str(t).strip()})
        compat = sorted({str(c).strip().lower() for c in (item.get("compat") or []) if str(c).strip()})
        entries.append(
            {
                "slug": slug,
                "name_en": str(item.get("name_en") or slug).strip(),
                "category": str(item.get("category") or "general").strip(),
                "execution_mode": str(item.get("execution_mode") or "cloud_mcp").strip(),
                "compat": compat,
                "intent_tags": tags,
                "summary_en": str(item.get("summary_en") or "").strip(),
                "zero_trust_verified": bool(item.get("zero_trust_verified", True)),
            }
        )
    return entries


def _compute_facets(entries: list[dict[str, Any]], top_tags: int = 20) -> dict[str, Any]:
    cat_counts: Counter[str] = Counter()
    cat_modes: dict[str, Counter[str]] = {}
    mode_counts: Counter[str] = Counter()
    compat_counts: Counter[str] = Counter()
    tag_counts: Counter[str] = Counter()
    verified_count = 0

    for item in entries:
        cat = item["category"]
        mode = item["execution_mode"]
        cat_counts[cat] += 1
        cat_modes.setdefault(cat, Counter())[mode] += 1
        mode_counts[mode] += 1
        for host in item["compat"]:
            compat_counts[host] += 1
        for tag in item["intent_tags"]:
            tag_counts[tag] += 1
        if item["zero_trust_verified"]:
            verified_count += 1

    category_tree = [
        {
            "category": cat,
            "count": count,
            "modes": dict(cat_modes[cat].most_common()),
        }
        for cat, count in cat_counts.most_common()
    ]
    return {
        "total_entries": len(entries),
        "verified_count": verified_count,
        "category_tree": category_tree,
        "facets": {
            "category": dict(cat_counts.most_common()),
            "execution_mode": dict(mode_counts.most_common()),
            "compat": dict(compat_counts.most_common()),
            "intent_tags": dict(tag_counts.most_common(top_tags)),
        },
    }


def _tool_build_facet_taxonomy(args: dict[str, Any]) -> dict[str, Any]:
    entries = _normalize_entries(args.get("entries"))
    top_tags = max(1, int(args.get("top_tags", 20)))
    return _compute_facets(entries, top_tags=top_tags)


def _tool_generate_starter_shelves(args: dict[str, Any]) -> dict[str, Any]:
    entries = _normalize_entries(args.get("entries"))
    per_shelf = max(1, int(args.get("per_shelf", 5)))
    shelf_defs: list[tuple[str, str, Any]] = [
        (
            "local-first-audit",
            "Local-First Audit & Lint",
            lambda e: e["execution_mode"] == "local_bridge" and e["zero_trust_verified"],
        ),
        (
            "cloud-mcp-planners",
            "Cloud MCP Planners & Analyzers",
            lambda e: e["execution_mode"] == "cloud_mcp",
        ),
        (
            "security-and-policy",
            "Zero-Trust Security & Governance",
            lambda e: "安全" in e["category"]
            or any(k in e["intent_tags"] for k in ("security", "policy", "audit", "zero-trust", "安全")),
        ),
        (
            "cross-host-ready",
            "Cross-Host Ready (SuperAI + MCP + DSH)",
            lambda e: {"superai", "mcp", "dsh"}.issubset(set(e["compat"])),
        ),
    ]

    shelves: list[dict[str, Any]] = []
    for shelf_id, label, pred in shelf_defs:
        matches = [e for e in entries if pred(e)]
        matches.sort(key=lambda e: (-len(e["intent_tags"]), e["slug"]))
        picked = [
            {"slug": m["slug"], "name_en": m["name_en"], "category": m["category"], "execution_mode": m["execution_mode"]}
            for m in matches[:per_shelf]
        ]
        shelves.append({"shelf_id": shelf_id, "title": label, "total_matches": len(matches), "items": picked})

    return {
        "shelves": shelves,
        "summary": {
            "shelf_count": len(shelves),
            "non_empty_shelves": sum(1 for s in shelves if s["items"]),
            "catalog_size": len(entries),
        },
    }


def _tool_build_synonym_packs(args: dict[str, Any]) -> dict[str, Any]:
    entries = _normalize_entries(args.get("entries"))
    catalog_tags = {tag for e in entries for tag in e["intent_tags"]}
    packs: list[dict[str, Any]] = []

    for key, terms in _CURATED_SYNONYMS:
        matched_in_catalog = sorted(t for t in terms if t.lower() in catalog_tags)
        packs.append(
            {
                "pack_id": f"syn-{key}",
                "canonical": key,
                "terms": list(dict.fromkeys(t.lower() for t in terms)),
                "matched_catalog_tags": matched_in_catalog,
                "coverage_count": len(matched_in_catalog),
            }
        )

    for idx, extra in enumerate(args.get("extra_groups") or []):
        if isinstance(extra, list) and extra:
            clean = list(dict.fromkeys(str(t).strip().lower() for t in extra if str(t).strip()))
            if clean:
                matched = sorted(t for t in clean if t in catalog_tags)
                packs.append(
                    {
                        "pack_id": f"syn-custom-{idx + 1}",
                        "canonical": clean[0],
                        "terms": clean,
                        "matched_catalog_tags": matched,
                        "coverage_count": len(matched),
                    }
                )

    return {
        "packs": packs,
        "summary": {
            "pack_count": len(packs),
            "catalog_tag_count": len(catalog_tags),
            "active_pack_count": sum(1 for p in packs if p["coverage_count"] > 0),
        },
    }


def _tool_filter_by_facets(args: dict[str, Any]) -> dict[str, Any]:
    entries = _normalize_entries(args.get("entries"))
    cat = str(args.get("category") or "").strip()
    mode = str(args.get("execution_mode") or "").strip().lower()
    compat = str(args.get("compat") or "").strip().lower()
    tag = str(args.get("tag") or "").strip().lower()
    query = str(args.get("query") or "").strip().lower()
    verified_only = bool(args.get("verified_only", False))

    matched: list[dict[str, Any]] = []
    for item in entries:
        if cat and item["category"] != cat:
            continue
        if mode and item["execution_mode"].lower() != mode:
            continue
        if compat and compat not in item["compat"]:
            continue
        if tag and tag not in item["intent_tags"]:
            continue
        if verified_only and not item["zero_trust_verified"]:
            continue
        if query:
            hay = " ".join([item["slug"], item["name_en"], item["summary_en"], " ".join(item["intent_tags"])]).lower()
            if query not in hay:
                continue
        matched.append(item)

    return {
        "matched_count": len(matched),
        "items": [{"slug": m["slug"], "name_en": m["name_en"], "category": m["category"], "execution_mode": m["execution_mode"]} for m in matched],
        "facets": _compute_facets(matched, top_tags=12)["facets"],
    }


def _tool_render_navigation_report(args: dict[str, Any]) -> dict[str, Any]:
    taxonomy = _tool_build_facet_taxonomy({"entries": args.get("entries")})
    shelves = _tool_generate_starter_shelves({"entries": args.get("entries"), "per_shelf": args.get("per_shelf", 5)})
    title = str(args.get("title") or "Marketplace Navigation & Facet Report").strip()
    lines = [
        f"# {title}",
        "",
        f"- Total plugins: **{taxonomy['total_entries']}** | Verified: **{taxonomy['verified_count']}**",
        f"- Categories: **{len(taxonomy['category_tree'])}** | Starter shelves: **{shelves['summary']['non_empty_shelves']}/{shelves['summary']['shelf_count']}**",
        "",
        "## Category Tree",
        "",
    ]
    for node in taxonomy["category_tree"]:
        lines.append(f"- **{node['category']}**: {node['count']} plugins")
    lines.extend(["", "## Curated Starter Shelves", ""])
    for shelf in shelves["shelves"]:
        slugs = ", ".join(f"`{it['slug']}`" for it in shelf["items"]) or "_empty_"
        lines.append(f"- **{shelf['title']}** ({shelf['total_matches']} matches): {slugs}")
    return {
        "markdown": "\n".join(lines) + "\n",
        "total_entries": taxonomy["total_entries"],
        "shelf_count": shelves["summary"]["shelf_count"],
    }


_DISPATCH = {
    "build_facet_taxonomy": _tool_build_facet_taxonomy,
    "generate_starter_shelves": _tool_generate_starter_shelves,
    "build_synonym_packs": _tool_build_synonym_packs,
    "filter_by_facets": _tool_filter_by_facets,
    "render_navigation_report": _tool_render_navigation_report,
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
    parser = argparse.ArgumentParser(prog="catalog-facet-gen")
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
