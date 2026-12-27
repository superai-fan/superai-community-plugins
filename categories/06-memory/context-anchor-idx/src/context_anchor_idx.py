"""Pure-stdlib long-document landmark, section, and entity anchor index builder."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-context-anchor-idx"

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_INLINE_SYM_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_.:-]{1,40})`")
_ENTITY_RE = re.compile(r"\b([A-Z][A-Za-z0-9_-]{2,24})\b")
_SEG_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+|[A-Za-z0-9_]+")
_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9\u3400-\u4dbf\u4e00-\u9fff]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_anchor_index",
        "description": "Parse a Markdown document into section anchors with line ranges, token counts, entities, and previews.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "preview_chars": {"type": "integer"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "render_skeleton",
        "description": "Render a compact jump-table skeleton and estimate token savings vs reading the full document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "include_entities": {"type": "boolean"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "fetch_section",
        "description": "Retrieve one targeted section body by anchor_id or slug.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "anchor_id": {"type": "string"},
                "slug": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "selective_read",
        "description": "Retrieve highest-scoring sections for a query under a strict token budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "query": {"type": "string"},
                "token_budget": {"type": "integer"},
                "max_sections": {"type": "integer"},
            },
            "required": ["text", "query"],
        },
    },
    {
        "name": "find_entity_anchors",
        "description": "Locate every section anchor mentioning a target entity or code symbol.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "entity": {"type": "string"},
            },
            "required": ["text", "entity"],
        },
    },
]


def _est_tokens(text: str) -> int:
    total = 0
    for seg in _SEG_RE.findall(str(text or "")):
        if "\u3400" <= seg[0] <= "\u9fff":
            total += len(seg)
        else:
            total += max(1, math.ceil(len(seg) / 4))
    return max(0, total)


def _slugify(title: str) -> str:
    s = _SLUG_CLEAN_RE.sub("-", title.lower()).strip("-")
    return s or "section"


def _extract_tokens(text: str) -> set[str]:
    out: set[str] = set()
    for seg in _SEG_RE.findall(str(text or "")):
        if "\u3400" <= seg[0] <= "\u9fff":
            if len(seg) == 1:
                out.add(seg)
            else:
                for i in range(len(seg) - 1):
                    out.add(seg[i : i + 2])
        else:
            if len(seg) >= 2:
                out.add(seg.lower())
    return out


def _parse_sections(text: str, preview_chars: int = 80) -> list[dict[str, Any]]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    lines = text.splitlines()
    raw_sections: list[tuple[int, str, int, int, list[str]]] = []
    stack: list[tuple[int, str]] = []
    in_fence = False
    cur_level = 1
    cur_title = "Document"
    cur_start = 1
    cur_buf: list[str] = []
    cur_path: list[str] = []

    def flush(end_line: int) -> None:
        if cur_buf:
            raw_sections.append((cur_level, cur_title, cur_start, end_line, list(cur_buf), list(cur_path)))

    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            cur_buf.append(line)
            continue
        if not in_fence and (m := _HEADING_RE.match(line)):
            flush(lineno - 1)
            cur_level = len(m.group(1))
            cur_title = m.group(2).strip()
            cur_start = lineno
            while stack and stack[-1][0] >= cur_level:
                stack.pop()
            stack.append((cur_level, cur_title))
            cur_path = [h for _, h in stack]
            cur_buf = [line]
        else:
            if not cur_buf:
                cur_start = lineno
                cur_path = [cur_title]
            cur_buf.append(line)
    flush(len(lines))

    slug_seen: dict[str, int] = {}
    anchors: list[dict[str, Any]] = []
    for idx, (lvl, title, start_l, end_l, body_lines, path) in enumerate(raw_sections, start=1):
        body = "\n".join(body_lines)
        base_slug = _slugify(title)
        slug_seen[base_slug] = slug_seen.get(base_slug, 0) + 1
        slug = base_slug if slug_seen[base_slug] == 1 else f"{base_slug}-{slug_seen[base_slug]}"
        content_only = "\n".join(body_lines[1:]).strip() if len(body_lines) > 1 else ""
        preview = " ".join(content_only.split())[: max(20, int(preview_chars))]
        syms = sorted({m.group(1) for m in _INLINE_SYM_RE.finditer(body)})[:10]
        ents = sorted({m.group(1) for m in _ENTITY_RE.finditer(body)})[:10]
        code_blocks = sum(1 for ln in body_lines if ln.strip().startswith("```") or ln.strip().startswith("~~~")) // 2
        anchors.append({
            "anchor_id": f"A{idx:02d}",
            "slug": slug,
            "level": lvl,
            "title": title,
            "path": path,
            "line_start": start_l,
            "line_end": end_l,
            "line_count": end_l - start_l + 1,
            "token_count": _est_tokens(body),
            "code_blocks": code_blocks,
            "symbols": syms,
            "entities": ents,
            "preview": preview,
            "_body": body,
            "_tokens": _extract_tokens(f"{title} {' '.join(path)} {body}"),
        })
    return anchors


def _public(anchor: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in anchor.items() if not k.startswith("_")}


def build_anchor_index(text: str, preview_chars: int = 80) -> dict[str, Any]:
    """Build structured section anchor jump table for a document."""
    anchors = _parse_sections(text, preview_chars=preview_chars)
    total_tokens = _est_tokens(text)
    public = [_public(a) for a in anchors]
    skeleton_tokens = _est_tokens("\n".join(f"{a['anchor_id']} {a['title']} {a['preview']}" for a in public))
    return {
        "total_lines": len(text.splitlines()),
        "total_tokens": total_tokens,
        "skeleton_tokens": skeleton_tokens,
        "anchor_count": len(public),
        "anchors": public,
    }


def render_skeleton(text: str, include_entities: bool = True) -> dict[str, Any]:
    """Render a compact jump-table skeleton and estimate token savings vs full read."""
    anchors = _parse_sections(text)
    lines = []
    for a in anchors:
        indent = "  " * (a["level"] - 1)
        ent_note = ""
        if include_entities and (a["symbols"] or a["entities"]):
            merged = (a["symbols"] + a["entities"])[:4]
            ent_note = f" [{', '.join(merged)}]"
        lines.append(f"{indent}{a['anchor_id']} {a['title']} (L{a['line_start']}-L{a['line_end']}, ~{a['token_count']}t){ent_note}")
    skeleton = "\n".join(lines)
    full_t = max(1, _est_tokens(text))
    skel_t = _est_tokens(skeleton)
    return {
        "full_tokens": full_t,
        "skeleton_tokens": skel_t,
        "token_savings_ratio": round(max(0.0, 1.0 - (skel_t / full_t)), 4),
        "skeleton": skeleton,
    }


def fetch_section(text: str, anchor_id: str | None = None, slug: str | None = None) -> dict[str, Any]:
    """Retrieve a single section by anchor_id or slug."""
    if not anchor_id and not slug:
        raise ValueError("Provide anchor_id or slug")
    anchors = _parse_sections(text)
    target = None
    for a in anchors:
        if anchor_id and a["anchor_id"].lower() == str(anchor_id).strip().lower():
            target = a
            break
        if slug and a["slug"].lower() == str(slug).strip().lower():
            target = a
            break
    if target is None:
        raise ValueError(f"Anchor not found: {anchor_id or slug}")
    full_t = max(1, _est_tokens(text))
    out = _public(target)
    out["body"] = target["_body"]
    out["token_savings_ratio"] = round(max(0.0, 1.0 - (target["token_count"] / full_t)), 4)
    return out


def selective_read(
    text: str,
    query: str,
    token_budget: int = 120,
    max_sections: int = 3,
) -> dict[str, Any]:
    """Retrieve top matching sections within a strict token budget."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if token_budget < 1 or max_sections < 1:
        raise ValueError("token_budget and max_sections must be positive")
    anchors = _parse_sections(text)
    q_toks = _extract_tokens(query)
    scored = []
    for a in anchors:
        title_toks = _extract_tokens(a["title"])
        t_hits = len(q_toks.intersection(title_toks))
        b_hits = len(q_toks.intersection(a["_tokens"]))
        score = (b_hits / max(1, len(q_toks))) + 0.5 * (t_hits / max(1, len(q_toks)))
        if score > 0.0:
            scored.append((score, a))
    scored.sort(key=lambda pair: (-pair[0], pair[1]["line_start"]))

    selected = []
    used = 0
    for sc, a in scored:
        if len(selected) >= max_sections:
            break
        if used + a["token_count"] <= token_budget or not selected:
            entry = _public(a)
            entry["score"] = round(sc, 4)
            entry["body"] = a["_body"]
            selected.append(entry)
            used += a["token_count"]

    full_t = max(1, _est_tokens(text))
    return {
        "query": query,
        "full_tokens": full_t,
        "used_tokens": used,
        "token_budget": token_budget,
        "token_savings_ratio": round(max(0.0, 1.0 - (used / full_t)), 4),
        "selected_count": len(selected),
        "sections": selected,
    }


