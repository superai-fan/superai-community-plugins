"""Cross-platform Markdown callout and admonition syntax converter."""

from __future__ import annotations

import argparse
from collections import Counter
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-callout-convert"

_DIALECTS = ("github", "obsidian", "mkdocs", "docusaurus", "html")

_KIND_ALIASES: dict[str, str] = {
    "note": "note",
    "info": "note",
    "abstract": "note",
    "summary": "note",
    "tldr": "note",
    "tip": "tip",
    "hint": "tip",
    "success": "tip",
    "important": "important",
    "todo": "important",
    "warning": "warning",
    "warn": "warning",
    "attention": "warning",
    "caution": "caution",
    "danger": "caution",
    "error": "caution",
    "bug": "caution",
    "failure": "caution",
    "example": "example",
    "question": "question",
    "faq": "question",
    "quote": "quote",
}

_GITHUB_KINDS: dict[str, str] = {
    "note": "NOTE",
    "tip": "TIP",
    "important": "IMPORTANT",
    "warning": "WARNING",
    "caution": "CAUTION",
    "example": "NOTE",
    "question": "NOTE",
    "quote": "NOTE",
}

_DOCUSAURUS_KINDS: dict[str, str] = {
    "note": "note",
    "tip": "tip",
    "important": "info",
    "warning": "warning",
    "caution": "danger",
    "example": "info",
    "question": "info",
    "quote": "note",
}

_FENCE_PAT = r"^\s*(```+|~~~+)"
_BQ_HEAD_PAT = r"^>\s*\[!([A-Za-z][A-Za-z0-9_-]*)\]([+-])?(?:[ \t]+(.*))?$"
_MKDOCS_HEAD_PAT = r"^(\?\?\?\+?|!!!)[ \t]+([A-Za-z][A-Za-z0-9_-]*)(?:[ \t]+\"([^\"]*)\")?[ \t]*$"
_DOCU_HEAD_PAT = r"^(:::)[ \t]*([A-Za-z][A-Za-z0-9_-]*)(?:[ \t]*\[([^\]]+)\]|[ \t]+(.+))?[ \t]*$"
_ASIDE_HEAD_PAT = r'^<aside\s+class="callout\s+callout-([A-Za-z0-9_-]+)"(?:\s+data-title="([^"]*)")?\s*>$'

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_callouts",
        "description": "Detect callout/admonition blocks across GitHub, Obsidian, MkDocs, Docusaurus, and HTML aside.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "convert_callouts",
        "description": "Convert callout blocks inside Markdown to a target dialect while preserving fenced code blocks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "target_dialect": {"type": "string", "enum": list(_DIALECTS)},
                "default_fold": {"type": "string", "enum": ["none", "collapsed", "expanded"]},
            },
            "required": ["markdown", "target_dialect"],
        },
    },
    {
        "name": "normalize_callout_kinds",
        "description": "Map synonym callout types (e.g. danger, hint, faq) to canonical semantic categories.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "summarize_callout_dialects",
        "description": "Summarize dialect mix, semantic kinds, foldable blocks, and portability warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
]


def _canon_kind(raw: str) -> str:
    return _KIND_ALIASES.get(raw.strip().lower(), raw.strip().lower())


