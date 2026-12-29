"""Pure-stdlib bilingual EN/ZH release-note parity checker and formatter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-release-note-i18n"

_HEADING_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*$")
_BULLET_RE = re.compile(r"^\s*[-*]\s+(.+?)\s*$")
_VER_RE = re.compile(r"\bv?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?\b")
_BREAKING_RE = re.compile(r"\bbreaking\b|破坏性|不兼容", re.IGNORECASE)
_SECURITY_RE = re.compile(r"\b(security|vulnerability|vuln|cve-\d{4}-\d+)\b|安全|漏洞", re.IGNORECASE)

_DEFAULT_GLOSSARY: dict[str, str] = {
    "plugin": "插件",
    "manifest": "清单",
    "schema": "契约",
    "timeout": "超时",
    "rollback": "回滚",
    "rate limit": "限流",
    "breaking change": "破坏性变更",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_release_note_sections",
        "description": "Parse headings, bullets, SemVer version tokens, and breaking/security markers from Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "check_bilingual_parity",
        "description": "Compare EN and ZH release notes for section, bullet, version-token, and marker parity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "en_markdown": {"type": "string"},
                "zh_markdown": {"type": "string"},
            },
            "required": ["en_markdown", "zh_markdown"],
        },
    },
    {
        "name": "check_glossary_drift",
        "description": "Verify approved EN->ZH glossary terminology in translated release notes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "en_markdown": {"type": "string"},
                "zh_markdown": {"type": "string"},
                "glossary": {"type": "object"},
            },
            "required": ["en_markdown", "zh_markdown"],
        },
    },
    {
        "name": "score_translation_parity",
        "description": "Compute weighted 0-100 bilingual parity score and grade (A-F).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "en_markdown": {"type": "string"},
                "zh_markdown": {"type": "string"},
                "glossary": {"type": "object"},
            },
            "required": ["en_markdown", "zh_markdown"],
        },
    },
    {
        "name": "render_side_by_side_notes",
        "description": "Format EN and ZH release notes as aligned Markdown table or stacked bilingual notes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "en_markdown": {"type": "string"},
                "zh_markdown": {"type": "string"},
                "style": {"type": "string", "enum": ["table", "stacked"]},
            },
            "required": ["en_markdown", "zh_markdown"],
        },
    },
]


def parse_release_note_sections(markdown: str) -> dict[str, Any]:
    """Parse release-note Markdown into structured sections and metadata tokens."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    sections: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for line in markdown.splitlines():
        hm = _HEADING_RE.match(line.strip())
        if hm:
            cur = {"level": len(hm.group(1)), "title": hm.group(2).strip(), "bullets": []}
            sections.append(cur)
            continue
        bm = _BULLET_RE.match(line)
        if bm:
            if cur is None:
                cur = {"level": 2, "title": "General", "bullets": []}
                sections.append(cur)
            cur["bullets"].append(bm.group(1).strip())

    versions = sorted({m.group(0).lstrip("v") for m in _VER_RE.finditer(markdown)})
    breaking_count = sum(1 for ln in markdown.splitlines() if _BREAKING_RE.search(ln))
    security_count = sum(1 for ln in markdown.splitlines() if _SECURITY_RE.search(ln))
    total_bullets = sum(len(s["bullets"]) for s in sections)
    return {
        "section_count": len(sections),
        "total_bullets": total_bullets,
        "versions": versions,
        "breaking_count": breaking_count,
        "security_count": security_count,
        "sections": sections,
    }


def check_bilingual_parity(en_markdown: str, zh_markdown: str) -> dict[str, Any]:
    """Verify structural, version-token, and marker parity between EN and ZH notes."""
    en = parse_release_note_sections(en_markdown)
    zh = parse_release_note_sections(zh_markdown)
    issues: list[dict[str, str]] = []

    if en["section_count"] != zh["section_count"]:
        issues.append({
            "kind": "section_count_mismatch",
            "detail": f"EN has {en['section_count']} sections, ZH has {zh['section_count']}",
        })
    else:
        for idx, (es, zs) in enumerate(zip(en["sections"], zh["sections"]), start=1):
            if len(es["bullets"]) != len(zs["bullets"]):
                issues.append({
                    "kind": "bullet_count_mismatch",
                    "detail": f"Section #{idx} ('{es['title']}' / '{zs['title']}'): EN={len(es['bullets'])}, ZH={len(zs['bullets'])}",
                })

    missing_in_zh = sorted(set(en["versions"]) - set(zh["versions"]))
    missing_in_en = sorted(set(zh["versions"]) - set(en["versions"]))
    if missing_in_zh:
        issues.append({"kind": "version_missing_in_zh", "detail": f"Missing in ZH: {', '.join(missing_in_zh)}"})
    if missing_in_en:
        issues.append({"kind": "version_missing_in_en", "detail": f"Missing in EN: {', '.join(missing_in_en)}"})
    if en["breaking_count"] != zh["breaking_count"]:
        issues.append({
            "kind": "breaking_marker_mismatch",
            "detail": f"Breaking markers EN={en['breaking_count']}, ZH={zh['breaking_count']}",
        })
    if en["security_count"] != zh["security_count"]:
        issues.append({
            "kind": "security_marker_mismatch",
            "detail": f"Security markers EN={en['security_count']}, ZH={zh['security_count']}",
        })

    return {
        "parity_ok": len(issues) == 0,
        "issue_count": len(issues),
        "issues": issues,
        "en_summary": {"sections": en["section_count"], "bullets": en["total_bullets"], "versions": en["versions"]},
        "zh_summary": {"sections": zh["section_count"], "bullets": zh["total_bullets"], "versions": zh["versions"]},
    }


