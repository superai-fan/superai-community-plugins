"""Parent-child hierarchical Markdown document chunker with heading paths, offsets, and hit expansion."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-rag-hybrid-split"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "split_hierarchical",
        "description": "Split a Markdown document into linked parent-context and child-retrieval chunks with heading paths and offsets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "parent_tokens": {"type": "integer", "default": 240},
                "child_tokens": {"type": "integer", "default": 60},
                "doc_id": {"type": "string", "default": "doc"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "expand_child_hits",
        "description": "Expand matched child chunk IDs into deduplicated parent context blocks within a token budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "index": {"type": "object"},
                "child_ids": {"type": "array", "items": {"type": "string"}},
                "max_tokens": {"type": "integer"},
            },
            "required": ["index", "child_ids"],
        },
    },
    {
        "name": "audit_hierarchy",
        "description": "Audit parent/child linkage integrity, orphan parents, and offset bounds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "index": {"type": "object"},
            },
            "required": ["index"],
        },
    },
    {
        "name": "render_index_outline",
        "description": "Render a concise Markdown outline of parent sections and child chunk counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "index": {"type": "object"},
            },
            "required": ["index"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(1, int(math.ceil(cjk * 1.1 + words * 1.25 + punct * 0.4))) if text.strip() else 0


def _split_heading_blocks(text: str) -> list[dict[str, Any]]:
    heading_stack: list[tuple[int, str]] = []
    blocks: list[dict[str, Any]] = []
    cur_lines: list[str] = []
    cur_start = 0
    cur_path: list[str] = []
    offset = 0

    for line in text.splitlines(keepends=True):
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", line.rstrip("\r\n"))
        if m:
            body = "".join(cur_lines).strip()
            if body:
                blocks.append({"heading_path": list(cur_path), "text": body, "char_start": cur_start, "char_end": offset})
            level = len(m.group(1))
            title = m.group(2).strip()
            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            heading_stack.append((level, title))
            cur_path = [t for _, t in heading_stack]
            cur_lines = [line]
            cur_start = offset
        else:
            if not cur_lines:
                cur_start = offset
            cur_lines.append(line)
        offset += len(line)

    body = "".join(cur_lines).strip()
    if body:
        blocks.append({"heading_path": list(cur_path), "text": body, "char_start": cur_start, "char_end": offset})
    return blocks


def _split_sentences_with_spans(text: str, base_offset: int) -> list[tuple[str, int, int]]:
    spans: list[tuple[str, int, int]] = []
    cursor = 0
    for match in re.finditer(r"[^.!?\n。！？]+[.!?。！？]?", text):
        raw = match.group(0)
        clean = raw.strip()
        if not clean:
            continue
        lead = len(raw) - len(raw.lstrip())
        start = base_offset + match.start() + lead
        end = start + len(clean)
        spans.append((clean, start, end))
        cursor = end
    if not spans and text.strip():
        spans.append((text.strip(), base_offset, base_offset + len(text.strip())))
    return spans


def split_hierarchical(
    text: str,
    parent_tokens: int = 240,
    child_tokens: int = 60,
    doc_id: str = "doc",
) -> dict[str, Any]:
    """Split text into linked parent-context blocks and child-retrieval chunks."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    if parent_tokens < 8 or child_tokens < 4 or child_tokens > parent_tokens:
        raise ValueError("require 4 <= child_tokens <= parent_tokens and parent_tokens >= 8")

    sections = _split_heading_blocks(text)
    parents: list[dict[str, Any]] = []
    children: list[dict[str, Any]] = []
    p_idx = 1
    c_idx = 1

    for sec in sections:
        sents = _split_sentences_with_spans(sec["text"], sec["char_start"])
        # Pack sentences into parent blocks up to parent_tokens.
        cur_p: list[tuple[str, int, int]] = []
        cur_p_toks = 0
        p_groups: list[list[tuple[str, int, int]]] = []
        for s in sents:
            st = _estimate_tokens(s[0])
            if cur_p and cur_p_toks + st > parent_tokens:
                p_groups.append(cur_p)
                cur_p = []
                cur_p_toks = 0
            cur_p.append(s)
            cur_p_toks += st
        if cur_p:
            p_groups.append(cur_p)

        for pg in p_groups:
            pid = f"{doc_id}_p{p_idx:03d}"
            p_text = " ".join(x[0] for x in pg)
            p_start = pg[0][1]
            p_end = pg[-1][2]
            child_ids: list[str] = []

            cur_c: list[tuple[str, int, int]] = []
            cur_c_toks = 0
            for s in pg:
                st = _estimate_tokens(s[0])
                if cur_c and cur_c_toks + st > child_tokens:
                    cid = f"{doc_id}_c{c_idx:04d}"
                    c_text = " ".join(x[0] for x in cur_c)
                    children.append(
                        {
                            "id": cid,
                            "parent_id": pid,
                            "heading_path": sec["heading_path"],
                            "text": c_text,
                            "tokens": _estimate_tokens(c_text),
                            "char_start": cur_c[0][1],
                            "char_end": cur_c[-1][2],
                        }
                    )
                    child_ids.append(cid)
                    c_idx += 1
                    cur_c = []
                    cur_c_toks = 0
                cur_c.append(s)
                cur_c_toks += st
            if cur_c:
                cid = f"{doc_id}_c{c_idx:04d}"
                c_text = " ".join(x[0] for x in cur_c)
                children.append(
                    {
                        "id": cid,
                        "parent_id": pid,
                        "heading_path": sec["heading_path"],
                        "text": c_text,
                        "tokens": _estimate_tokens(c_text),
                        "char_start": cur_c[0][1],
                        "char_end": cur_c[-1][2],
                    }
                )
                child_ids.append(cid)
                c_idx += 1

            parents.append(
                {
                    "id": pid,
                    "heading_path": sec["heading_path"],
                    "text": p_text,
                    "tokens": _estimate_tokens(p_text),
                    "char_start": p_start,
                    "char_end": p_end,
                    "child_ids": child_ids,
                }
            )
            p_idx += 1

    return {
        "plugin_id": PLUGIN_ID,
        "doc_id": doc_id,
        "doc_char_length": len(text),
        "parent_count": len(parents),
        "child_count": len(children),
        "parents": parents,
        "children": children,
    }


