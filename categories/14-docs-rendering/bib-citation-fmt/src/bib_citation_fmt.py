"""BibTeX parser, multi-style citation formatter, and bibliography linter.

Pure-Python 3.12 stdlib implementation for the SuperAI community plugin ecosystem.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-bib-citation-fmt"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_bibtex",
        "description": "Parse BibTeX text into structured entry records including parsed author names.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bibtex": {"type": "string", "description": "Raw BibTeX content."},
            },
            "required": ["bibtex"],
        },
    },
    {
        "name": "format_citations",
        "description": "Format BibTeX entries into APA, MLA, IEEE, Chicago, or GB/T 7714-2015 citations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bibtex": {"type": "string"},
                "style": {
                    "type": "string",
                    "enum": ["apa", "mla", "ieee", "chicago", "gbt7714"],
                    "default": "apa",
                },
                "sort_by": {
                    "type": "string",
                    "enum": ["input", "key", "author", "year"],
                    "default": "input",
                },
            },
            "required": ["bibtex"],
        },
    },
    {
        "name": "lint_bibliography",
        "description": "Detect duplicate keys/DOIs/titles and missing required or recommended BibTeX fields.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bibtex": {"type": "string"},
            },
            "required": ["bibtex"],
        },
    },
]

_REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "article": ("author", "title", "journal", "year"),
    "book": ("author", "title", "publisher", "year"),
    "inproceedings": ("author", "title", "booktitle", "year"),
    "conference": ("author", "title", "booktitle", "year"),
    "phdthesis": ("author", "title", "school", "year"),
    "mastersthesis": ("author", "title", "school", "year"),
    "techreport": ("author", "title", "institution", "year"),
    "misc": ("title",),
}
_RECOMMENDED_FIELDS: dict[str, tuple[str, ...]] = {
    "article": ("volume", "pages", "doi"),
    "book": ("address", "isbn"),
    "inproceedings": ("pages", "doi"),
}


def _strip_outer_braces(val: str) -> str:
    s = val.strip()
    while len(s) >= 2 and ((s[0] == "{" and s[-1] == "}") or (s[0] == '"' and s[-1] == '"')):
        if s[0] == "{":
            depth = 0
            balanced = True
            for idx, ch in enumerate(s):
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0 and idx < len(s) - 1:
                        balanced = False
                        break
            if not balanced:
                break
        s = s[1:-1].strip()
    return re.sub(r"\s+", " ", s.replace("{", "").replace("}", "")).strip()


def _parse_value(text: str, pos: int, macros: dict[str, str]) -> tuple[str, int]:
    parts: list[str] = []
    n = len(text)
    while pos < n:
        while pos < n and text[pos].isspace():
            pos += 1
        if pos >= n:
            break
        ch = text[pos]
        if ch == "{":
            depth = 1
            start = pos + 1
            pos += 1
            while pos < n and depth > 0:
                if text[pos] == "{":
                    depth += 1
                elif text[pos] == "}":
                    depth -= 1
                pos += 1
            parts.append(text[start : pos - 1])
        elif ch == '"':
            pos += 1
            start = pos
            depth = 0
            while pos < n:
                if text[pos] == "{":
                    depth += 1
                elif text[pos] == "}":
                    depth = max(0, depth - 1)
                elif text[pos] == '"' and depth == 0 and text[pos - 1] != "\\":
                    break
                pos += 1
            parts.append(text[start:pos])
            pos += 1
        else:
            start = pos
            while pos < n and text[pos] not in ",}#\n\r":
                pos += 1
            token = text[start:pos].strip()
            parts.append(macros.get(token.lower(), token))
        while pos < n and text[pos].isspace():
            pos += 1
        if pos < n and text[pos] == "#":
            pos += 1
            continue
        break
    return _strip_outer_braces(" ".join(parts)), pos


def _split_authors(raw: str) -> list[dict[str, str]]:
    if not raw.strip():
        return []
    authors: list[dict[str, str]] = []
    for chunk in re.split(r"\s+and\s+", raw, flags=re.IGNORECASE):
        name = chunk.strip()
        if not name:
            continue
        if "," in name:
            last, first = [p.strip() for p in name.split(",", 1)]
        else:
            tokens = name.split()
            last = tokens[-1]
            first = " ".join(tokens[:-1])
        authors.append({"first": first, "last": last, "full": f"{first} {last}".strip()})
    return authors


def _parse_bibtex_text(bibtex: str) -> list[dict[str, Any]]:
    if not isinstance(bibtex, str):
        raise ValueError("'bibtex' must be a string")
    macros: dict[str, str] = {}
    entries: list[dict[str, Any]] = []
    pos = 0
    n = len(bibtex)

    while pos < n:
        at_idx = bibtex.find("@", pos)
        if at_idx == -1:
            break
        pos = at_idx + 1
        type_start = pos
        while pos < n and (bibtex[pos].isalpha() or bibtex[pos] == "_"):
            pos += 1
        entry_type = bibtex[type_start:pos].lower()
        while pos < n and bibtex[pos].isspace():
            pos += 1
        if pos >= n or bibtex[pos] not in "{(":
            continue
        close_ch = "}" if bibtex[pos] == "{" else ")"
        pos += 1
        start_body = pos
        depth = 1
        while pos < n and depth > 0:
            if bibtex[pos] == "{" and close_ch == "}":
                depth += 1
            elif bibtex[pos] == "}" and close_ch == "}":
                depth -= 1
            elif bibtex[pos] == "(" and close_ch == ")":
                depth += 1
            elif bibtex[pos] == ")" and close_ch == ")":
                depth -= 1
            pos += 1
        body = bibtex[start_body : pos - 1].strip()
        if entry_type == "comment":
            continue
        if entry_type == "string":
            if "=" in body:
                k, v = body.split("=", 1)
                val, _ = _parse_value(v, 0, macros)
                macros[k.strip().lower()] = val
            continue

        comma_idx = body.find(",")
        if comma_idx == -1:
            continue
        key = body[:comma_idx].strip()
        fields_str = body[comma_idx + 1 :]
        fields: dict[str, str] = {}
        fpos = 0
        fn = len(fields_str)
        while fpos < fn:
            while fpos < fn and fields_str[fpos] in " \t\r\n,":
                fpos += 1
            if fpos >= fn:
                break
            k_start = fpos
            while fpos < fn and (fields_str[fpos].isalnum() or fields_str[fpos] in "_-"):
                fpos += 1
            fname = fields_str[k_start:fpos].strip().lower()
            while fpos < fn and fields_str[fpos].isspace():
                fpos += 1
            if not fname or fpos >= fn or fields_str[fpos] != "=":
                while fpos < fn and fields_str[fpos] != ",":
                    fpos += 1
                continue
            fpos += 1
            fval, fpos = _parse_value(fields_str, fpos, macros)
            fields[fname] = fval
        entries.append(
            {
                "type": entry_type,
                "key": key,
                "fields": fields,
                "authors": _split_authors(fields.get("author", "")),
            }
        )
    return entries


def _initials(first: str, dots: bool = True) -> str:
    tokens = [t for t in re.split(r"[\s.-]+", first) if t]
    return " ".join(f"{t[0].upper()}." if dots else t[0].upper() for t in tokens)


def _normalize_doi(raw: str) -> str:
    s = raw.strip()
    s = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", s, flags=re.IGNORECASE)
    return s.lower()


def _format_single(entry: dict[str, Any], style: str, idx: int) -> str:
    f = entry["fields"]
    authors = entry["authors"]
    title = f.get("title", "Untitled").rstrip(".")
    year = f.get("year", "n.d.")
    venue = f.get("journal") or f.get("booktitle") or f.get("publisher") or ""
    volume = f.get("volume", "")
    number = f.get("number", "")
    pages = f.get("pages", "").replace("--", "-")
    doi = _normalize_doi(f["doi"]) if f.get("doi") else ""

    if style == "apa":
        a_parts = [f"{a['last']}, {_initials(a['first'])}" if a["first"] else a["last"] for a in authors]
        a_str = ", & ".join([", ".join(a_parts[:-1]), a_parts[-1]]) if len(a_parts) > 1 else (a_parts[0] if a_parts else "Unknown")
        vol_part = f", {volume}({number})" if volume and number else (f", {volume}" if volume else "")
        page_part = f", {pages}" if pages else ""
        doi_part = f" doi:{doi}" if doi else ""
        return f"{a_str} ({year}). {title}. {venue}{vol_part}{page_part}.{doi_part}".strip()

    if style == "mla":
        if not authors:
            a_str = "Unknown"
        elif len(authors) == 1:
            a = authors[0]
            a_str = f"{a['last']}, {a['first']}" if a["first"] else a["last"]
        elif len(authors) == 2:
            a0, a1 = authors[0], authors[1]
            a_str = f"{a0['last']}, {a0['first']}, and {a1['full']}"
        else:
            a0 = authors[0]
            a_str = f"{a0['last']}, {a0['first']}, et al."
        bits = [f"{a_str}. \"{title}.\""]
        if venue:
            bits.append(f"{venue},")
        if volume:
            bits.append(f"vol. {volume},")
        if number:
            bits.append(f"no. {number},")
        bits.append(f"{year}," if pages else f"{year}.")
        if pages:
            bits.append(f"pp. {pages}.")
        return " ".join(bits)

    if style == "ieee":
        a_parts = [f"{_initials(a['first'])} {a['last']}".strip() for a in authors]
        if len(a_parts) > 2:
            a_str = ", ".join(a_parts[:-1]) + f", and {a_parts[-1]}"
        else:
            a_str = " and ".join(a_parts) if a_parts else "Unknown"
        bits = [f"[{idx}] {a_str}, \"{title},\""]
        if venue:
            bits.append(f"{venue},")
        if volume:
            bits.append(f"vol. {volume},")
        if number:
            bits.append(f"no. {number},")
        if pages:
            bits.append(f"pp. {pages},")
        bits.append(f"{year}.")
        if doi:
            bits.append(f"doi: {doi}.")
        return " ".join(bits)

    if style == "chicago":
        if not authors:
            a_str = "Unknown"
        elif len(authors) == 1:
            a = authors[0]
            a_str = f"{a['last']}, {a['first']}" if a["first"] else a["last"]
        else:
            a0 = authors[0]
            rest = ", ".join(a["full"] for a in authors[1:-1])
            tail = authors[-1]["full"]
            lead = f"{a0['last']}, {a0['first']}" if a0["first"] else a0["last"]
            a_str = f"{lead}, {rest}, and {tail}" if rest else f"{lead}, and {tail}"
        vol_num = f" {volume}, no. {number}" if volume and number else (f" {volume}" if volume else "")
        page_part = f": {pages}" if pages else ""
        return f"{a_str}. \"{title}.\" {venue}{vol_num} ({year}){page_part}.".replace("  ", " ").strip()

    if style == "gbt7714":
        doc_code = {"article": "J", "book": "M", "inproceedings": "C", "conference": "C", "phdthesis": "D"}.get(entry["type"], "Z")
        a_parts = [f"{a['last'].upper()} {_initials(a['first'], dots=False)}".strip() for a in authors[:3]]
        if len(authors) > 3:
            a_parts.append("et al")
        a_str = ", ".join(a_parts) if a_parts else "Unknown"
        tail = f"{venue}, {year}" if venue else year
        if volume:
            tail += f", {volume}" + (f"({number})" if number else "")
        if pages:
            tail += f": {pages}"
        return f"[{idx}] {a_str}. {title}[{doc_code}]. {tail}."

    raise ValueError(f"Unsupported citation style: {style}")


def _parse_bibtex(args: dict[str, Any]) -> dict[str, Any]:
    entries = _parse_bibtex_text(args.get("bibtex"))
    return {"entry_count": len(entries), "entries": entries}


def _format_citations(args: dict[str, Any]) -> dict[str, Any]:
    style = str(args.get("style", "apa")).lower()
    if style not in {"apa", "mla", "ieee", "chicago", "gbt7714"}:
        raise ValueError(f"Unsupported citation style: {style}")
    sort_by = str(args.get("sort_by", "input")).lower()
    entries = _parse_bibtex_text(args.get("bibtex"))
    if sort_by == "key":
        entries.sort(key=lambda e: e["key"].lower())
    elif sort_by == "author":
        entries.sort(key=lambda e: (e["authors"][0]["last"].lower() if e["authors"] else ""))
    elif sort_by == "year":
        entries.sort(key=lambda e: e["fields"].get("year", ""))
    elif sort_by != "input":
        raise ValueError(f"Unsupported sort_by: {sort_by}")

    citations = [
        {"key": e["key"], "style": style, "text": _format_single(e, style, i)}
        for i, e in enumerate(entries, start=1)
    ]
    return {
        "style": style,
        "count": len(citations),
        "citations": citations,
        "formatted_text": "\n".join(c["text"] for c in citations),
    }


def _lint_bibliography(args: dict[str, Any]) -> dict[str, Any]:
    entries = _parse_bibtex_text(args.get("bibtex"))
    seen_keys: dict[str, int] = defaultdict(int)
    seen_dois: dict[str, list[str]] = defaultdict(list)
    seen_titles: dict[str, list[str]] = defaultdict(list)
    issues: list[dict[str, Any]] = []

    for e in entries:
        key = e["key"]
        f = e["fields"]
        seen_keys[key] += 1
        if seen_keys[key] > 1:
            issues.append({"severity": "error", "rule": "duplicate_key", "key": key, "message": f"Duplicate citation key '{key}'"})
        if f.get("doi"):
            seen_dois[_normalize_doi(f["doi"])].append(key)
        if f.get("title"):
            norm_t = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", f["title"].lower())
            if norm_t:
                seen_titles[norm_t].append(key)
        for req in _REQUIRED_FIELDS.get(e["type"], ("title", "year")):
            if not f.get(req):
                issues.append({"severity": "error", "rule": "missing_required", "key": key, "field": req, "message": f"Missing required field '{req}' for @{e['type']}"})
        for rec in _RECOMMENDED_FIELDS.get(e["type"], ()):
            if not f.get(rec):
                issues.append({"severity": "warning", "rule": "missing_recommended", "key": key, "field": rec, "message": f"Missing recommended field '{rec}' for @{e['type']}"})

    for doi, keys in seen_dois.items():
        if len(keys) > 1:
            issues.append({"severity": "error", "rule": "duplicate_doi", "doi": doi, "keys": keys, "message": f"Duplicate DOI '{doi}' across {keys}"})
    for norm_t, keys in seen_titles.items():
        if len(keys) > 1:
            issues.append({"severity": "warning", "rule": "duplicate_title", "keys": keys, "message": f"Duplicate normalized title across {keys}"})

    return {
        "entry_count": len(entries),
        "error_count": sum(1 for i in issues if i["severity"] == "error"),
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "issues": issues,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured ok/result or ok/error envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    dispatch = {
        "parse_bibtex": _parse_bibtex,
        "format_citations": _format_citations,
        "lint_bibliography": _lint_bibliography,
    }
    handler = dispatch.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        return {"ok": True, "result": handler(args)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="SuperAI bib-citation-fmt plugin CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, args_obj)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
