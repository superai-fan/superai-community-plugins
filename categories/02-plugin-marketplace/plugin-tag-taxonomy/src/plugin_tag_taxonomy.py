"""Pure-stdlib marketplace intent_tags normalizer, synonym clusterer, and taxonomy auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-tag-taxonomy"

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_GENERIC_TAGS: frozenset[str] = frozenset({
    "tool", "plugin", "helper", "util", "utils", "utility", "ai", "app", "misc",
    "工具", "插件", "助手", "通用",
})

_SYNONYM_MAP: dict[str, str] = {
    "sec": "security",
    "sec-audit": "security-audit",
    "security-check": "security-audit",
    "lint": "linter",
    "linting": "linter",
    "fmt": "formatter",
    "format": "formatter",
    "perf": "performance",
    "doc": "docs",
    "documentation": "docs",
    "changelog-gen": "changelog",
    "release-note": "release-notes",
    "perm": "permissions",
    "perms": "permissions",
    "permission": "permissions",
    "schema-validation": "schema",
    "json-schema": "schema",
    "auto": "automation",
    "安全审计": "安全",
    "权限检查": "权限审计",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "normalize_intent_tags",
        "description": "Normalize, map synonyms, deduplicate, and validate a list of intent_tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tags": {"type": "array", "items": {"type": "string"}},
                "apply_synonyms": {"type": "boolean"},
            },
            "required": ["tags"],
        },
    },
    {
        "name": "cluster_synonym_tags",
        "description": "Cluster synonym and near-duplicate tags across a list of tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["tags"],
        },
    },
    {
        "name": "audit_catalog_tagging",
        "description": "Audit a plugin catalog for under-tagged, over-tagged, generic, or single-language entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "min_tags": {"type": "integer"},
                "max_tags": {"type": "integer"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "compute_category_coverage",
        "description": "Measure unique keywords and bilingual tag coverage per marketplace category.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "suggest_tag_improvements",
        "description": "Generate tag normalization rewrites and bilingual balance advice for one plugin.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plugin": {"type": "object"},
            },
            "required": ["plugin"],
        },
    },
]


def _normalize_single(raw: str, apply_synonyms: bool = True) -> str:
    txt = str(raw).strip()
    if not txt:
        return ""
    if _CJK_RE.search(txt):
        out = re.sub(r"\s+", "", txt)
    else:
        out = re.sub(r"[_\s]+", "-", txt.lower())
        out = re.sub(r"[^a-z0-9-]+", "-", out)
        out = re.sub(r"-{2,}", "-", out).strip("-")
    if apply_synonyms and out in _SYNONYM_MAP:
        out = _SYNONYM_MAP[out]
    return out[:40]


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def normalize_intent_tags(tags: list[str], apply_synonyms: bool = True) -> dict[str, Any]:
    """Normalize and deduplicate intent tags."""
    if not isinstance(tags, list):
        raise ValueError("tags must be a list of strings")
    normalized: list[str] = []
    rewrites: list[dict[str, str]] = []
    dropped_duplicates: list[str] = []
    generic_flagged: list[str] = []

    for raw in tags:
        orig = str(raw)
        clean = _normalize_single(orig, apply_synonyms=apply_synonyms)
        if not clean:
            continue
        if clean != orig.strip():
            rewrites.append({"from": orig, "to": clean})
        if clean in normalized:
            dropped_duplicates.append(orig)
            continue
        normalized.append(clean)
        if clean in _GENERIC_TAGS:
            generic_flagged.append(clean)

    return {
        "input_count": len(tags),
        "output_count": len(normalized),
        "normalized": normalized,
        "rewrites": rewrites,
        "dropped_duplicates": dropped_duplicates,
        "generic_tags": sorted(set(generic_flagged)),
    }


def cluster_synonym_tags(tags: list[str]) -> dict[str, Any]:
    """Group synonym and edit-distance-1 tags into canonical clusters."""
    if not isinstance(tags, list):
        raise ValueError("tags must be a list of strings")
    cleaned = sorted({str(t).strip() for t in tags if str(t).strip()})
    by_canon: dict[str, list[str]] = {}
    for tag in cleaned:
        canon = _normalize_single(tag, apply_synonyms=True)
        by_canon.setdefault(canon, []).append(tag)

    canons = sorted(by_canon.keys())
    merged_into: dict[str, str] = {}
    for i in range(len(canons)):
        a = canons[i]
        if a in merged_into or _CJK_RE.search(a) or len(a) < 4:
            continue
        for j in range(i + 1, len(canons)):
            b = canons[j]
            if b in merged_into or _CJK_RE.search(b) or abs(len(a) - len(b)) > 1:
                continue
            if _levenshtein(a, b) == 1:
                by_canon[a].extend(by_canon[b])
                merged_into[b] = a

    clusters = [
        {"canonical": k, "members": sorted(set(v))}
        for k, v in sorted(by_canon.items())
        if k not in merged_into and len(set(v)) > 1
    ]
    return {
        "unique_input_tags": len(cleaned),
        "cluster_count": len(clusters),
        "clusters": clusters,
    }


def _lang_flags(tags: list[str]) -> tuple[bool, bool]:
    has_zh = any(_CJK_RE.search(t) for t in tags)
    has_en = any(not _CJK_RE.search(t) and any(ch.isalpha() for ch in t) for t in tags)
    return has_en, has_zh


def audit_catalog_tagging(
    catalog: list[dict[str, Any]],
    min_tags: int = 6,
    max_tags: int = 10,
) -> dict[str, Any]:
    """Audit catalog plugins for tagging quality issues."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin dicts")
    issues: list[dict[str, Any]] = []
    healthy = 0

    for entry in catalog:
        pid = str(entry.get("id") or entry.get("slug") or "unknown")
        raw_tags = [str(t).strip() for t in (entry.get("intent_tags") or []) if str(t).strip()]
        flags: list[str] = []
        if len(raw_tags) < min_tags:
            flags.append(f"under_tagged({len(raw_tags)}<{min_tags})")
        if len(raw_tags) > max_tags:
            flags.append(f"over_tagged({len(raw_tags)}>{max_tags})")
        if len(set(raw_tags)) != len(raw_tags):
            flags.append("duplicate_tags")
        has_en, has_zh = _lang_flags(raw_tags)
        if not (has_en and has_zh):
            flags.append("missing_bilingual_tags")
        norm_set = {_normalize_single(t) for t in raw_tags}
        if raw_tags and norm_set <= _GENERIC_TAGS:
            flags.append("only_generic_tags")

        if flags:
            issues.append({"plugin_id": pid, "flags": flags, "tag_count": len(raw_tags)})
        else:
            healthy += 1

    return {
        "total_plugins": len(catalog),
        "healthy_count": healthy,
        "issue_count": len(issues),
        "issues": issues,
    }


