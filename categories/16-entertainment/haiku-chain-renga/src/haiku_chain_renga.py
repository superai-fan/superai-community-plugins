"""Pure-Python Renga linked-verse validator, bilingual acrostic checker, scaffold builder, and anthology exporter."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-haiku-chain-renga"

STOPWORDS = {"a", "an", "the", "of", "in", "on", "at", "to", "and", "or", "by", "is", "it", "for", "with"}
OVERRIDES = {
    "silent": 2, "silence": 2, "water": 2, "quiet": 2, "evening": 2, "autumn": 2,
    "winter": 2, "summer": 2, "spring": 1, "blossom": 2, "shadow": 2, "maple": 2,
    "lantern": 2, "moon": 1, "snow": 1, "fire": 1, "world": 1, "smile": 1,
}
SMALL_KANA = set("ゃゅょぁぃぅぇぉャュョァィゥェォ")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_renga_chain",
        "description": "Validate alternating 5-7-5 / 7-7 Renga stanzas for meter, author alternation, and duplicate keywords.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stanzas": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {author, lines: [...]} stanzas.",
                },
                "tolerance": {"type": "integer", "description": "Syllable/mora tolerance per line (default 0)."},
            },
            "required": ["stanzas"],
        },
    },
    {
        "name": "check_acrostic_poem",
        "description": "Verify whether each line's leading letter or CJK char spells the target acrostic phrase.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Target word/phrase to spell vertically."},
                "lines": {"type": "array", "items": {"type": "string"}, "description": "Poem lines."},
            },
            "required": ["target", "lines"],
        },
    },
    {
        "name": "scaffold_acrostic_prompts",
        "description": "Generate drafting slots for an acrostic poem spelling a target word or CJK phrase.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string"},
                "theme": {"type": "string", "description": "Optional theme keyword."},
            },
            "required": ["target"],
        },
    },
    {
        "name": "export_anthology_html",
        "description": "Export a collaborative linked-verse chain as Markdown and standalone zero-CDN HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "stanzas": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["title", "stanzas"],
        },
    },
]


def _word_syllables(word: str) -> int:
    clean = re.sub(r"[^a-z]", "", word.lower())
    if not clean:
        return 0
    if clean in OVERRIDES:
        return OVERRIDES[clean]
    if len(clean) <= 3:
        return 1
    groups = re.findall(r"[aeiouy]+", clean)
    count = len(groups)
    if clean.endswith("e") and not (clean.endswith("le") and len(clean) > 2 and clean[-3] not in "aeiouy"):
        if count > 1:
            count -= 1
    if clean.endswith(("es", "ed")) and len(groups) > 1 and not clean.endswith(("ted", "ded", "ses", "zes")):
        count = max(1, count - 1)
    return max(1, count)


def _line_units(line: str) -> int:
    total = 0
    for tok in re.findall(r"[A-Za-z']+|[\u3040-\u30ff\u4e00-\u9fff]+", line):
        if tok[0].isascii():
            total += _word_syllables(tok)
        else:
            for ch in tok:
                code = ord(ch)
                if 0x4E00 <= code <= 0x9FFF:
                    total += 1
                elif (0x3040 <= code <= 0x30FF) and ch not in SMALL_KANA:
                    total += 1
    return total


def _content_words(text: str) -> set[str]:
    en = {w.lower() for w in re.findall(r"[A-Za-z]{3,}", text) if w.lower() not in STOPWORDS}
    cjk = {ch for ch in text if 0x4E00 <= ord(ch) <= 0x9FFF}
    return en | cjk


def validate_renga_chain(stanzas: list[dict[str, Any]], tolerance: int = 0) -> dict[str, Any]:
    """Audit alternating 5-7-5 / 7-7 Renga stanzas for meter, author rotation, and image repetition."""
    if not stanzas:
        raise ValueError("stanzas list cannot be empty.")
    issues: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []
    prev_author: str | None = None
    prev_words: set[str] = set()
    author_counts: Counter[str] = Counter()

    for idx, st in enumerate(stanzas):
        author = str(st.get("author", f"Poet {idx + 1}")).strip() or f"Poet {idx + 1}"
        lines = [str(ln).strip() for ln in (st.get("lines", []) or []) if str(ln).strip()]
        author_counts[author] += 1
        expected = [5, 7, 5] if idx % 2 == 0 else [7, 7]
        kind = "choku_575" if idx % 2 == 0 else "tsuku_77"
        actual = [_line_units(ln) for ln in lines]
        meter_ok = (len(actual) == len(expected)) and all(abs(a - e) <= tolerance for a, e in zip(actual, expected))
        if not meter_ok:
            issues.append(
                {
                    "severity": "error",
                    "stanza": idx + 1,
                    "code": "meter_mismatch",
                    "message": f"Stanza {idx + 1} ({kind}) got {actual}, expected {expected}.",
                }
            )
        if prev_author is not None and author.lower() == prev_author.lower():
            issues.append(
                {
                    "severity": "warning",
                    "stanza": idx + 1,
                    "code": "consecutive_author",
                    "message": f"Stanza {idx + 1} repeats previous author '{author}'.",
                }
            )
        curr_words = _content_words(" ".join(lines))
        overlap = sorted(curr_words & prev_words)
        if overlap:
            issues.append(
                {
                    "severity": "warning",
                    "stanza": idx + 1,
                    "code": "repeated_imagery",
                    "message": f"Stanza {idx + 1} echoes word(s) from prior stanza: {overlap[:5]}.",
                }
            )
        checks.append(
            {
                "stanza": idx + 1,
                "kind": kind,
                "author": author,
                "expected": expected,
                "actual": actual,
                "meter_ok": meter_ok,
            }
        )
        prev_author = author
        prev_words = curr_words

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "stanza_count": len(stanzas),
        "unique_authors": len(author_counts),
        "author_contributions": dict(author_counts),
        "stanza_checks": checks,
        "issues": issues,
    }


def _leading_glyph(line: str) -> str:
    for ch in line.strip():
        if ch.isalpha() or (0x4E00 <= ord(ch) <= 0x9FFF):
            return ch.upper() if ch.isascii() else ch
    return ""


def check_acrostic_poem(target: str, lines: list[str]) -> dict[str, Any]:
    """Verify whether leading letters/CJK characters spell the target word vertically."""
    target_chars = [
        (ch.upper() if ch.isascii() else ch)
        for ch in target.strip()
        if ch.isalpha() or (0x4E00 <= ord(ch) <= 0x9FFF)
    ]
    if not target_chars:
        raise ValueError("target must contain at least one letter or CJK character.")
    actual_chars = [_leading_glyph(ln) for ln in lines]
    matches: list[dict[str, Any]] = []
    all_ok = len(actual_chars) == len(target_chars)
    for idx, exp in enumerate(target_chars):
        act = actual_chars[idx] if idx < len(actual_chars) else ""
        ok = act == exp
        if not ok:
            all_ok = False
        matches.append(
            {
                "line_number": idx + 1,
                "expected": exp,
                "actual": act,
                "ok": ok,
                "line": lines[idx] if idx < len(lines) else "",
            }
        )
    return {
        "target": "".join(target_chars),
        "spelled": "".join(actual_chars),
        "is_valid_acrostic": all_ok,
        "line_checks": matches,
    }


def scaffold_acrostic_prompts(target: str, theme: str = "nature") -> dict[str, Any]:
    """Generate a drafting slot outline for an acrostic poem."""
    chars = [
        (ch.upper() if ch.isascii() else ch)
        for ch in target.strip()
        if ch.isalpha() or (0x4E00 <= ord(ch) <= 0x9FFF)
    ]
    if not chars:
        raise ValueError("target must contain at least one letter or CJK character.")
    slots = [
        {
            "line_number": i + 1,
            "starts_with": ch,
            "prompt": f"Line {i + 1}: begin with '{ch}' and evoke '{theme}'.",
        }
        for i, ch in enumerate(chars)
    ]
    return {"target": "".join(chars), "theme": theme, "line_count": len(slots), "slots": slots}


def export_anthology_html(title: str, stanzas: list[dict[str, Any]]) -> dict[str, Any]:
    """Export a Renga anthology as Markdown and standalone zero-CDN HTML."""
    if not stanzas:
        raise ValueError("stanzas list cannot be empty.")
    md_lines = [f"# {title}", ""]
    html_blocks: list[str] = []
    for idx, st in enumerate(stanzas, start=1):
        author = str(st.get("author", f"Poet {idx}"))
        lines = [str(ln) for ln in (st.get("lines", []) or [])]
        md_lines.append(f"### Stanza {idx} — *{author}*")
        for ln in lines:
            md_lines.append(f"> {ln}")
        md_lines.append("")
        verse_html = "<br>".join(html.escape(ln) for ln in lines)
        html_blocks.append(
            f"<article class='stanza'><h3>Stanza {idx} <span>{html.escape(author)}</span></h3><p>{verse_html}</p></article>"
        )
    esc_title = html.escape(title, quote=True)
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{esc_title}</title>
<style>
  body {{ font-family: Georgia, serif; max-width: 680px; margin: 36px auto; padding: 0 20px; background: #faf8f4; color: #1f2937; }}
  h1 {{ border-bottom: 2px solid #d6cfc2; padding-bottom: 8px; }}
  .stanza {{ background: #fff; border: 1px solid #e5dfd3; border-radius: 8px; padding: 14px 18px; margin-bottom: 14px; }}
  .stanza h3 {{ margin: 0 0 6px; font-size: 14px; color: #64748b; }}
  .stanza h3 span {{ float: right; font-style: italic; }}
  p {{ margin: 0; font-size: 18px; line-height: 1.6; }}
</style>
</head>
<body>
<h1>{esc_title}</h1>
{''.join(html_blocks)}
</body>
</html>"""
    return {
        "title": title,
        "stanza_count": len(stanzas),
        "zero_cdn": True,
        "markdown": "\n".join(md_lines).strip(),
        "html": doc,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding linked-verse function."""
    args = arguments or {}
    if name == "validate_renga_chain":
        return validate_renga_chain(stanzas=list(args["stanzas"]), tolerance=int(args.get("tolerance", 0)))
    if name == "check_acrostic_poem":
        return check_acrostic_poem(target=str(args["target"]), lines=list(args["lines"]))
    if name == "scaffold_acrostic_prompts":
        return scaffold_acrostic_prompts(target=str(args["target"]), theme=str(args.get("theme", "nature")))
    if name == "export_anthology_html":
        return export_anthology_html(title=str(args["title"]), stanzas=list(args["stanzas"]))
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collaborative Linked-Verse & Acrostic Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    result = handle_tool_call(ns.tool, json.loads(ns.args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
