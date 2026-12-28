"""Bilingual Glossary & Terminology Auditor (中英文术语表一致性校验器).

Pure Python 3.12 standard-library plugin providing:
- Controlled EN/ZH glossary auditing for deprecated terms, variants, and casing
- First-use acronym expansion verification with standard allowlist
- Non-destructive preferred-term replacement suggestions and preview
- Glossary integrity auditing and bilingual Markdown index rendering
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-glossary-term-lint"

_DEFAULT_ACRONYM_ALLOWLIST = {
    "API", "CLI", "CPU", "CSS", "CSV", "DNS", "DOM", "FAQ", "GPU", "HTML",
    "HTTP", "HTTPS", "ID", "IO", "JSON", "PDF", "RAM", "REST", "SDK", "SQL",
    "SSH", "SSL", "SVG", "TLS", "UI", "URI", "URL", "USD", "CNY", "UTC", "XML", "YAML",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_terminology",
        "description": "Audit EN/ZH text against a controlled glossary for deprecated terms and variants.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "glossary": {"type": "array", "items": {"type": "object"}},
                "check_casing": {"type": "boolean", "default": True},
            },
            "required": ["text", "glossary"],
        },
    },
    {
        "name": "check_acronym_expansion",
        "description": "Check that uppercase acronyms are expanded on first use in text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "allowlist": {"type": "array", "items": {"type": "string"}},
                "known_expansions": {"type": "object"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "suggest_preferred_replacements",
        "description": "Generate replacement suggestions and a normalized preview replacing deprecated terms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "glossary": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["text", "glossary"],
        },
    },
    {
        "name": "build_glossary_index",
        "description": "Validate glossary entries and emit a sorted bilingual Markdown glossary index.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "glossary": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Controlled Bilingual Glossary"},
            },
            "required": ["glossary"],
        },
    },
]


def _term_pattern(term: str) -> str:
    is_ascii = all(ord(c) < 128 for c in term)
    return (r"\b" + re.escape(term) + r"\b") if is_ascii else re.escape(term)


def _strip_code_fences(text: str) -> list[tuple[int, str]]:
    lines: list[tuple[int, str]] = []
    in_fence = False
    for idx, line in enumerate(text.splitlines(), start=1):
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        lines.append((idx, re.sub(r"`[^`]+`", " ", line)))
    return lines


def audit_terminology(
    text: str,
    glossary: list[dict[str, Any]],
    check_casing: bool = True,
) -> dict[str, Any]:
    """Audit EN/ZH document text against a controlled glossary."""
    if not isinstance(text, str) or not isinstance(glossary, list):
        raise ValueError("text must be a string and glossary must be a list")

    prose_lines = _strip_code_fences(text)
    findings: list[dict[str, Any]] = []
    term_usage: dict[str, int] = defaultdict(int)
    deprecated_hits = 0
    casing_hits = 0
    inconsistent_groups: list[dict[str, Any]] = []

    for entry in glossary:
        en = str(entry.get("en", "")).strip()
        zh = str(entry.get("zh", "")).strip()
        preferred = en or zh
        if not preferred:
            continue

        deprecated_list = [str(d).strip() for d in (entry.get("deprecated") or []) if str(d).strip()]
        seen_variants: dict[str, int] = defaultdict(int)

        canonicals = (en,) if (en and zh and en.lower() == zh.lower()) else tuple(c for c in (en, zh) if c)
        for canonical in canonicals:
            is_ascii = all(ord(c) < 128 for c in canonical)
            pat = _term_pattern(canonical)
            for line_no, line in prose_lines:
                for m in re.finditer(pat, line, flags=re.IGNORECASE if is_ascii else 0):
                    matched_txt = m.group(0)
                    term_usage[canonical] += 1
                    seen_variants[canonical] += 1
                    if check_casing and is_ascii and matched_txt != canonical and matched_txt.lower() == canonical.lower():
                        # Allow sentence-start capitalization when canonical is lowercase
                        is_sent_start = m.start() == 0 or bool(re.search(r"[.!?]\s*$", line[: m.start()]))
                        if not (is_sent_start and matched_txt == canonical.capitalize()):
                            casing_hits += 1
                            findings.append(
                                {
                                    "severity": "info",
                                    "code": "CASING_MISMATCH",
                                    "line": line_no,
                                    "found": matched_txt,
                                    "preferred": canonical,
                                    "message": f"Use exact casing '{canonical}' instead of '{matched_txt}'.",
                                }
                            )

        for dep in deprecated_list:
            is_ascii = all(ord(c) < 128 for c in dep)
            repl = zh if (not is_ascii and zh) else preferred
            pat = _term_pattern(dep)
            for line_no, line in prose_lines:
                for m in re.finditer(pat, line, flags=re.IGNORECASE if is_ascii else 0):
                    deprecated_hits += 1
                    seen_variants[dep] += 1
                    findings.append(
                        {
                            "severity": "warning",
                            "code": "DEPRECATED_TERM",
                            "line": line_no,
                            "found": m.group(0),
                            "preferred": repl,
                            "message": f"Deprecated term '{m.group(0)}'; use '{repl}'.",
                        }
                    )

        if len([k for k in seen_variants if k in deprecated_list]) > 0 and any(k in (en, zh) for k in seen_variants):
            inconsistent_groups.append({"preferred": preferred, "variants_seen": dict(seen_variants)})

    penalty = deprecated_hits * 8 + casing_hits * 2 + len(inconsistent_groups) * 6
    score = max(0, 100 - penalty)

    return {
        "consistent": deprecated_hits == 0 and len(inconsistent_groups) == 0,
        "score": score,
        "deprecated_count": deprecated_hits,
        "casing_count": casing_hits,
        "inconsistent_groups": inconsistent_groups,
        "term_usage": dict(term_usage),
        "finding_count": len(findings),
        "findings": findings,
    }


def check_acronym_expansion(
    text: str,
    allowlist: list[str] | None = None,
    known_expansions: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Verify uppercase acronyms are expanded on first use."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    allowed = {a.upper() for a in (allowlist if allowlist is not None else _DEFAULT_ACRONYM_ALLOWLIST)}
    known = {k.upper(): str(v) for k, v in (known_expansions or {}).items()}
    prose = "\n".join(line for _, line in _strip_code_fences(text))

    expanded: dict[str, str] = {}
    unexpanded: list[dict[str, Any]] = []
    seen_unexpanded: set[str] = set()

    # Detect patterns like "Service Level Agreement (SLA)" or "SLA (Service Level Agreement)"
    for m in re.finditer(r"([A-Za-z\u4e00-\u9fff][A-Za-z0-9\s\u4e00-\u9fff-]{2,60})\s*[（(]([A-Z]{2,6})[)）]", prose):
        expanded[m.group(2)] = m.group(1).strip()
    for m in re.finditer(r"\b([A-Z]{2,6})\s*[（(]([A-Za-z\u4e00-\u9fff][A-Za-z0-9\s\u4e00-\u9fff-]{2,60})[)）]", prose):
        expanded[m.group(1)] = m.group(2).strip()

    for line_no, line in _strip_code_fences(text):
        for m in re.finditer(r"\b([A-Z]{2,6})\b", line):
            acr = m.group(1)
            if acr in allowed or acr in expanded or acr in seen_unexpanded:
                continue
            seen_unexpanded.add(acr)
            unexpanded.append(
                {
                    "acronym": acr,
                    "first_line": line_no,
                    "suggested_expansion": known.get(acr, ""),
                }
            )

    return {
        "valid": len(unexpanded) == 0,
        "expanded_count": len(expanded),
        "unexpanded_count": len(unexpanded),
        "expanded": expanded,
        "unexpanded": unexpanded,
    }


def suggest_preferred_replacements(
    text: str,
    glossary: list[dict[str, Any]],
) -> dict[str, Any]:
    """Produce line-level replacement suggestions and a normalized preview."""
    if not isinstance(text, str) or not isinstance(glossary, list):
        raise ValueError("text must be a string and glossary must be a list")

    rules: list[tuple[str, str, bool]] = []
    for entry in glossary:
        en = str(entry.get("en", "")).strip()
        zh = str(entry.get("zh", "")).strip()
        for dep in entry.get("deprecated") or []:
            d = str(dep).strip()
            if not d:
                continue
            is_ascii = all(ord(c) < 128 for c in d)
            target = zh if (not is_ascii and zh) else (en or zh)
            if target and target.lower() != d.lower():
                rules.append((d, target, is_ascii))

    rules.sort(key=lambda r: len(r[0]), reverse=True)
    suggestions: list[dict[str, Any]] = []
    new_lines: list[str] = []
    in_fence = False

    for line_no, line in enumerate(text.splitlines(), start=1):
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            new_lines.append(line)
            continue
        if in_fence:
            new_lines.append(line)
            continue
        updated = line
        for dep, target, is_ascii in rules:
            pat = _term_pattern(dep)
            if re.search(pat, updated, flags=re.IGNORECASE if is_ascii else 0):
                updated_next, n = re.subn(pat, target, updated, flags=re.IGNORECASE if is_ascii else 0)
                if n > 0:
                    suggestions.append({"line": line_no, "from": dep, "to": target, "count": n})
                    updated = updated_next
        new_lines.append(updated)

    return {
        "suggestion_count": len(suggestions),
        "total_replacements": sum(s["count"] for s in suggestions),
        "suggestions": suggestions,
        "normalized_text": "\n".join(new_lines),
    }


def build_glossary_index(
    glossary: list[dict[str, Any]],
    title: str = "Controlled Bilingual Glossary",
) -> dict[str, Any]:
    """Audit glossary integrity and render a sorted bilingual Markdown table."""
    if not isinstance(glossary, list):
        raise ValueError("glossary must be a list")

    issues: list[str] = []
    seen_en: set[str] = set()
    rows: list[dict[str, str]] = []

    for idx, entry in enumerate(glossary, start=1):
        en = str(entry.get("en", "")).strip()
        zh = str(entry.get("zh", "")).strip()
        domain = str(entry.get("domain", "general")).strip()
        deprecated = [str(d).strip() for d in (entry.get("deprecated") or []) if str(d).strip()]
        definition = str(entry.get("definition", "")).strip()

        if not en or not zh:
            issues.append(f"Entry #{idx} is missing required 'en' or 'zh' term.")
        if en:
            ek = en.lower()
            if ek in seen_en:
                issues.append(f"Duplicate English term '{en}'.")
            seen_en.add(ek)
        for d in deprecated:
            if d.lower() in (en.lower(), zh.lower()):
                issues.append(f"Entry '{en or zh}' lists itself as deprecated.")

        rows.append(
            {
                "en": en or "-",
                "zh": zh or "-",
                "domain": domain,
                "deprecated": ", ".join(deprecated) if deprecated else "-",
                "definition": definition.replace("|", "/") if definition else "-",
            }
        )

    rows.sort(key=lambda r: r["en"].lower())
    lines = [
        f"# {title}",
        "",
        "| English | 中文 | Domain | Deprecated Variants | Definition |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        lines.append(f"| **{r['en']}** | {r['zh']} | `{r['domain']}` | {r['deprecated']} | {r['definition']} |")

    return {
        "valid": len(issues) == 0,
        "entry_count": len(rows),
        "issue_count": len(issues),
        "issues": issues,
        "markdown": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "audit_terminology":
        return audit_terminology(
            text=args.get("text", ""),
            glossary=args.get("glossary", []),
            check_casing=bool(args.get("check_casing", True)),
        )
    if name == "check_acronym_expansion":
        return check_acronym_expansion(
            text=args.get("text", ""),
            allowlist=args.get("allowlist"),
            known_expansions=args.get("known_expansions"),
        )
    if name == "suggest_preferred_replacements":
        return suggest_preferred_replacements(text=args.get("text", ""), glossary=args.get("glossary", []))
    if name == "build_glossary_index":
        return build_glossary_index(glossary=args.get("glossary", []), title=args.get("title", "Controlled Bilingual Glossary"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Bilingual Glossary & Terminology Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
