"""Cross-registry EN/ZH localization completeness and glossary auditor.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-catalog-i18n-gap"

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_PLACEHOLDER_RE = re.compile(r"(\{\{[^}]+\}\}|\bTODO\b|\bTBD\b|\blorem ipsum\b)", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_plugin_i18n",
        "description": "Audit one plugin manifest for EN/ZH field parity and bilingual intent_tags.",
        "inputSchema": {
            "type": "object",
            "required": ["manifest"],
            "properties": {
                "manifest": {"type": "object"},
                "min_zh_tags": {"type": "integer"},
                "min_en_tags": {"type": "integer"},
            },
        },
    },
    {
        "name": "scan_catalog_i18n_gaps",
        "description": "Roll up EN/ZH localization completeness per category across a plugin catalog.",
        "inputSchema": {
            "type": "object",
            "required": ["entries"],
            "properties": {
                "entries": {"type": "array"},
                "min_zh_tags": {"type": "integer"},
                "min_en_tags": {"type": "integer"},
            },
        },
    },
    {
        "name": "check_glossary_consistency",
        "description": "Verify EN terms in manifests match preferred ZH translations from a glossary.",
        "inputSchema": {
            "type": "object",
            "required": ["entries", "glossary"],
            "properties": {
                "entries": {"type": "array"},
                "glossary": {"type": "object"},
            },
        },
    },
    {
        "name": "detect_untranslated_fields",
        "description": "Detect ASCII-only ZH fields, CJK characters inside EN fields, and placeholders.",
        "inputSchema": {
            "type": "object",
            "required": ["entries"],
            "properties": {
                "entries": {"type": "array"},
            },
        },
    },
    {
        "name": "render_i18n_gap_report",
        "description": "Render a Markdown localization completeness and glossary consistency report.",
        "inputSchema": {
            "type": "object",
            "required": ["entries"],
            "properties": {
                "entries": {"type": "array"},
                "glossary": {"type": "object"},
                "title": {"type": "string"},
            },
        },
    },
]


def _audit_one(manifest: dict[str, Any], min_zh_tags: int = 2, min_en_tags: int = 2) -> dict[str, Any]:
    if not isinstance(manifest, dict):
        raise ValueError("Each manifest must be an object.")
    slug = str(manifest.get("slug") or manifest.get("id") or "unknown").strip()
    category = str(manifest.get("category") or "general").strip()
    name_en = str(manifest.get("name_en") or "").strip()
    name_zh = str(manifest.get("name_zh") or "").strip()
    sum_en = str(manifest.get("summary_en") or "").strip()
    sum_zh = str(manifest.get("summary_zh") or "").strip()
    tags = [str(t).strip() for t in (manifest.get("intent_tags") or []) if str(t).strip()]
    zh_tags = [t for t in tags if _CJK_RE.search(t)]
    en_tags = [t for t in tags if not _CJK_RE.search(t) and _LATIN_RE.search(t)]

    checks = {
        "has_name_en": bool(name_en),
        "has_name_zh": bool(name_zh and _CJK_RE.search(name_zh)),
        "has_summary_en": len(sum_en) >= 12,
        "has_summary_zh": len(sum_zh) >= 8 and bool(_CJK_RE.search(sum_zh)),
        "enough_zh_tags": len(zh_tags) >= min_zh_tags,
        "enough_en_tags": len(en_tags) >= min_en_tags,
    }
    passed = sum(1 for ok in checks.values() if ok)
    score = round(100.0 * passed / len(checks), 1)
    gaps = [k for k, ok in checks.items() if not ok]
    return {
        "slug": slug,
        "category": category,
        "score_pct": score,
        "complete": len(gaps) == 0,
        "gaps": gaps,
        "zh_tag_count": len(zh_tags),
        "en_tag_count": len(en_tags),
    }


def _tool_audit_plugin_i18n(args: dict[str, Any]) -> dict[str, Any]:
    if "manifest" not in args:
        raise ValueError("Missing required argument: 'manifest'.")
    return _audit_one(
        args["manifest"],
        min_zh_tags=max(1, int(args.get("min_zh_tags", 2))),
        min_en_tags=max(1, int(args.get("min_en_tags", 2))),
    )


def _tool_scan_catalog_i18n_gaps(args: dict[str, Any]) -> dict[str, Any]:
    entries = args.get("entries")
    if not isinstance(entries, list):
        raise ValueError("'entries' must be a list.")
    min_zh = max(1, int(args.get("min_zh_tags", 2)))
    min_en = max(1, int(args.get("min_en_tags", 2)))

    results = [_audit_one(e, min_zh, min_en) for e in entries]
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for rec in results:
        by_cat.setdefault(rec["category"], []).append(rec)

    categories: list[dict[str, Any]] = []
    for cat, recs in sorted(by_cat.items()):
        avg = round(sum(r["score_pct"] for r in recs) / len(recs), 1)
        categories.append(
            {
                "category": cat,
                "plugin_count": len(recs),
                "complete_count": sum(1 for r in recs if r["complete"]),
                "avg_score_pct": avg,
            }
        )
    categories.sort(key=lambda c: (c["avg_score_pct"], c["category"]))
    overall_avg = round(sum(r["score_pct"] for r in results) / max(1, len(results)), 1)
    return {
        "entries": results,
        "categories": categories,
        "summary": {
            "total_plugins": len(results),
            "complete_count": sum(1 for r in results if r["complete"]),
            "incomplete_count": sum(1 for r in results if not r["complete"]),
            "overall_avg_score_pct": overall_avg,
        },
    }


def _tool_check_glossary_consistency(args: dict[str, Any]) -> dict[str, Any]:
    entries = args.get("entries")
    glossary = args.get("glossary")
    if not isinstance(entries, list) or not isinstance(glossary, dict):
        raise ValueError("'entries' must be a list and 'glossary' must be an object.")
    violations: list[dict[str, str]] = []
    checked_hits = 0

    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Each entry must be an object.")
        slug = str(entry.get("slug") or entry.get("id") or "unknown").strip()
        en_text = f"{entry.get('name_en', '')} {entry.get('summary_en', '')}".lower()
        zh_text = f"{entry.get('name_zh', '')} {entry.get('summary_zh', '')}"
        for en_term, expected_zh in glossary.items():
            term_clean = str(en_term).strip().lower()
            zh_clean = str(expected_zh).strip()
            if not term_clean or not zh_clean:
                continue
            if re.search(r"\b" + re.escape(term_clean) + r"\b", en_text):
                checked_hits += 1
                if zh_clean not in zh_text:
                    violations.append(
                        {"slug": slug, "en_term": term_clean, "expected_zh": zh_clean}
                    )

    return {
        "violations": violations,
        "summary": {
            "entries_scanned": len(entries),
            "glossary_terms_matched": checked_hits,
            "violation_count": len(violations),
            "consistent": len(violations) == 0,
        },
    }


def _tool_detect_untranslated_fields(args: dict[str, Any]) -> dict[str, Any]:
    entries = args.get("entries")
    if not isinstance(entries, list):
        raise ValueError("'entries' must be a list.")
    findings: list[dict[str, str]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Each entry must be an object.")
        slug = str(entry.get("slug") or entry.get("id") or "unknown").strip()
        for field in ("name_zh", "summary_zh"):
            val = str(entry.get(field) or "").strip()
            if val and not _CJK_RE.search(val):
                findings.append({"slug": slug, "field": field, "issue": "zh_field_missing_cjk"})
            if _PLACEHOLDER_RE.search(val):
                findings.append({"slug": slug, "field": field, "issue": "placeholder_token"})
        for field in ("name_en", "summary_en"):
            val = str(entry.get(field) or "").strip()
            if val and _CJK_RE.search(val):
                findings.append({"slug": slug, "field": field, "issue": "en_field_contains_cjk"})
            if _PLACEHOLDER_RE.search(val):
                findings.append({"slug": slug, "field": field, "issue": "placeholder_token"})

    return {
        "findings": findings,
        "summary": {
            "entries_scanned": len(entries),
            "finding_count": len(findings),
            "clean": len(findings) == 0,
        },
    }


def _tool_render_i18n_gap_report(args: dict[str, Any]) -> dict[str, Any]:
    scan = _tool_scan_catalog_i18n_gaps({"entries": args.get("entries")})
    untrans = _tool_detect_untranslated_fields({"entries": args.get("entries")})
    title = str(args.get("title") or "Catalog EN/ZH Localization Audit").strip()
    sm = scan["summary"]
    lines = [
        f"# {title}",
        "",
        f"- Plugins: **{sm['total_plugins']}** | Complete: **{sm['complete_count']}** | Avg Score: **{sm['overall_avg_score_pct']}%**",
        f"- Untranslated / placeholder findings: **{untrans['summary']['finding_count']}**",
        "",
        "## Category Completeness",
        "",
    ]
    for cat in scan["categories"]:
        lines.append(
            f"- **{cat['category']}**: `{cat['avg_score_pct']}%` ({cat['complete_count']}/{cat['plugin_count']} complete)"
        )
    if args.get("glossary"):
        gl = _tool_check_glossary_consistency({"entries": args.get("entries"), "glossary": args["glossary"]})
        lines.extend(
            [
                "",
                "## Glossary Consistency",
                "",
                f"- Violations: **{gl['summary']['violation_count']}** / {gl['summary']['glossary_terms_matched']} matches",
            ]
        )
    return {"markdown": "\n".join(lines) + "\n", "summary": sm}


_DISPATCH = {
    "audit_plugin_i18n": _tool_audit_plugin_i18n,
    "scan_catalog_i18n_gaps": _tool_scan_catalog_i18n_gaps,
    "check_glossary_consistency": _tool_check_glossary_consistency,
    "detect_untranslated_fields": _tool_detect_untranslated_fields,
    "render_i18n_gap_report": _tool_render_i18n_gap_report,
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
    parser = argparse.ArgumentParser(prog="catalog-i18n-gap")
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