def _scan_blocks(markdown: str) -> list[dict[str, Any]]:
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    blocks: list[dict[str, Any]] = []
    i = 0
    in_fence = False
    fence_char = ""
    fence_len = 0

    while i < len(lines):
        line = lines[i]
        fm = re.match(_FENCE_PAT, line)
        if fm:
            marker = fm.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
            i += 1
            continue
        if in_fence:
            i += 1
            continue

        # GitHub / Obsidian blockquote callout
        bm = re.match(_BQ_HEAD_PAT, line)
        if bm:
            raw_kind = bm.group(1)
            fold_sym = bm.group(2)
            title = (bm.group(3) or "").strip()
            dialect = "obsidian" if (fold_sym or title or raw_kind.lower() not in _GITHUB_KINDS) else "github"
            fold = "collapsed" if fold_sym == "-" else ("expanded" if fold_sym == "+" else "none")
            start = i
            body: list[str] = []
            i += 1
            while i < len(lines) and lines[i].startswith(">"):
                bline = lines[i][1:]
                if bline.startswith(" "):
                    bline = bline[1:]
                body.append(bline)
                i += 1
            blocks.append(
                {
                    "start": start,
                    "end": i,
                    "dialect": dialect,
                    "kind_raw": raw_kind,
                    "kind": _canon_kind(raw_kind),
                    "title": title,
                    "fold": fold,
                    "body": body,
                }
            )
            continue

        # MkDocs / PyMdown admonition
        mm = re.match(_MKDOCS_HEAD_PAT, line)
        if mm:
            prefix, raw_kind, title = mm.group(1), mm.group(2), (mm.group(3) or "").strip()
            fold = "collapsed" if prefix == "???" else ("expanded" if prefix == "???+" else "none")
            start = i
            body = []
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if nxt.startswith("    "):
                    body.append(nxt[4:])
                    i += 1
                elif nxt.startswith("\t"):
                    body.append(nxt[1:])
                    i += 1
                elif nxt.strip() == "" and i + 1 < len(lines) and lines[i + 1].startswith(("    ", "\t")):
                    body.append("")
                    i += 1
                else:
                    break
            blocks.append(
                {
                    "start": start,
                    "end": i,
                    "dialect": "mkdocs",
                    "kind_raw": raw_kind,
                    "kind": _canon_kind(raw_kind),
                    "title": title,
                    "fold": fold,
                    "body": body,
                }
            )
            continue

        # Docusaurus directive
        dm = re.match(_DOCU_HEAD_PAT, line)
        if dm and dm.group(2).lower() != "end":
            raw_kind = dm.group(2)
            title = (dm.group(3) or dm.group(4) or "").strip()
            start = i
            body = []
            i += 1
            found_close = False
            while i < len(lines):
                if lines[i].strip() == ":::":
                    i += 1
                    found_close = True
                    break
                body.append(lines[i])
                i += 1
            if found_close:
                blocks.append(
                    {
                        "start": start,
                        "end": i,
                        "dialect": "docusaurus",
                        "kind_raw": raw_kind,
                        "kind": _canon_kind(raw_kind),
                        "title": title,
                        "fold": "none",
                        "body": body,
                    }
                )
                continue
            i = start + 1
            continue

        # Semantic HTML aside block
        am = re.match(_ASIDE_HEAD_PAT, line.strip())
        if am:
            raw_kind = am.group(1)
            title = html.unescape(am.group(2) or "").strip()
            start = i
            body = []
            i += 1
            found_close = False
            while i < len(lines):
                if lines[i].strip() == "</aside>":
                    i += 1
                    found_close = True
                    break
                body.append(lines[i])
                i += 1
            if found_close:
                blocks.append(
                    {
                        "start": start,
                        "end": i,
                        "dialect": "html",
                        "kind_raw": raw_kind,
                        "kind": _canon_kind(raw_kind),
                        "title": title,
                        "fold": "none",
                        "body": body,
                    }
                )
                continue
            i = start + 1
            continue

        i += 1
    return blocks


def _render_block(block: dict[str, Any], target: str, default_fold: str = "none") -> list[str]:
    kind = block["kind"]
    title = block["title"]
    body = block["body"]
    fold = block["fold"] if block["fold"] != "none" else default_fold

    if target == "github":
        tag = _GITHUB_KINDS.get(kind, "NOTE")
        out = [f"> [!{tag}]"]
        if title:
            out.append(f"> **{title}**")
        for bl in body:
            out.append(f"> {bl}" if bl else ">")
        return out

    if target == "obsidian":
        sym = "-" if fold == "collapsed" else ("+" if fold == "expanded" else "")
        head = f"> [!{kind}]{sym}"
        if title:
            head += f" {title}"
        out = [head]
        for bl in body:
            out.append(f"> {bl}" if bl else ">")
        return out

    if target == "mkdocs":
        prefix = "???" if fold == "collapsed" else ("???+" if fold == "expanded" else "!!!")
        head = f'{prefix} {kind} "{title}"' if title else f"{prefix} {kind}"
        out = [head]
        for bl in body:
            out.append(f"    {bl}" if bl else "")
        return out

    if target == "docusaurus":
        d_kind = _DOCUSAURUS_KINDS.get(kind, "note")
        head = f":::{d_kind}[{title}]" if title else f":::{d_kind}"
        out = [head]
        out.extend(body)
        out.append(":::")
        return out

    if target == "html":
        safe_kind = re.sub(r"[^a-z0-9_-]", "", kind.lower()) or "note"
        title_attr = f' data-title="{html.escape(title, quote=True)}"' if title else ""
        out = [f'<aside class="callout callout-{safe_kind}"{title_attr}>']
        for bl in body:
            out.append(html.escape(bl))
        out.append("</aside>")
        return out

    raise ValueError(f"Unsupported target_dialect: {target}")