def find_entity_anchors(text: str, entity: str) -> dict[str, Any]:
    """Locate every section anchor containing a target entity or code symbol."""
    target = str(entity or "").strip().lower()
    if not target:
        raise ValueError("entity must be a non-empty string")
    anchors = _parse_sections(text)
    hits = []
    for a in anchors:
        low_body = a["_body"].lower()
        sym_hit = any(s.lower() == target for s in a["symbols"])
        ent_hit = any(e.lower() == target for e in a["entities"])
        if sym_hit or ent_hit or target in low_body:
            hits.append({
                "anchor_id": a["anchor_id"],
                "slug": a["slug"],
                "title": a["title"],
                "line_start": a["line_start"],
                "line_end": a["line_end"],
                "matched_as": "symbol" if sym_hit else ("entity" if ent_hit else "text"),
            })
    return {"entity": entity, "hit_count": len(hits), "anchors": hits}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_anchor_index":
            result = build_anchor_index(args["text"], preview_chars=int(args.get("preview_chars", 80)))
        elif tool_name == "render_skeleton":
            result = render_skeleton(args["text"], include_entities=bool(args.get("include_entities", True)))
        elif tool_name == "fetch_section":
            result = fetch_section(args["text"], anchor_id=args.get("anchor_id"), slug=args.get("slug"))
        elif tool_name == "selective_read":
            result = selective_read(
                args["text"],
                args["query"],
                token_budget=int(args.get("token_budget", 120)),
                max_sections=int(args.get("max_sections", 3)),
            )
        elif tool_name == "find_entity_anchors":
            result = find_entity_anchors(args["text"], args["entity"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Long-document context anchor index")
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
