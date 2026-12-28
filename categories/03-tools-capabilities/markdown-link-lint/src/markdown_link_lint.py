"""Pure-stdlib Markdown heading-slug, link auditor, TOC generator, and anchor fixer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from difflib import SequenceMatcher
from typing import Any

PLUGIN_ID = "superai-markdown-link-lint"

_ATX_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
_SETEXT_RE = re.compile(r"^(=+|-+)[ \t]*$")
_FENCE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
_INLINE_LINK_RE = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
_EMPTY_LINK_RE = re.compile(r"(!?)\[([^\]]*)\]\([ \t]*\)")
_REF_DEF_RE = re.compile(r"^[ \t]*\[([^\]]+)\]:[ \t]*(\S+)")
_REF_USE_RE = re.compile(r"(!?)\[([^\]]+)\]\[([^\]]*)\]")
_INLINE_CODE_RE = re.compile(r"`[^`]+`")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_headings",
        "description": "Extract ATX and Setext headings with line numbers and GitHub-style anchor slugs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "build_toc",
        "description": "Generate a nested Markdown Table of Contents from document headings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "min_level": {"type": "integer"},
                "max_level": {"type": "integer"},
                "bullet": {"type": "string"},
                "skip_first_h1": {"type": "boolean"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "audit_links",
        "description": "Validate internal #anchors, relative file links, reference definitions, and unsafe schemes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "known_files": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "fix_broken_anchors",
        "description": "Suggest and auto-rewrite broken internal #anchor links to nearest valid heading slugs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "min_similarity": {"type": "number"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "check_heading_structure",
        "description": "Check heading hierarchy for multiple H1s, skipped levels, duplicates, and unclosed fences.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
]


def _slugify(title: str) -> str:
    # Strip simple inline Markdown formatting inside headings
    clean = re.sub(r"`([^`]+)`", r"\1", title)
    clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", clean)
    clean = re.sub(r"[*_~]", "", clean).strip().lower()
    clean = re.sub(r"[^\w\s-]", "", clean, flags=re.UNICODE)
    clean = re.sub(r"[\s]+", "-", clean).strip("-")
    return clean or "section"


def _scan_lines(markdown: str) -> tuple[list[tuple[int, str]], bool]:
    """Return non-fenced lines as (1-based line_no, text) and unclosed_fence flag."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    visible: list[tuple[int, str]] = []
    fence_char: str | None = None
    fence_len = 0
    for idx, line in enumerate(lines, start=1):
        m = _FENCE_RE.match(line)
        if m:
            marker = m.group(1)
            if fence_char is None:
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len and not line[m.end() :].strip():
                fence_char = None
                fence_len = 0
            continue
        if fence_char is None:
            visible.append((idx, line))
    return visible, fence_char is not None


def _parse_headings(markdown: str) -> tuple[list[dict[str, Any]], bool]:
    visible, unclosed_fence = _scan_lines(markdown)
    headings: list[dict[str, Any]] = []
    slug_counts: dict[str, int] = {}

    def record(line_no: int, level: int, raw_text: str, style: str) -> None:
        base = _slugify(raw_text)
        cnt = slug_counts.get(base, 0)
        slug_counts[base] = cnt + 1
        slug = base if cnt == 0 else f"{base}-{cnt}"
        headings.append({
            "line": line_no,
            "level": level,
            "text": raw_text.strip(),
            "slug": slug,
            "style": style,
        })

    skip_next = False
    for i, (line_no, line) in enumerate(visible):
        if skip_next:
            skip_next = False
            continue
        m_atx = _ATX_RE.match(line)
        if m_atx:
            record(line_no, len(m_atx.group(1)), m_atx.group(2), "atx")
            continue
        if i + 1 < len(visible) and line.strip() and visible[i + 1][0] == line_no + 1:
            m_setext = _SETEXT_RE.match(visible[i + 1][1])
            if m_setext and not line.strip().startswith(("-", "*", ">")):
                lvl = 1 if m_setext.group(1)[0] == "=" else 2
                record(line_no, lvl, line.strip(), "setext")
                skip_next = True
    return headings, unclosed_fence


def extract_headings(markdown: str) -> dict[str, Any]:
    """Extract headings and deduplicated GitHub-style anchor slugs."""
    headings, unclosed = _parse_headings(markdown)
    return {
        "heading_count": len(headings),
        "unclosed_fence": unclosed,
        "headings": headings,
        "anchors": [h["slug"] for h in headings],
    }