def detect_callouts(markdown: str) -> dict[str, Any]:
    """Return structured metadata for all detected callouts."""
    blocks = _scan_blocks(markdown)
    items = [
        {
            "line_start": b["start"] + 1,
            "line_end": b["end"],
            "dialect": b["dialect"],
            "kind_raw": b["kind_raw"],
            "kind": b["kind"],
            "title": b["title"],
            "fold": b["fold"],
            "body_lines": len(b["body"]),
        }
        for b in blocks
    ]
    return {"callout_count": len(items), "callouts": items}


def convert_callouts(
    markdown: str,
    target_dialect: str,
    default_fold: str = "none",
) -> dict[str, Any]:
    """Rewrite all callout blocks into the requested Markdown or HTML dialect."""
    if target_dialect not in _DIALECTS:
        raise ValueError(f"Unsupported target_dialect: {target_dialect}")
    if default_fold not in ("none", "collapsed", "expanded"):
        raise ValueError(f"Unsupported default_fold: {default_fold}")
    lines = markdown.splitlines()
    blocks = _scan_blocks(markdown)
    if not blocks:
        return {"converted_count": 0, "target_dialect": target_dialect, "markdown": markdown}

    out_lines: list[str] = []
    cursor = 0
    for blk in blocks:
        out_lines.extend(lines[cursor : blk["start"]])
        out_lines.extend(_render_block(blk, target_dialect, default_fold=default_fold))
        cursor = blk["end"]
    out_lines.extend(lines[cursor:])
    trailing = "\n" if markdown.endswith("\n") else ""
    return {
        "converted_count": len(blocks),
        "target_dialect": target_dialect,
        "markdown": "\n".join(out_lines) + trailing,
    }


def normalize_callout_kinds(markdown: str) -> dict[str, Any]:
    """Normalize synonym callout kinds while preserving each block's dialect."""
    lines = markdown.splitlines()
    blocks = _scan_blocks(markdown)
    changed = 0
    out_lines: list[str] = []
    cursor = 0
    for blk in blocks:
        out_lines.extend(lines[cursor : blk["start"]])
        if blk["kind_raw"].lower() != blk["kind"]:
            changed += 1
            out_lines.extend(_render_block(blk, blk["dialect"]))
        else:
            out_lines.extend(lines[blk["start"] : blk["end"]])
        cursor = blk["end"]
    out_lines.extend(lines[cursor:])
    trailing = "\n" if markdown.endswith("\n") else ""
    return {"normalized_count": changed, "markdown": "\n".join(out_lines) + trailing}


def summarize_callout_dialects(markdown: str) -> dict[str, Any]:
    """Analyze dialect consistency, semantic kinds, and portability risks."""
    blocks = _scan_blocks(markdown)
    by_dialect = Counter(b["dialect"] for b in blocks)
    by_kind = Counter(b["kind"] for b in blocks)
    foldable = sum(1 for b in blocks if b["fold"] != "none")
    titled = sum(1 for b in blocks if b["title"])
    warnings: list[str] = []
    if len(by_dialect) > 1:
        warnings.append(f"Mixed callout dialects detected: {', '.join(sorted(by_dialect))}")
    if foldable and "github" not in by_dialect and len(blocks) > 0:
        warnings.append("Foldable callouts degrade to static blocks in GitHub Alerts")
    return {
        "callout_count": len(blocks),
        "by_dialect": dict(by_dialect),
        "by_kind": dict(by_kind),
        "foldable_count": foldable,
        "titled_count": titled,
        "warnings": warnings,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "detect_callouts":
        return detect_callouts(args.get("markdown", ""))
    if name == "convert_callouts":
        return convert_callouts(
            args.get("markdown", ""),
            target_dialect=str(args.get("target_dialect", "")),
            default_fold=str(args.get("default_fold", "none")),
        )
    if name == "normalize_callout_kinds":
        return normalize_callout_kinds(args.get("markdown", ""))
    if name == "summarize_callout_dialects":
        return summarize_callout_dialects(args.get("markdown", ""))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Markdown callout converter CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
