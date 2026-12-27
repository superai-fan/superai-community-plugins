"""Pure-stdlib multi-plugin manifest EN/ZH localization and glossary auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-manifest-i18n-lint"

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

_DEFAULT_GLOSSARY: dict[str, str] = {
    "manifest": "清单",
    "plugin": "插件",
    "offline": "离线",
    "validator": "校验",
    "auditor": "审计",
    "schema": "契约",
    "changelog": "日志",
    "license": "许可",
    "permissions": "权限",
}

_BRAND_CANONICAL: dict[str, str] = {
    "superai": "SuperAI",
    "mcp": "MCP",
    "dsh": "DSH",
    "semver": "SemVer",
    "json": "JSON",
    "yaml": "YAML",
    "toml": "TOML",
    "sql": "SQL",
    "svg": "SVG",
    "ast": "AST",
    "spdx": "SPDX",
    "rbac": "RBAC",
    "jwt": "JWT",
    "cli": "CLI",
    "api": "API",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_manifest_i18n",
        "description": "Audit one manifest's EN/ZH fields for completeness, ratios, glossary, and brand casing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object"},
                "glossary": {"type": "object"},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "check_glossary_consistency",
        "description": "Verify EN->ZH glossary terminology consistency in a manifest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object"},
                "glossary": {"type": "object"},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "check_brand_casing",
        "description": "Scan text for inconsistent casing of brand names and technical acronyms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "batch_audit_manifests_i18n",
        "description": "Batch-audit a list of manifests and aggregate localization QA statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifests": {"type": "array", "items": {"type": "object"}},
                "glossary": {"type": "object"},
            },
            "required": ["manifests"],
        },
    },
    {
        "name": "export_translation_qa_sheet",
        "description": "Render a Markdown translation QA review table across manifests.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifests": {"type": "array", "items": {"type": "object"}},
                "glossary": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["manifests"],
        },
    },
]


def check_brand_casing(text: str) -> dict[str, Any]:
    """Detect brand and technical acronym casing mismatches."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    mismatches: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for token in re.findall(r"\b[A-Za-z][A-Za-z0-9]*\b", text):
        low = token.lower()
        canonical = _BRAND_CANONICAL.get(low)
        if canonical and token != canonical and (token, canonical) not in seen:
            seen.add((token, canonical))
            mismatches.append({"found": token, "expected": canonical})
    return {
        "consistent": len(mismatches) == 0,
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
    }