def build_toc(
    markdown: str,
    min_level: int = 2,
    max_level: int = 4,
    bullet: str = "-",
    skip_first_h1: bool = False,
) -> dict[str, Any]:
    """Build a nested Markdown Table of Contents."""
    if not (1 <= min_level <= max_level <= 6):
        raise ValueError("min_level and max_level must satisfy 1 <= min_level <= max_level <= 6")
    headings, _ = _parse_headings(markdown)
    selected: list[dict[str, Any]] = []
    skipped_h1 = False
    for h in headings:
        if skip_first_h1 and not skipped_h1 and h["level"] == 1:
            skipped_h1 = True
            continue
        if min_level <= h["level"] <= max_level:
            selected.append(h)

    if not selected:
        return {"entry_count": 0, "toc": ""}

    base_level = min(h["level"] for h in selected)
    lines = [
        f"{'  ' * (h['level'] - base_level)}{bullet} [{h['text']}](#{h['slug']})"
        for h in selected
    ]
    return {"entry_count": len(lines), "toc": "\n".join(lines)}


def audit_links(markdown: str, known_files: list[str] | None = None) -> dict[str, Any]:
    """Audit inline, image, and reference links plus internal #anchors and relative files."""
    headings, unclosed = _parse_headings(markdown)
    valid_anchors = {h["slug"] for h in headings}
    visible, _ = _scan_lines(markdown)
    file_set = {f.replace("\\", "/").lstrip("./") for f in (known_files or [])} if known_files is not None else None

    ref_defs: dict[str, dict[str, Any]] = {}
    ref_uses: set[str] = set()
    issues: list[dict[str, Any]] = []
    link_count = 0

    for line_no, line in visible:
        m_def = _REF_DEF_RE.match(line)
        if m_def:
            key = m_def.group(1).strip().lower()
            if key in ref_defs:
                issues.append({"line": line_no, "rule": "duplicate-ref-def", "target": key, "message": f"Duplicate reference definition [{key}]."})
            ref_defs[key] = {"line": line_no, "target": m_def.group(2).strip()}

    def check_target(line_no: int, target: str, text: str) -> None:
        nonlocal link_count
        link_count += 1
        lowered = target.lower()
        if lowered.startswith(("javascript:", "data:", "vbscript:")):
            issues.append({"line": line_no, "rule": "unsafe-scheme", "target": target, "message": f"Unsafe URI scheme in link [{text}]."})
            return
        if target.startswith("#"):
            anchor = target[1:]
            if anchor and anchor not in valid_anchors:
                issues.append({"line": line_no, "rule": "broken-anchor", "target": target, "message": f"Internal anchor {target!r} does not match any heading."})
            return
        if lowered.startswith(("http://", "https://", "mailto:", "tel:")):
            return
        # Relative path check
        path_part = target.split("#", 1)[0].split("?", 1)[0].replace("\\", "/").lstrip("./")
        if file_set is not None and path_part and path_part not in file_set:
            issues.append({"line": line_no, "rule": "missing-relative-file", "target": target, "message": f"Relative target {path_part!r} not found in known_files."})

    for line_no, line in visible:
        cleaned = _INLINE_CODE_RE.sub("", line)
        if _REF_DEF_RE.match(cleaned):
            continue
        for m_empty in _EMPTY_LINK_RE.finditer(cleaned):
            issues.append({"line": line_no, "rule": "empty-link", "target": "", "message": f"Empty link target for [{m_empty.group(2)}]."})
        for m_in in _INLINE_LINK_RE.finditer(cleaned):
            check_target(line_no, m_in.group(3), m_in.group(2))
        for m_ref in _REF_USE_RE.finditer(cleaned):
            ref_key = (m_ref.group(3) or m_ref.group(2)).strip().lower()
            ref_uses.add(ref_key)
            if ref_key not in ref_defs:
                issues.append({"line": line_no, "rule": "undefined-ref", "target": ref_key, "message": f"Reference link [{ref_key}] has no definition."})
            else:
                check_target(line_no, ref_defs[ref_key]["target"], m_ref.group(2))

    for key, info in ref_defs.items():
        if key not in ref_uses:
            issues.append({"line": info["line"], "rule": "orphan-ref-def", "target": key, "message": f"Unused reference definition [{key}]."})
    if unclosed:
        issues.append({"line": 1, "rule": "unclosed-code-fence", "target": "", "message": "Document contains an unclosed fenced code block."})

    return {
        "valid": len(issues) == 0,
        "link_count": link_count,
        "ref_def_count": len(ref_defs),
        "issue_count": len(issues),
        "issues": issues,
    }


