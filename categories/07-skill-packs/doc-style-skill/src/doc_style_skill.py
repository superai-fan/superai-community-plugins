"""Pure-stdlib technical documentation style, readability, and bilingual parity toolkit."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-doc-style-skill"

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_FENCE_RE = re.compile(r"^```([A-Za-z0-9_+-]*)\s*$")
_LINK_RE = re.compile(r"\[[^\]]+\]\([^)]+\)")
_PASSIVE_RE = re.compile(r"\b(?:is|are|was|were|be|been|being)\s+[a-z]+(?:ed|en)\b(?:\s+by\b)?", re.IGNORECASE)
_WEASEL_RE = re.compile(r"\b(simply|obviously|just|easily|basically|actually|clearly|trivial(?:ly)?)\b", re.IGNORECASE)
_ACRONYM_RE = re.compile(r"\b([A-Z]{2,6})\b")

_KNOWN_ACRONYMS = {
    "API", "CLI", "CPU", "CSV", "DNS", "HTTP", "HTTPS", "ID", "JSON", "MD",
    "MIT", "OS", "PR", "RAM", "REST", "SDK", "SQL", "SSH", "TLS", "UI",
    "URL", "UTF", "UTC", "XML", "YAML", "ZH", "EN", "OK", "FAQ", "RFC",
    "HTML", "CSS", "SVG", "PDF", "TOML", "INI", "CI", "CD", "QA", "SLA",
    "SLO", "SLI", "SRE", "MCP", "DSH", "LLM", "TTL", "JWT", "RBAC", "ABAC",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_markdown_structure",
        "description": "Audit heading hierarchy, H1 count, fenced code-block balance, and language tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "audit_prose_style",
        "description": "Audit prose for passive voice, long sentences, weasel words, and undefined acronyms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "max_sentence_words": {"type": "integer"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "check_bilingual_parity",
        "description": "Compare English and Chinese Markdown docs for heading, code-block, and link parity.",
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
        "name": "score_readability",
        "description": "Compute overall documentation readability score (0-100, Grade A-D).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "zh_markdown": {"type": "string"},
                "max_sentence_words": {"type": "integer"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "suggest_doc_edits",
        "description": "Generate prioritized line-level documentation edit suggestions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "max_sentence_words": {"type": "integer"},
            },
            "required": ["markdown"],
        },
    },
]


def _split_code_blocks(markdown: str) -> tuple[list[tuple[int, str]], list[dict[str, Any]], bool]:
    prose_lines: list[tuple[int, str]] = []
    fences: list[dict[str, Any]] = []
    in_fence = False
    for idx, line in enumerate(markdown.splitlines(), start=1):
        match = _FENCE_RE.match(line.strip())
        if match:
            if not in_fence:
                in_fence = True
                fences.append({"line": idx, "lang": match.group(1).strip()})
            else:
                in_fence = False
            continue
        if not in_fence:
            prose_lines.append((idx, line))
    return prose_lines, fences, in_fence


def audit_markdown_structure(markdown: str) -> dict[str, Any]:
    """Audit heading hierarchy, H1 count, and code-block fence hygiene."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    prose_lines, fences, unclosed = _split_code_blocks(markdown)
    issues: list[dict[str, Any]] = []
    headings: list[dict[str, Any]] = []
    prev_level = 0
    h1_count = 0

    for line_no, line in prose_lines:
        hm = _HEADING_RE.match(line)
        if not hm:
            continue
        level = len(hm.group(1))
        text = hm.group(2).strip()
        headings.append({"line": line_no, "level": level, "text": text})
        if level == 1:
            h1_count += 1
        if prev_level and level > prev_level + 1:
            issues.append({
                "line": line_no,
                "rule": "skipped_heading_level",
                "severity": "warning",
                "detail": f"Heading jumped from H{prev_level} to H{level} ('{text}').",
            })
        prev_level = level

    if h1_count > 1:
        issues.append({"line": 0, "rule": "multiple_h1", "severity": "warning", "detail": f"Found {h1_count} H1 headings; prefer a single document title."})
    if unclosed:
        issues.append({"line": fences[-1]["line"] if fences else 0, "rule": "unclosed_code_fence", "severity": "error", "detail": "Fenced code block is missing closing triple backticks."})
    for fence in fences:
        if not fence["lang"]:
            issues.append({"line": fence["line"], "rule": "missing_code_lang", "severity": "warning", "detail": "Add a language tag (e.g., python, bash, json) to the code fence."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    score = max(0, 100 - errors * 25 - warnings * 8)
    return {
        "heading_count": len(headings),
        "h1_count": h1_count,
        "code_block_count": len(fences),
        "unclosed_fence": unclosed,
        "structure_score": score,
        "issues": issues,
    }


def audit_prose_style(markdown: str, max_sentence_words: int = 28) -> dict[str, Any]:
    """Audit prose for passive voice, sentence length, weasel words, and acronyms."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    limit = max(8, int(max_sentence_words))
    prose_lines, _, _ = _split_code_blocks(markdown)
    findings: list[dict[str, Any]] = []
    undefined_acronyms: set[str] = set()
    defined_text = "\n".join(line for _, line in prose_lines)
    sentence_lengths: list[int] = []

    for line_no, raw in prose_lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith(("#", "|", "<!--")):
            continue
        cleaned = re.sub(r"`[^`]*`", "", stripped)
        cleaned = _LINK_RE.sub("", cleaned)

        for pm in _PASSIVE_RE.finditer(cleaned):
            findings.append({"line": line_no, "rule": "passive_voice", "severity": "info", "detail": f"Consider active voice instead of '{pm.group(0)}'."})
        for wm in _WEASEL_RE.finditer(cleaned):
            findings.append({"line": line_no, "rule": "weasel_word", "severity": "warning", "detail": f"Remove filler word '{wm.group(0)}' for clearer guidance."})
        for am in _ACRONYM_RE.finditer(cleaned):
            acr = am.group(1)
            if acr in _KNOWN_ACRONYMS:
                continue
            if f"({acr})" not in defined_text:
                undefined_acronyms.add(acr)

        for sent in re.split(r"[.!?]+", cleaned):
            words = [w for w in sent.split() if re.search(r"[A-Za-z]", w)]
            if not words:
                continue
            sentence_lengths.append(len(words))
            if len(words) > limit:
                findings.append({"line": line_no, "rule": "long_sentence", "severity": "warning", "detail": f"Sentence has {len(words)} words (limit {limit}); consider splitting."})

    for acr in sorted(undefined_acronyms):
        findings.append({"line": 0, "rule": "undefined_acronym", "severity": "info", "detail": f"Define acronym '{acr}' on first use (e.g., Full Name ({acr}))."})

    warnings = sum(1 for f in findings if f["severity"] == "warning")
    infos = sum(1 for f in findings if f["severity"] == "info")
    score = max(0, 100 - warnings * 8 - infos * 3)
    avg_len = round(sum(sentence_lengths) / len(sentence_lengths), 1) if sentence_lengths else 0.0
    return {
        "prose_score": score,
        "sentence_count": len(sentence_lengths),
        "avg_sentence_words": avg_len,
        "undefined_acronyms": sorted(undefined_acronyms),
        "findings": findings,
    }


def check_bilingual_parity(en_markdown: str, zh_markdown: str) -> dict[str, Any]:
    """Compare EN and ZH Markdown docs for heading, code-block, and link parity."""
    en_struct = audit_markdown_structure(en_markdown)
    zh_struct = audit_markdown_structure(zh_markdown)
    en_links = len(_LINK_RE.findall(en_markdown))
    zh_links = len(_LINK_RE.findall(zh_markdown))
    zh_cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", zh_markdown))

    gaps: list[str] = []
    if en_struct["heading_count"] != zh_struct["heading_count"]:
        gaps.append(f"heading_count_mismatch:{en_struct['heading_count']}_vs_{zh_struct['heading_count']}")
    if en_struct["code_block_count"] != zh_struct["code_block_count"]:
        gaps.append(f"code_block_mismatch:{en_struct['code_block_count']}_vs_{zh_struct['code_block_count']}")
    if en_links != zh_links:
        gaps.append(f"link_count_mismatch:{en_links}_vs_{zh_links}")
    if zh_cjk_chars == 0:
        gaps.append("zh_doc_contains_no_cjk_text")

    return {
        "aligned": len(gaps) == 0,
        "en_headings": en_struct["heading_count"],
        "zh_headings": zh_struct["heading_count"],
        "en_code_blocks": en_struct["code_block_count"],
        "zh_code_blocks": zh_struct["code_block_count"],
        "en_links": en_links,
        "zh_links": zh_links,
        "gaps": gaps,
    }


def score_readability(
    markdown: str,
    zh_markdown: str | None = None,
    max_sentence_words: int = 28,
) -> dict[str, Any]:
    """Compute overall readability score (0-100, Grade A-D)."""
    struct = audit_markdown_structure(markdown)
    prose = audit_prose_style(markdown, max_sentence_words=max_sentence_words)
    parity = check_bilingual_parity(markdown, zh_markdown) if zh_markdown is not None else None

    if parity is not None:
        parity_score = 100 if parity["aligned"] else max(40, 100 - len(parity["gaps"]) * 20)
        score = round(struct["structure_score"] * 0.35 + prose["prose_score"] * 0.45 + parity_score * 0.20)
    else:
        score = round(struct["structure_score"] * 0.45 + prose["prose_score"] * 0.55)
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {
        "score": score,
        "grade": grade,
        "structure": struct,
        "prose": prose,
        "bilingual_parity": parity,
    }


def suggest_doc_edits(markdown: str, max_sentence_words: int = 28) -> dict[str, Any]:
    """Produce prioritized line-level edit suggestions."""
    struct = audit_markdown_structure(markdown)
    prose = audit_prose_style(markdown, max_sentence_words=max_sentence_words)
    edits = sorted(struct["issues"] + prose["findings"], key=lambda e: (e["line"] == 0, e["line"], e["rule"]))
    return {
        "edit_count": len(edits),
        "edits": edits,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_markdown_structure":
            result = audit_markdown_structure(payload["markdown"])
        elif name == "audit_prose_style":
            result = audit_prose_style(payload["markdown"], int(payload.get("max_sentence_words", 28)))
        elif name == "check_bilingual_parity":
            result = check_bilingual_parity(payload["en_markdown"], payload["zh_markdown"])
        elif name == "score_readability":
            result = score_readability(
                payload["markdown"],
                payload.get("zh_markdown"),
                int(payload.get("max_sentence_words", 28)),
            )
        elif name == "suggest_doc_edits":
            result = suggest_doc_edits(payload["markdown"], int(payload.get("max_sentence_words", 28)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Technical documentation style and readability skill")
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
