"""Pure-stdlib Markdown wiki-link and backlink index builder."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-note-link-resolver"

_FENCE_RE = re.compile(r"```.*?```|~~~.*?~~~", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_WIKILINK_RE = re.compile(r"(!?)\[\[([^\[\]\n]+)\]\]")
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$", re.MULTILINE)
_TAG_RE = re.compile(r"(?<![A-Za-z0-9_/#])#([A-Za-z\u3400-\u4dbf\u4e00-\u9fff][A-Za-z0-9_\-/\u3400-\u4dbf\u4e00-\u9fff]*)")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_links",
        "description": "Extract wiki-links, anchors, aliases, embeds, headings, and tags from Markdown content.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "build_backlinks",
        "description": "Build resolved outgoing link and incoming backlink maps across a list of notes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["notes"],
        },
    },
    {
        "name": "audit_vault",
        "description": "Detect broken links, missing anchors, orphan notes, self-links, and ambiguous duplicate titles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["notes"],
        },
    },
    {
        "name": "suggest_autolinks",
        "description": "Find unlinked plain-text mentions of other note titles or aliases.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "array", "items": {"type": "object"}},
                "min_title_length": {"type": "integer"},
                "max_suggestions": {"type": "integer"},
            },
            "required": ["notes"],
        },
    },
    {
        "name": "graph_stats",
        "description": "Compute link density, top backlinked notes, tag counts, and connected components.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer"},
            },
            "required": ["notes"],
        },
    },
]


def _strip_code(text: str) -> str:
    """Remove fenced and inline code blocks before scanning links and tags."""
    without_fences = _FENCE_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    return _INLINE_CODE_RE.sub("", without_fences)


def _norm_key(value: str) -> str:
    """Normalize a note title, alias, or heading anchor for lookup."""
    return re.sub(r"\s+", " ", str(value or "").strip().lower())


def extract_links(content: str) -> dict[str, Any]:
    """Parse wiki-links, embeds, headings, and inline tags from Markdown text."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    cleaned = _strip_code(content)
    headings = [m.group(1).strip() for m in _HEADING_RE.finditer(cleaned)]
    links: list[dict[str, Any]] = []
    for match in _WIKILINK_RE.finditer(cleaned):
        is_embed = match.group(1) == "!"
        raw_inner = match.group(2).strip()
        if "|" in raw_inner:
            target_part, alias = raw_inner.split("|", 1)
            alias = alias.strip() or None
        else:
            target_part, alias = raw_inner, None
        if "#" in target_part:
            target, anchor = target_part.split("#", 1)
            target = target.strip()
            anchor = anchor.strip() or None
        else:
            target, anchor = target_part.strip(), None
        links.append({
            "raw": match.group(0),
            "target": target,
            "anchor": anchor,
            "alias": alias,
            "embed": is_embed,
        })
    tags = sorted({m.group(1).lower() for m in _TAG_RE.finditer(cleaned)})
    return {
        "link_count": len(links),
        "headings": headings,
        "tags": tags,
        "links": links,
    }


