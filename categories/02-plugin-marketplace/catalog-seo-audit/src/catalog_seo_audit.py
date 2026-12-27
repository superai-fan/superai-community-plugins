"""Pure-stdlib marketplace listing SEO, copy-quality, and duplicate-description auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-catalog-seo-audit"

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_TECH_ACRONYM_RE = re.compile(r"\b(MCP|DSH|JSON|YAML|TOML|SQL|CSV|SVG|AST|JWT|RBAC|SPDX|CLI|API|HTML|CSS|XML|HTTP)\b")
_ACTION_VERBS: frozenset[str] = frozenset({
    "validate", "audit", "check", "parse", "convert", "generate", "build", "analyze",
    "detect", "score", "compare", "diff", "compute", "simulate", "evaluate", "format",
    "render", "lint", "normalize", "rank", "plan", "verify", "extract", "merge",
})
_BUZZWORDS: frozenset[str] = frozenset({
    "revolutionary", "synergy", "disruptive", "cutting-edge", "next-gen", "best-in-class",
    "magical", "world-class", "ultimate", "seamlessly", "effortlessly",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_listing_copy",
        "description": "Audit a single plugin listing's titles, summaries, buzzwords, and tag alignment.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "listing": {"type": "object"},
            },
            "required": ["listing"],
        },
    },
    {
        "name": "check_en_zh_copy_parity",
        "description": "Check EN/ZH summary parity, length ratio, and shared technical acronyms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "summary_en": {"type": "string"},
                "summary_zh": {"type": "string"},
            },
            "required": ["summary_en", "summary_zh"],
        },
    },
    {
        "name": "detect_duplicate_descriptions",
        "description": "Detect exact or near-duplicate English descriptions across a catalog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "min_jaccard": {"type": "number"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "score_catalog_seo",
        "description": "Batch-score plugin listings for discoverability and copy quality (0-100, grade A-F).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "suggest_copy_improvements",
        "description": "Produce prioritized copywriting and keyword-placement improvements for one listing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "listing": {"type": "object"},
            },
            "required": ["listing"],
        },
    },
]


def _word_tokens(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall(text.lower()) if len(t) >= 3}


def check_en_zh_copy_parity(summary_en: str, summary_zh: str) -> dict[str, Any]:
    """Compare EN and ZH summary completeness, length ratio, and tech acronyms."""
    if not isinstance(summary_en, str) or not isinstance(summary_zh, str):
        raise ValueError("summary_en and summary_zh must be strings")
    en_s = summary_en.strip()
    zh_s = summary_zh.strip()
    issues: list[str] = []

    if not en_s:
        issues.append("summary_en is empty")
    if not zh_s:
        issues.append("summary_zh is empty")
    ratio = round(len(zh_s) / len(en_s), 3) if en_s else 0.0
    if en_s and zh_s and not (0.20 <= ratio <= 1.25):
        issues.append(f"ZH/EN character ratio {ratio} outside typical range [0.20, 1.25]")

    en_tech = set(_TECH_ACRONYM_RE.findall(en_s))
    zh_tech = set(_TECH_ACRONYM_RE.findall(zh_s))
    missing_in_zh = sorted(en_tech - zh_tech)
    if missing_in_zh:
        issues.append(f"Technical acronym(s) missing from summary_zh: {', '.join(missing_in_zh)}")

    return {
        "balanced": len(issues) == 0,
        "en_length": len(en_s),
        "zh_length": len(zh_s),
        "zh_en_ratio": ratio,
        "missing_acronyms_in_zh": missing_in_zh,
        "issues": issues,
    }


def audit_listing_copy(listing: dict[str, Any]) -> dict[str, Any]:
    """Audit a single marketplace plugin listing."""
    if not isinstance(listing, dict):
        raise ValueError("listing must be an object")
    pid = str(listing.get("id") or listing.get("slug") or "unknown")
    name_en = str(listing.get("name_en", "")).strip()
    name_zh = str(listing.get("name_zh", "")).strip()
    sum_en = str(listing.get("summary_en", "")).strip()
    sum_zh = str(listing.get("summary_zh", "")).strip()
    tags = [str(t).strip().lower() for t in (listing.get("intent_tags") or []) if str(t).strip()]

    score = 100
    issues: list[str] = []

    if not (6 <= len(name_en) <= 48):
        score -= 10
        issues.append(f"name_en length {len(name_en)} outside ideal [6, 48]")
    if not (4 <= len(name_zh) <= 24):
        score -= 10
        issues.append(f"name_zh length {len(name_zh)} outside ideal [4, 24]")
    if not (45 <= len(sum_en) <= 220):
        score -= 15
        issues.append(f"summary_en length {len(sum_en)} outside sweet spot [45, 220]")
    if not (18 <= len(sum_zh) <= 120):
        score -= 15
        issues.append(f"summary_zh length {len(sum_zh)} outside sweet spot [18, 120]")

    en_words = _word_tokens(sum_en)
    buzz_hits = sorted(en_words & _BUZZWORDS)
    if buzz_hits:
        score -= min(20, len(buzz_hits) * 10)
        issues.append(f"Remove vague buzzword(s): {', '.join(buzz_hits)}")

    has_action = bool(en_words & _ACTION_VERBS) or any(w.endswith("ing") for w in en_words)
    if not has_action:
        score -= 10
        issues.append("summary_en lacks clear action verb (e.g. validate, audit, convert)")

    en_tags = [t for t in tags if t.isascii()]
    if en_tags:
        low_sum = (name_en + " " + sum_en).lower()
        hit_tags = [t for t in en_tags if t in low_sum]
        if not hit_tags:
            score -= 15
            issues.append("No English intent_tags appear in name_en/summary_en")
    else:
        hit_tags = []

    parity = check_en_zh_copy_parity(sum_en, sum_zh)
    if not parity["balanced"]:
        score -= 5

    bounded = max(0, min(100, score))
    if bounded >= 90:
        grade = "A"
    elif bounded >= 80:
        grade = "B"
    elif bounded >= 70:
        grade = "C"
    elif bounded >= 60:
        grade = "D"
    else:
        grade = "F"

    return {
        "plugin_id": pid,
        "score": bounded,
        "grade": grade,
        "buzzwords": buzz_hits,
        "matched_tags_in_copy": hit_tags,
        "parity": parity,
        "issues": issues,
    }


def detect_duplicate_descriptions(
    catalog: list[dict[str, Any]],
    min_jaccard: float = 0.65,
) -> dict[str, Any]:
    """Find exact or near-duplicate English summaries across a catalog."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of listing dicts")
    thresh = max(0.1, min(1.0, float(min_jaccard)))
    pairs: list[dict[str, Any]] = []

    for i in range(len(catalog)):
        pi = str(catalog[i].get("id") or catalog[i].get("slug") or f"item-{i}")
        ti = _word_tokens(str(catalog[i].get("summary_en", "")))
        for j in range(i + 1, len(catalog)):
            pj = str(catalog[j].get("id") or catalog[j].get("slug") or f"item-{j}")
            tj = _word_tokens(str(catalog[j].get("summary_en", "")))
            if not ti or not tj:
                continue
            union = ti | tj
            jacc = len(ti & tj) / len(union)
            if jacc >= thresh:
                pairs.append({
                    "plugin_a": pi,
                    "plugin_b": pj,
                    "jaccard": round(jacc, 4),
                })

    pairs.sort(key=lambda p: -p["jaccard"])
    return {
        "total_listings": len(catalog),
        "duplicate_pair_count": len(pairs),
        "pairs": pairs,
    }