def check_glossary_drift(
    en_markdown: str,
    zh_markdown: str,
    glossary: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Check approved EN->ZH glossary mappings inside ZH release notes."""
    if not isinstance(en_markdown, str) or not isinstance(zh_markdown, str):
        raise ValueError("en_markdown and zh_markdown must be strings")
    table = dict(_DEFAULT_GLOSSARY)
    if glossary is not None:
        if not isinstance(glossary, dict):
            raise ValueError("glossary must be an object mapping EN term to ZH term")
        for k, v in glossary.items():
            table[str(k).strip().lower()] = str(v).strip()

    en_low = en_markdown.lower()
    matched_terms: list[dict[str, str]] = []
    drifted: list[dict[str, str]] = []
    for en_term, zh_term in sorted(table.items()):
        if not en_term or en_term not in en_low:
            continue
        if zh_term in zh_markdown:
            matched_terms.append({"en": en_term, "zh": zh_term})
        else:
            drifted.append({"en": en_term, "expected_zh": zh_term})

    return {
        "consistent": len(drifted) == 0,
        "checked_terms": len(matched_terms) + len(drifted),
        "matched": matched_terms,
        "drifted": drifted,
    }


def score_translation_parity(
    en_markdown: str,
    zh_markdown: str,
    glossary: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Compute weighted 0-100 bilingual parity score and grade."""
    parity = check_bilingual_parity(en_markdown, zh_markdown)
    gloss = check_glossary_drift(en_markdown, zh_markdown, glossary=glossary)

    score = 100
    for issue in parity["issues"]:
        if issue["kind"] in ("section_count_mismatch", "version_missing_in_zh", "version_missing_in_en"):
            score -= 20
        elif issue["kind"] in ("breaking_marker_mismatch", "security_marker_mismatch"):
            score -= 15
        else:
            score -= 10
    score -= len(gloss["drifted"]) * 5
    score = max(0, min(100, score))

    if score >= 90:
        grade = "A"
    elif score >= 80:
        grade = "B"
    elif score >= 70:
        grade = "C"
    elif score >= 60:
        grade = "D"
    else:
        grade = "F"

    return {
        "score": score,
        "grade": grade,
        "parity_ok": parity["parity_ok"] and gloss["consistent"],
        "parity": parity,
        "glossary": gloss,
    }


def render_side_by_side_notes(
    en_markdown: str,
    zh_markdown: str,
    style: str = "table",
) -> dict[str, Any]:
    """Align EN and ZH release notes into publishable bilingual Markdown."""
    if style not in ("table", "stacked"):
        raise ValueError("style must be 'table' or 'stacked'")
    en = parse_release_note_sections(en_markdown)
    zh = parse_release_note_sections(zh_markdown)
    sec_max = max(len(en["sections"]), len(zh["sections"]))
    lines: list[str] = []

    for i in range(sec_max):
        es = en["sections"][i] if i < len(en["sections"]) else {"title": "-", "bullets": []}
        zs = zh["sections"][i] if i < len(zh["sections"]) else {"title": "-", "bullets": []}
        lines.append(f"## {es['title']} / {zs['title']}")
        lines.append("")
        b_max = max(len(es["bullets"]), len(zs["bullets"]))
        if style == "table":
            lines.append("| English | 中文 |")
            lines.append("| --- | --- |")
            for j in range(b_max):
                eb = (es["bullets"][j] if j < len(es["bullets"]) else "_(missing)_").replace("|", "\\|")
                zb = (zs["bullets"][j] if j < len(zs["bullets"]) else "_(缺失)_").replace("|", "\\|")
                lines.append(f"| {eb} | {zb} |")
        else:
            for j in range(b_max):
                eb = es["bullets"][j] if j < len(es["bullets"]) else "_(missing)_"
                zb = zs["bullets"][j] if j < len(zs["bullets"]) else "_(缺失)_"
                lines.append(f"- **EN**: {eb}")
                lines.append(f"  **ZH**: {zb}")
        lines.append("")

    return {
        "style": style,
        "aligned_sections": sec_max,
        "markdown": "\n".join(lines).strip(),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_release_note_sections":
            res = parse_release_note_sections(args["markdown"])
        elif tool_name == "check_bilingual_parity":
            res = check_bilingual_parity(args["en_markdown"], args["zh_markdown"])
        elif tool_name == "check_glossary_drift":
            res = check_glossary_drift(args["en_markdown"], args["zh_markdown"], glossary=args.get("glossary"))
        elif tool_name == "score_translation_parity":
            res = score_translation_parity(args["en_markdown"], args["zh_markdown"], glossary=args.get("glossary"))
        elif tool_name == "render_side_by_side_notes":
            res = render_side_by_side_notes(
                args["en_markdown"],
                args["zh_markdown"],
                style=str(args.get("style", "table")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Bilingual EN/ZH release-note parity checker")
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
