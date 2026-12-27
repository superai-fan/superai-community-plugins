"""Two-version project glossary differ with rename detection and Markdown changelog."""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-doc-glossary-diff"

_TABLE_SEP_PAT = r"^\|?(?:\s*:?-+:?\s*\|)+\s*:?-+:?\s*\|?$"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_glossaries",
        "description": "Compare two glossary term lists detecting added, removed, redefined, and renamed terms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_terms": {"type": "array", "items": {"type": "object"}},
                "new_terms": {"type": "array", "items": {"type": "object"}},
                "rename_threshold": {"type": "number"},
            },
            "required": ["old_terms", "new_terms"],
        },
    },
    {
        "name": "parse_glossary_markdown",
        "description": "Parse a Markdown glossary table into normalized term entry dicts.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "detect_term_renames",
        "description": "Match removed and added glossary entries that likely represent term renames.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_terms": {"type": "array", "items": {"type": "object"}},
                "new_terms": {"type": "array", "items": {"type": "object"}},
                "threshold": {"type": "number"},
            },
            "required": ["old_terms", "new_terms"],
        },
    },
    {
        "name": "render_glossary_changelog",
        "description": "Render a structured Markdown terminology changelog between two glossary versions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_terms": {"type": "array", "items": {"type": "object"}},
                "new_terms": {"type": "array", "items": {"type": "object"}},
                "from_version": {"type": "string"},
                "to_version": {"type": "string"},
            },
            "required": ["old_terms", "new_terms"],
        },
    },
]