def _index_vault(notes: list[dict[str, Any]]) -> dict[str, Any]:
    """Parse all notes and construct title/alias resolution indexes."""
    if not isinstance(notes, list):
        raise ValueError("notes must be a list")
    parsed_notes: dict[str, dict[str, Any]] = {}
    name_owners: dict[str, list[str]] = defaultdict(list)

    for idx, raw in enumerate(notes):
        if not isinstance(raw, dict):
            raise ValueError(f"Note at index {idx} must be an object")
        nid = str(raw.get("id", f"note-{idx + 1}")).strip()
        if not nid:
            raise ValueError(f"Note at index {idx} requires non-empty id")
        if nid in parsed_notes:
            raise ValueError(f"Duplicate note id: {nid}")
        title = str(raw.get("title", nid) or nid).strip()
        content = str(raw.get("content", raw.get("text", "")) or "")
        aliases_raw = raw.get("aliases", [])
        aliases = [str(a).strip() for a in aliases_raw if str(a).strip()] if isinstance(aliases_raw, list) else []
        extra_tags = raw.get("tags", [])
        extracted = extract_links(content)
        all_tags = sorted(
            set(extracted["tags"]).union(
                str(t).strip().lower() for t in (extra_tags if isinstance(extra_tags, list) else []) if str(t).strip()
            )
        )
        anchor_set = {_norm_key(h) for h in extracted["headings"]}
        parsed_notes[nid] = {
            "id": nid,
            "title": title,
            "aliases": aliases,
            "content": content,
            "headings": extracted["headings"],
            "anchor_keys": anchor_set,
            "tags": all_tags,
            "links": extracted["links"],
        }
        for key in {_norm_key(nid), _norm_key(title), *(_norm_key(a) for a in aliases)}:
            if key and nid not in name_owners[key]:
                name_owners[key].append(nid)

    ambiguous = {
        k: sorted(v) for k, v in name_owners.items() if len(v) > 1
    }
    outgoing: dict[str, list[str]] = {nid: [] for nid in parsed_notes}
    backlinks: dict[str, list[str]] = {nid: [] for nid in parsed_notes}
    broken: list[dict[str, Any]] = []
    missing_anchors: list[dict[str, Any]] = []
    self_links: list[dict[str, str]] = []
    ambiguous_refs: list[dict[str, Any]] = []

    for nid, info in sorted(parsed_notes.items()):
        for link in info["links"]:
            target_str = link["target"]
            if not target_str:
                # Local heading anchor link inside the same note.
                if link["anchor"] and _norm_key(link["anchor"]) not in info["anchor_keys"]:
                    missing_anchors.append({"from_id": nid, "target_id": nid, "anchor": link["anchor"]})
                continue
            key = _norm_key(target_str)
            owners = name_owners.get(key, [])
            if not owners:
                broken.append({"from_id": nid, "raw": link["raw"], "target": target_str})
                continue
            if len(owners) > 1:
                ambiguous_refs.append({"from_id": nid, "target": target_str, "candidates": sorted(owners)})
            dst_id = sorted(owners)[0]
            if dst_id == nid:
                self_links.append({"note_id": nid, "raw": link["raw"]})
            else:
                if dst_id not in outgoing[nid]:
                    outgoing[nid].append(dst_id)
                if nid not in backlinks[dst_id]:
                    backlinks[dst_id].append(nid)
            if link["anchor"] and _norm_key(link["anchor"]) not in parsed_notes[dst_id]["anchor_keys"]:
                missing_anchors.append({"from_id": nid, "target_id": dst_id, "anchor": link["anchor"]})

    for k in list(outgoing.keys()):
        outgoing[k].sort()
        backlinks[k].sort()

    return {
        "notes": parsed_notes,
        "name_owners": name_owners,
        "ambiguous_titles": ambiguous,
        "outgoing": outgoing,
        "backlinks": backlinks,
        "broken": broken,
        "missing_anchors": missing_anchors,
        "self_links": self_links,
        "ambiguous_refs": ambiguous_refs,
    }


def build_backlinks(notes: list[dict[str, Any]]) -> dict[str, Any]:
    """Build outgoing link and incoming backlink maps across notes."""
    idx = _index_vault(notes)
    return {
        "note_count": len(idx["notes"]),
        "total_edges": sum(len(v) for v in idx["outgoing"].values()),
        "outgoing": idx["outgoing"],
        "backlinks": idx["backlinks"],
        "broken_link_count": len(idx["broken"]),
        "ambiguous_title_count": len(idx["ambiguous_titles"]),
    }