def expand_child_hits(
    index: dict[str, Any],
    child_ids: list[str],
    max_tokens: int | None = None,
) -> dict[str, Any]:
    """Expand matched child IDs into deduplicated parent blocks within max_tokens."""
    if not isinstance(index, dict) or "parents" not in index or "children" not in index:
        raise ValueError("index must contain parents and children")
    p_map = {str(p["id"]): p for p in index["parents"]}
    c_map = {str(c["id"]): c for c in index["children"]}

    seen_parents: set[str] = set()
    expanded = []
    used_tokens = 0
    missing_ids = []
    omitted_budget = []

    for cid in child_ids:
        child = c_map.get(str(cid))
        if child is None:
            missing_ids.append(str(cid))
            continue
        pid = str(child["parent_id"])
        if pid in seen_parents:
            continue
        parent = p_map.get(pid)
        if parent is None:
            continue
        ptoks = int(parent.get("tokens", _estimate_tokens(str(parent.get("text", "")))))
        if max_tokens is not None and used_tokens + ptoks > max_tokens:
            omitted_budget.append(pid)
            continue
        seen_parents.add(pid)
        used_tokens += ptoks
        expanded.append({"parent_id": pid, "triggered_by_child": str(cid), "heading_path": parent.get("heading_path", []), "tokens": ptoks, "text": parent.get("text", "")})

    return {
        "plugin_id": PLUGIN_ID,
        "requested_child_count": len(child_ids),
        "expanded_parent_count": len(expanded),
        "tokens_used": used_tokens,
        "missing_child_ids": missing_ids,
        "omitted_parent_ids": omitted_budget,
        "parents": expanded,
    }


def audit_hierarchy(index: dict[str, Any]) -> dict[str, Any]:
    """Validate parent/child linkage and character offset integrity."""
    parents = index.get("parents", [])
    children = index.get("children", [])
    p_ids = {str(p["id"]) for p in parents}
    referenced_parents: set[str] = set()
    issues = []

    for c in children:
        pid = str(c.get("parent_id", ""))
        referenced_parents.add(pid)
        if pid not in p_ids:
            issues.append({"severity": "error", "code": "DANGLING_CHILD", "id": str(c["id"])})
        if int(c.get("char_start", 0)) > int(c.get("char_end", 0)):
            issues.append({"severity": "error", "code": "INVALID_OFFSET", "id": str(c["id"])})

    orphans = sorted(p_ids - referenced_parents)
    for oid in orphans:
        issues.append({"severity": "warning", "code": "ORPHAN_PARENT", "id": oid})

    errs = sum(1 for i in issues if i["severity"] == "error")
    return {"plugin_id": PLUGIN_ID, "valid": errs == 0, "error_count": errs, "orphan_parents": orphans, "issues": issues}


def render_index_outline(index: dict[str, Any]) -> dict[str, Any]:
    """Render a compact Markdown outline of parent sections and child counts."""
    lines = [f"## Index Outline: `{index.get('doc_id', 'doc')}`"]
    for p in index.get("parents", []):
        path = " > ".join(p.get("heading_path", [])) or "(root)"
        lines.append(f"- `{p['id']}` **{path}** — {p.get('tokens', 0)} tok, {len(p.get('child_ids', []))} child(ren)")
    return {"plugin_id": PLUGIN_ID, "parent_count": len(index.get("parents", [])), "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "split_hierarchical":
        return split_hierarchical(
            text=args["text"],
            parent_tokens=int(args.get("parent_tokens", 240)),
            child_tokens=int(args.get("child_tokens", 60)),
            doc_id=str(args.get("doc_id", "doc")),
        )
    if name == "expand_child_hits":
        return expand_child_hits(
            index=args["index"],
            child_ids=args["child_ids"],
            max_tokens=int(args["max_tokens"]) if args.get("max_tokens") is not None else None,
        )
    if name == "audit_hierarchy":
        return audit_hierarchy(index=args["index"])
    if name == "render_index_outline":
        return render_index_outline(index=args["index"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Parent-Child Hierarchical Document Chunker CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