def compute_category_coverage(catalog: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute keyword richness and bilingual coverage per category."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin dicts")
    by_cat: dict[str, dict[str, Any]] = {}
    for entry in catalog:
        cat = str(entry.get("category") or "uncategorized")
        tags = [_normalize_single(t) for t in (entry.get("intent_tags") or []) if str(t).strip()]
        bucket = by_cat.setdefault(cat, {"plugins": 0, "bilingual": 0, "freq": {}})
        bucket["plugins"] += 1
        has_en, has_zh = _lang_flags(tags)
        if has_en and has_zh:
            bucket["bilingual"] += 1
        for tag in set(tags):
            bucket["freq"][tag] = bucket["freq"].get(tag, 0) + 1

    summary: dict[str, dict[str, Any]] = {}
    for cat, data in sorted(by_cat.items()):
        top = sorted(data["freq"].items(), key=lambda kv: (-kv[1], kv[0]))[:10]
        summary[cat] = {
            "plugin_count": data["plugins"],
            "unique_tags": len(data["freq"]),
            "bilingual_ratio": round(data["bilingual"] / data["plugins"], 4) if data["plugins"] else 0.0,
            "top_tags": [{"tag": t, "count": c} for t, c in top],
        }
    return {"category_count": len(summary), "categories": summary}


def suggest_tag_improvements(plugin: dict[str, Any]) -> dict[str, Any]:
    """Suggest normalized tags and missing language balance for one plugin."""
    if not isinstance(plugin, dict):
        raise ValueError("plugin must be an object")
    raw_tags = [str(t) for t in (plugin.get("intent_tags") or [])]
    norm = normalize_intent_tags(raw_tags, apply_synonyms=True)
    has_en, has_zh = _lang_flags(norm["normalized"])
    suggestions: list[str] = []
    if not has_en:
        slug_parts = [p for p in str(plugin.get("slug", "")).lower().split("-") if len(p) >= 2]
        suggestions.append(f"Add English intent tags such as: {', '.join(slug_parts[:3]) or 'domain-specific terms'}")
    if not has_zh:
        suggestions.append("Add 2-3 concise Chinese intent tags matching the plugin's core capability.")
    if len(norm["normalized"]) < 6:
        suggestions.append(f"Expand tag count from {len(norm['normalized'])} to at least 6 unique tags.")
    if norm["generic_tags"]:
        suggestions.append(f"Replace generic tag(s): {', '.join(norm['generic_tags'])}")
    if norm["rewrites"]:
        suggestions.append(f"Apply {len(norm['rewrites'])} normalization rewrite(s).")

    return {
        "plugin_id": str(plugin.get("id") or plugin.get("slug") or "unknown"),
        "recommended_tags": norm["normalized"],
        "rewrites": norm["rewrites"],
        "suggestions": suggestions,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "normalize_intent_tags":
            res = normalize_intent_tags(args["tags"], apply_synonyms=bool(args.get("apply_synonyms", True)))
        elif tool_name == "cluster_synonym_tags":
            res = cluster_synonym_tags(args["tags"])
        elif tool_name == "audit_catalog_tagging":
            res = audit_catalog_tagging(
                args["catalog"],
                min_tags=int(args.get("min_tags", 6)),
                max_tags=int(args.get("max_tags", 10)),
            )
        elif tool_name == "compute_category_coverage":
            res = compute_category_coverage(args["catalog"])
        elif tool_name == "suggest_tag_improvements":
            res = suggest_tag_improvements(args["plugin"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Marketplace intent_tags taxonomy auditor")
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