def audit_vault(notes: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit note links for broken targets, missing anchors, orphans, and ambiguities."""
    idx = _index_vault(notes)
    orphans = sorted(
        nid for nid in idx["notes"]
        if not idx["outgoing"][nid] and not idx["backlinks"][nid]
    )
    healthy = not (
        idx["broken"]
        or idx["missing_anchors"]
        or idx["ambiguous_titles"]
        or orphans
    )
    return {
        "healthy": healthy,
        "note_count": len(idx["notes"]),
        "broken_links": idx["broken"],
        "missing_anchors": idx["missing_anchors"],
        "self_links": idx["self_links"],
        "orphan_notes": orphans,
        "ambiguous_titles": idx["ambiguous_titles"],
        "ambiguous_references": idx["ambiguous_refs"],
    }


def suggest_autolinks(
    notes: list[dict[str, Any]],
    min_title_length: int = 3,
    max_suggestions: int = 30,
) -> dict[str, Any]:
    """Suggest plain-text mentions of other note titles or aliases that are not yet linked."""
    idx = _index_vault(notes)
    terms: list[tuple[str, str]] = []
    for nid, info in sorted(idx["notes"].items()):
        for candidate in [info["title"], *info["aliases"]]:
            if len(candidate.strip()) >= max(1, int(min_title_length)):
                terms.append((candidate.strip(), nid))
    # Sort longest terms first for specificity.
    terms.sort(key=lambda pair: (-len(pair[0]), pair[1]))

    suggestions: list[dict[str, str]] = []
    for nid, info in sorted(idx["notes"].items()):
        linked_targets = set(idx["outgoing"][nid])
        plain = _WIKILINK_RE.sub(" ", _strip_code(info["content"]))
        seen_for_note: set[str] = set()
        for phrase, target_id in terms:
            if target_id == nid or target_id in linked_targets or target_id in seen_for_note:
                continue
            has_cjk = any("\u3400" <= ch <= "\u9fff" for ch in phrase)
            if has_cjk:
                found = phrase in plain
            else:
                found = re.search(rf"(?<![A-Za-z0-9_]){re.escape(phrase)}(?![A-Za-z0-9_])", plain, re.IGNORECASE) is not None
            if found:
                seen_for_note.add(target_id)
                suggestions.append({
                    "from_id": nid,
                    "mention": phrase,
                    "target_id": target_id,
                    "target_title": idx["notes"][target_id]["title"],
                    "replacement": f"[[{idx['notes'][target_id]['title']}]]",
                })
                if len(suggestions) >= max(1, int(max_suggestions)):
                    return {"suggestion_count": len(suggestions), "suggestions": suggestions}

    return {"suggestion_count": len(suggestions), "suggestions": suggestions}


def graph_stats(notes: list[dict[str, Any]], top_k: int = 10) -> dict[str, Any]:
    """Compute vault link density, top referenced notes, tag frequencies, and components."""
    idx = _index_vault(notes)
    n = len(idx["notes"])
    e = sum(len(v) for v in idx["outgoing"].values())
    density = (e / (n * (n - 1))) if n > 1 else 0.0
    tag_counts: Counter[str] = Counter()
    for info in idx["notes"].values():
        tag_counts.update(info["tags"])

    undir: dict[str, set[str]] = {nid: set() for nid in idx["notes"]}
    for src, dsts in idx["outgoing"].items():
        for dst in dsts:
            undir[src].add(dst)
            undir[dst].add(src)
    seen: set[str] = set()
    components = 0
    for nid in sorted(idx["notes"].keys()):
        if nid in seen:
            continue
        components += 1
        stack = [nid]
        seen.add(nid)
        while stack:
            cur = stack.pop()
            for nbr in undir[cur]:
                if nbr not in seen:
                    seen.add(nbr)
                    stack.append(nbr)

    ranked = sorted(
        (
            {
                "id": nid,
                "title": idx["notes"][nid]["title"],
                "backlink_count": len(idx["backlinks"][nid]),
                "outgoing_count": len(idx["outgoing"][nid]),
            }
            for nid in idx["notes"]
        ),
        key=lambda r: (-r["backlink_count"], -r["outgoing_count"], r["id"]),
    )
    return {
        "note_count": n,
        "edge_count": e,
        "density": round(density, 5),
        "component_count": components,
        "top_notes": ranked[: max(1, int(top_k))],
        "tag_counts": dict(sorted(tag_counts.items())),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_links":
            result = extract_links(args["content"])
        elif tool_name == "build_backlinks":
            result = build_backlinks(args["notes"])
        elif tool_name == "audit_vault":
            result = audit_vault(args["notes"])
        elif tool_name == "suggest_autolinks":
            result = suggest_autolinks(
                args["notes"],
                min_title_length=int(args.get("min_title_length", 3)),
                max_suggestions=int(args.get("max_suggestions", 30)),
            )
        elif tool_name == "graph_stats":
            result = graph_stats(args["notes"], top_k=int(args.get("top_k", 10)))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Markdown wiki-link and backlink resolver")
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