def score_catalog_seo(catalog: list[dict[str, Any]]) -> dict[str, Any]:
    """Batch-score catalog SEO quality."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of listing dicts")
    reports = [audit_listing_copy(entry) for entry in catalog]
    avg = round(sum(r["score"] for r in reports) / len(reports), 1) if reports else 0.0
    dupes = detect_duplicate_descriptions(catalog)
    return {
        "total_listings": len(reports),
        "average_score": avg,
        "duplicate_pair_count": dupes["duplicate_pair_count"],
        "listings": sorted(reports, key=lambda r: (r["score"], r["plugin_id"])),
    }


def suggest_copy_improvements(listing: dict[str, Any]) -> dict[str, Any]:
    """Generate prioritized SEO copy improvements for a listing."""
    audit = audit_listing_copy(listing)
    recs: list[str] = list(audit["issues"])
    recs.extend(audit["parity"]["issues"])
    return {
        "plugin_id": audit["plugin_id"],
        "score": audit["score"],
        "grade": audit["grade"],
        "recommendation_count": len(recs),
        "recommendations": recs,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_listing_copy":
            res = audit_listing_copy(args["listing"])
        elif tool_name == "check_en_zh_copy_parity":
            res = check_en_zh_copy_parity(args["summary_en"], args["summary_zh"])
        elif tool_name == "detect_duplicate_descriptions":
            res = detect_duplicate_descriptions(args["catalog"], min_jaccard=float(args.get("min_jaccard", 0.65)))
        elif tool_name == "score_catalog_seo":
            res = score_catalog_seo(args["catalog"])
        elif tool_name == "suggest_copy_improvements":
            res = suggest_copy_improvements(args["listing"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Marketplace listing SEO and copy auditor")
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