def _normalize_terms(terms: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not isinstance(terms, list):
        raise ValueError("terms must be a list")
    out: dict[str, dict[str, Any]] = {}
    for idx, raw in enumerate(terms):
        if not isinstance(raw, dict):
            raise ValueError(f"term entry at index {idx} must be a dict")
        name = str(raw.get("term") or "").strip()
        if not name:
            raise ValueError(f"term entry at index {idx} missing term")
        defn = " ".join(str(raw.get("definition") or "").split())
        aliases = sorted({str(a).strip() for a in (raw.get("aliases") or []) if str(a).strip()})
        out[name.lower()] = {"term": name, "definition": defn, "aliases": aliases}
    return out


def _def_similarity(a: str, b: str) -> float:
    if not a and not b:
        return 0.0
    return difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()


def parse_glossary_markdown(markdown: str) -> dict[str, Any]:
    """Parse a Markdown glossary table into normalized term entries."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    entries: list[dict[str, Any]] = []
    i = 0
    while i < len(lines):
        if "|" in lines[i] and i + 1 < len(lines) and re.match(_TABLE_SEP_PAT, lines[i + 1].strip()):
            headers = [h.strip().lower() for h in lines[i].strip().strip("|").split("|")]
            t_idx = next((idx for idx, h in enumerate(headers) if "term" in h or "术语" in h), 0)
            d_idx = next((idx for idx, h in enumerate(headers) if "def" in h or "desc" in h or "定义" in h or "释义" in h), 1 if len(headers) > 1 else 0)
            a_idx = next((idx for idx, h in enumerate(headers) if "alias" in h or "别名" in h), -1)
            j = i + 2
            while j < len(lines) and "|" in lines[j] and lines[j].strip():
                cols = [c.strip() for c in lines[j].strip().strip("|").split("|")]
                term = re.sub(r"[*_`]+", "", cols[t_idx]).strip() if t_idx < len(cols) else ""
                defn = cols[d_idx].strip() if d_idx < len(cols) else ""
                aliases: list[str] = []
                if 0 <= a_idx < len(cols) and cols[a_idx] and cols[a_idx] != "-":
                    aliases = [a.strip() for a in cols[a_idx].split(",") if a.strip()]
                if term:
                    entries.append({"term": term, "definition": defn, "aliases": aliases})
                j += 1
            i = j
            continue
        i += 1
    return {"term_count": len(entries), "terms": entries}


def detect_term_renames(
    old_terms: list[dict[str, Any]],
    new_terms: list[dict[str, Any]],
    threshold: float = 0.72,
) -> dict[str, Any]:
    """Identify likely renames by matching removed and added term definitions."""
    if not (0.0 < threshold <= 1.0):
        raise ValueError("threshold must be in (0, 1]")
    old_map = _normalize_terms(old_terms)
    new_map = _normalize_terms(new_terms)
    removed = [old_map[k] for k in sorted(set(old_map) - set(new_map))]
    added = [new_map[k] for k in sorted(set(new_map) - set(old_map))]

    candidates: list[tuple[float, dict[str, Any], dict[str, Any]]] = []
    for o in removed:
        for n in added:
            # Boost exact alias overlap.
            alias_match = o["term"].lower() in {a.lower() for a in n["aliases"]}
            sim = 1.0 if alias_match else _def_similarity(o["definition"], n["definition"])
            if sim >= threshold:
                candidates.append((sim, o, n))

    candidates.sort(key=lambda item: item[0], reverse=True)
    matched_old: set[str] = set()
    matched_new: set[str] = set()
    renames: list[dict[str, Any]] = []
    for sim, o, n in candidates:
        ok, nk = o["term"].lower(), n["term"].lower()
        if ok in matched_old or nk in matched_new:
            continue
        matched_old.add(ok)
        matched_new.add(nk)
        renames.append(
            {
                "old_term": o["term"],
                "new_term": n["term"],
                "similarity": round(sim, 3),
                "via_alias": ok in {a.lower() for a in n["aliases"]},
            }
        )
    return {"rename_count": len(renames), "renames": renames}


def diff_glossaries(
    old_terms: list[dict[str, Any]],
    new_terms: list[dict[str, Any]],
    rename_threshold: float = 0.72,
) -> dict[str, Any]:
    """Compute added, removed, redefined, alias-changed, and renamed terms."""
    old_map = _normalize_terms(old_terms)
    new_map = _normalize_terms(new_terms)
    rename_res = detect_term_renames(old_terms, new_terms, threshold=rename_threshold)
    renames = rename_res["renames"]
    renamed_old = {r["old_term"].lower() for r in renames}
    renamed_new = {r["new_term"].lower() for r in renames}

    added = [new_map[k] for k in sorted(set(new_map) - set(old_map)) if k not in renamed_new]
    removed = [old_map[k] for k in sorted(set(old_map) - set(new_map)) if k not in renamed_old]
    redefined: list[dict[str, Any]] = []
    alias_changes: list[dict[str, Any]] = []
    unchanged = 0

    for k in sorted(set(old_map) & set(new_map)):
        o, n = old_map[k], new_map[k]
        changed = False
        if o["definition"] != n["definition"]:
            changed = True
            redefined.append(
                {
                    "term": n["term"],
                    "old_definition": o["definition"],
                    "new_definition": n["definition"],
                    "similarity": round(_def_similarity(o["definition"], n["definition"]), 3),
                }
            )
        if o["aliases"] != n["aliases"]:
            changed = True
            alias_changes.append(
                {
                    "term": n["term"],
                    "added_aliases": sorted(set(n["aliases"]) - set(o["aliases"])),
                    "removed_aliases": sorted(set(o["aliases"]) - set(n["aliases"])),
                }
            )
        if not changed:
            unchanged += 1

    return {
        "added_count": len(added),
        "removed_count": len(removed),
        "redefined_count": len(redefined),
        "rename_count": len(renames),
        "alias_change_count": len(alias_changes),
        "unchanged_count": unchanged,
        "added": added,
        "removed": removed,
        "redefined": redefined,
        "renames": renames,
        "alias_changes": alias_changes,
    }


def render_glossary_changelog(
    old_terms: list[dict[str, Any]],
    new_terms: list[dict[str, Any]],
    from_version: str = "v1",
    to_version: str = "v2",
) -> dict[str, Any]:
    """Emit a concise Markdown changelog of glossary updates."""
    d = diff_glossaries(old_terms, new_terms)
    lines = [
        f"# Glossary Changelog ({from_version} -> {to_version})",
        "",
        f"- **Added:** {d['added_count']} | **Removed:** {d['removed_count']} | "
        f"**Renamed:** {d['rename_count']} | **Redefined:** {d['redefined_count']}",
    ]
    if d["renames"]:
        lines.extend(["", "## Renamed Terms", ""])
        for r in d["renames"]:
            lines.append(f"- `{r['old_term']}` -> `{r['new_term']}` (similarity {r['similarity']:.2f})")
    if d["added"]:
        lines.extend(["", "## Added Terms", ""])
        for a in d["added"]:
            lines.append(f"- **{a['term']}**: {a['definition']}")
    if d["removed"]:
        lines.extend(["", "## Removed Terms", ""])
        for rem in d["removed"]:
            lines.append(f"- ~~{rem['term']}~~")
    if d["redefined"]:
        lines.extend(["", "## Redefined Terms", ""])
        for rd in d["redefined"]:
            lines.append(f"- **{rd['term']}**: {rd['new_definition']}")
    return {
        "has_changes": any(d[k] > 0 for k in ("added_count", "removed_count", "redefined_count", "rename_count", "alias_change_count")),
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "diff_glossaries":
        return diff_glossaries(
            args.get("old_terms", []),
            args.get("new_terms", []),
            rename_threshold=float(args.get("rename_threshold", 0.72)),
        )
    if name == "parse_glossary_markdown":
        return parse_glossary_markdown(args.get("markdown", ""))
    if name == "detect_term_renames":
        return detect_term_renames(
            args.get("old_terms", []),
            args.get("new_terms", []),
            threshold=float(args.get("threshold", 0.72)),
        )
    if name == "render_glossary_changelog":
        return render_glossary_changelog(
            args.get("old_terms", []),
            args.get("new_terms", []),
            from_version=str(args.get("from_version", "v1")),
            to_version=str(args.get("to_version", "v2")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Two-version glossary differ CLI")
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