def check_glossary_consistency(
    manifest: dict[str, Any],
    glossary: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Verify EN->ZH glossary terminology consistency in a manifest."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    table = dict(_DEFAULT_GLOSSARY)
    if glossary is not None:
        if not isinstance(glossary, dict):
            raise ValueError("glossary must be an object mapping EN term to ZH term")
        for k, v in glossary.items():
            table[str(k).strip().lower()] = str(v).strip()

    en_blob = f"{manifest.get('name_en', '')} {manifest.get('summary_en', '')}".lower()
    zh_blob = f"{manifest.get('name_zh', '')} {manifest.get('summary_zh', '')}"
    matched: list[dict[str, str]] = []
    drifted: list[dict[str, str]] = []

    for en_term, zh_term in sorted(table.items()):
        if not en_term or en_term not in en_blob:
            continue
        if zh_term in zh_blob:
            matched.append({"en": en_term, "zh": zh_term})
        else:
            drifted.append({"en": en_term, "expected_zh": zh_term})

    return {
        "consistent": len(drifted) == 0,
        "checked_count": len(matched) + len(drifted),
        "matched": matched,
        "drifted": drifted,
    }


def audit_manifest_i18n(
    manifest: dict[str, Any],
    glossary: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run full EN/ZH localization audit on one plugin manifest."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    pid = str(manifest.get("id") or manifest.get("slug") or "unknown")
    issues: list[dict[str, str]] = []

    name_en = str(manifest.get("name_en", "")).strip()
    name_zh = str(manifest.get("name_zh", "")).strip()
    sum_en = str(manifest.get("summary_en", "")).strip()
    sum_zh = str(manifest.get("summary_zh", "")).strip()

    if not name_en:
        issues.append({"field": "name_en", "kind": "missing", "detail": "Missing English display name"})
    if not name_zh:
        issues.append({"field": "name_zh", "kind": "missing", "detail": "Missing Chinese display name"})
    elif not _CJK_RE.search(name_zh):
        issues.append({"field": "name_zh", "kind": "untranslated", "detail": "name_zh contains no Chinese characters"})

    if not sum_en:
        issues.append({"field": "summary_en", "kind": "missing", "detail": "Missing English summary"})
    if not sum_zh:
        issues.append({"field": "summary_zh", "kind": "missing", "detail": "Missing Chinese summary"})
    elif not _CJK_RE.search(sum_zh):
        issues.append({"field": "summary_zh", "kind": "untranslated", "detail": "summary_zh contains no Chinese characters"})

    if sum_en and sum_zh:
        ratio = len(sum_zh) / len(sum_en)
        if not (0.18 <= ratio <= 1.30):
            issues.append({
                "field": "summary_zh",
                "kind": "length_ratio",
                "detail": f"ZH/EN summary ratio {ratio:.2f} outside [0.18, 1.30]",
            })

    tags = [str(t).strip() for t in (manifest.get("intent_tags") or []) if str(t).strip()]
    has_zh_tag = any(_CJK_RE.search(t) for t in tags)
    has_en_tag = any(not _CJK_RE.search(t) for t in tags)
    if tags and not (has_zh_tag and has_en_tag):
        issues.append({"field": "intent_tags", "kind": "monolingual", "detail": "intent_tags should include both EN and ZH terms"})

    casing = check_brand_casing(" ".join([name_en, name_zh, sum_en, sum_zh]))
    for mm in casing["mismatches"]:
        issues.append({
            "field": "copy",
            "kind": "brand_casing",
            "detail": f"Use '{mm['expected']}' instead of '{mm['found']}'",
        })

    gloss = check_glossary_consistency(manifest, glossary=glossary)
    for dr in gloss["drifted"]:
        issues.append({
            "field": "summary_zh",
            "kind": "glossary_drift",
            "detail": f"EN term '{dr['en']}' expects ZH '{dr['expected_zh']}'",
        })

    return {
        "plugin_id": pid,
        "valid": len(issues) == 0,
        "issue_count": len(issues),
        "issues": issues,
    }


def batch_audit_manifests_i18n(
    manifests: list[dict[str, Any]],
    glossary: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Batch-audit manifests for EN/ZH localization quality."""
    if not isinstance(manifests, list):
        raise ValueError("manifests must be a list of manifest dicts")
    reports = [audit_manifest_i18n(m, glossary=glossary) for m in manifests]
    passed = sum(1 for r in reports if r["valid"])
    by_kind: dict[str, int] = {}
    for r in reports:
        for iss in r["issues"]:
            k = iss["kind"]
            by_kind[k] = by_kind.get(k, 0) + 1
    return {
        "total": len(reports),
        "passed": passed,
        "failed": len(reports) - passed,
        "issue_breakdown": dict(sorted(by_kind.items())),
        "reports": reports,
    }


def export_translation_qa_sheet(
    manifests: list[dict[str, Any]],
    glossary: dict[str, str] | None = None,
    title: str = "Manifest Translation QA Sheet",
) -> dict[str, Any]:
    """Render a Markdown translation QA review table."""
    batch = batch_audit_manifests_i18n(manifests, glossary=glossary)
    lines = [
        f"# {title}",
        "",
        f"- Total: {batch['total']} | Passed: {batch['passed']} | Needs Review: {batch['failed']}",
        "",
        "| Plugin | Field | Kind | Detail |",
        "| --- | --- | --- | --- |",
    ]
    row_count = 0
    for rep in batch["reports"]:
        for iss in rep["issues"]:
            row_count += 1
            detail = iss["detail"].replace("|", "\\|")
            lines.append(f"| `{rep['plugin_id']}` | `{iss['field']}` | `{iss['kind']}` | {detail} |")
    if row_count == 0:
        lines.append("| _all_ | - | `pass` | No localization issues detected. |")

    return {
        "title": title,
        "row_count": row_count,
        "passed": batch["passed"],
        "failed": batch["failed"],
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_manifest_i18n":
            res = audit_manifest_i18n(args["manifest"], glossary=args.get("glossary"))
        elif tool_name == "check_glossary_consistency":
            res = check_glossary_consistency(args["manifest"], glossary=args.get("glossary"))
        elif tool_name == "check_brand_casing":
            res = check_brand_casing(args["text"])
        elif tool_name == "batch_audit_manifests_i18n":
            res = batch_audit_manifests_i18n(args["manifests"], glossary=args.get("glossary"))
        elif tool_name == "export_translation_qa_sheet":
            res = export_translation_qa_sheet(
                args["manifests"],
                glossary=args.get("glossary"),
                title=str(args.get("title", "Manifest Translation QA Sheet")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Manifest EN/ZH localization linter")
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