def fix_broken_anchors(markdown: str, min_similarity: float = 0.55) -> dict[str, Any]:
    """Rewrite broken internal #anchor links to nearest matching heading slug."""
    if not (0.0 < min_similarity <= 1.0):
        raise ValueError("min_similarity must be in (0, 1]")
    headings, _ = _parse_headings(markdown)
    valid_anchors = [h["slug"] for h in headings]
    valid_set = set(valid_anchors)
    changes: list[dict[str, Any]] = []
    unresolved: list[str] = []

    def best_match(anchor: str) -> str | None:
        if not valid_anchors:
            return None
        scored = sorted(
            ((SequenceMatcher(None, anchor.lower(), cand.lower()).ratio(), cand) for cand in valid_anchors),
            key=lambda pair: pair[0],
            reverse=True,
        )
        return scored[0][1] if scored[0][0] >= min_similarity else None

    def replacer(match: re.Match[str]) -> str:
        prefix, label, target = match.group(1), match.group(2), match.group(3)
        if not target.startswith("#"):
            return match.group(0)
        anchor = target[1:]
        if not anchor or anchor in valid_set:
            return match.group(0)
        cand = best_match(anchor)
        if cand is None:
            unresolved.append(target)
            return match.group(0)
        changes.append({"from": target, "to": f"#{cand}", "label": label})
        return f"{prefix}[{label}](#{cand})"

    # Only rewrite outside fenced code blocks
    out_lines: list[str] = []
    fence_char: str | None = None
    fence_len = 0
    for line in markdown.splitlines():
        m = _FENCE_RE.match(line)
        if m:
            marker = m.group(1)
            if fence_char is None:
                fence_char, fence_len = marker[0], len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len and not line[m.end() :].strip():
                fence_char, fence_len = None, 0
            out_lines.append(line)
            continue
        if fence_char is None:
            out_lines.append(_INLINE_LINK_RE.sub(replacer, line))
        else:
            out_lines.append(line)

    fixed_md = "\n".join(out_lines) + ("\n" if markdown.endswith("\n") else "")
    return {
        "fixed_count": len(changes),
        "unresolved_count": len(unresolved),
        "changes": changes,
        "unresolved": unresolved,
        "markdown": fixed_md,
    }


def check_heading_structure(markdown: str) -> dict[str, Any]:
    """Check Markdown heading hierarchy for common structural issues."""
    headings, unclosed = _parse_headings(markdown)
    issues: list[dict[str, Any]] = []
    h1s = [h for h in headings if h["level"] == 1]
    if len(h1s) == 0 and headings:
        issues.append({"line": headings[0]["line"], "rule": "missing-h1", "message": "Document has no top-level H1 heading."})
    if len(h1s) > 1:
        for extra in h1s[1:]:
            issues.append({"line": extra["line"], "rule": "multiple-h1", "message": f"Multiple H1 heading: {extra['text']!r}."})
    prev_lvl = 0
    seen_texts: dict[str, int] = {}
    for h in headings:
        if prev_lvl and h["level"] > prev_lvl + 1:
            issues.append({
                "line": h["line"],
                "rule": "skipped-level",
                "message": f"Heading jumps from H{prev_lvl} to H{h['level']}: {h['text']!r}.",
            })
        norm_txt = h["text"].lower()
        if norm_txt in seen_texts:
            issues.append({
                "line": h["line"],
                "rule": "duplicate-heading",
                "message": f"Duplicate heading text {h['text']!r} (first on line {seen_texts[norm_txt]}).",
            })
        else:
            seen_texts[norm_txt] = h["line"]
        prev_lvl = h["level"]
    if unclosed:
        issues.append({"line": 1, "rule": "unclosed-code-fence", "message": "Unclosed fenced code block detected."})

    return {
        "valid": len(issues) == 0,
        "heading_count": len(headings),
        "h1_count": len(h1s),
        "issue_count": len(issues),
        "issues": issues,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_headings":
            res = extract_headings(markdown=args["markdown"])
        elif tool_name == "build_toc":
            res = build_toc(
                markdown=args["markdown"],
                min_level=int(args.get("min_level", 2)),
                max_level=int(args.get("max_level", 4)),
                bullet=str(args.get("bullet", "-")),
                skip_first_h1=bool(args.get("skip_first_h1", False)),
            )
        elif tool_name == "audit_links":
            res = audit_links(markdown=args["markdown"], known_files=args.get("known_files"))
        elif tool_name == "fix_broken_anchors":
            res = fix_broken_anchors(
                markdown=args["markdown"],
                min_similarity=float(args.get("min_similarity", 0.55)),
            )
        elif tool_name == "check_heading_structure":
            res = check_heading_structure(markdown=args["markdown"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Markdown link, anchor & TOC linter")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
