"""Pure-stdlib RAPTOR-style hierarchical summary tree builder and retriever."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-summary-tree-index"

_STOPWORDS: frozenset[str] = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is",
    "it", "of", "on", "or", "that", "the", "to", "was", "were", "with", "this",
    "also", "can", "into", "over", "under", "using", "uses",
})
_SEG_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+|[A-Za-z0-9_]+")
_SENT_SPLIT_RE = re.compile(r"(?<=[.!?。！？])\s+|\n{2,}")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_tree",
        "description": "Build a multi-level RAPTOR-style extractive summary tree with keyword rollups.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "sections": {"type": "array", "items": {"type": "object"}},
                "chunk_tokens": {"type": "integer"},
                "branch_factor": {"type": "integer"},
                "summary_sentences": {"type": "integer"},
                "max_levels": {"type": "integer"},
            },
        },
    },
    {
        "name": "retrieve_coarse_to_fine",
        "description": "Run top-down coarse-to-fine retrieval across a summary tree under a token budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "text": {"type": "string"},
                "sections": {"type": "array", "items": {"type": "object"}},
                "query": {"type": "string"},
                "token_budget": {"type": "integer"},
                "beam_width": {"type": "integer"},
                "chunk_tokens": {"type": "integer"},
                "branch_factor": {"type": "integer"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "summarize_level",
        "description": "Extract all summary nodes and aggregated keywords at a specified tree level.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "sections": {"type": "array", "items": {"type": "object"}},
                "level": {"type": "integer"},
                "chunk_tokens": {"type": "integer"},
                "branch_factor": {"type": "integer"},
            },
        },
    },
    {
        "name": "flatten_tree",
        "description": "Export all tree nodes as a flat list with parent/child pointers and token counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "sections": {"type": "array", "items": {"type": "object"}},
                "chunk_tokens": {"type": "integer"},
                "branch_factor": {"type": "integer"},
            },
        },
    },
    {
        "name": "tree_stats",
        "description": "Compute level node counts, compression ratio, depth, and top root keywords.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "sections": {"type": "array", "items": {"type": "object"}},
                "chunk_tokens": {"type": "integer"},
                "branch_factor": {"type": "integer"},
            },
        },
    },
]


def _tokenize(text: str) -> list[str]:
    """Tokenize EN words (minus stopwords) and CJK bigrams."""
    out: list[str] = []
    for seg in _SEG_RE.findall(str(text or "")):
        if "\u3400" <= seg[0] <= "\u9fff":
            if len(seg) == 1:
                out.append(seg)
            else:
                for i in range(len(seg) - 1):
                    out.append(seg[i : i + 2])
        else:
            w = seg.lower()
            if len(w) >= 2 and w not in _STOPWORDS:
                out.append(w)
    return out


def _estimate_tokens(text: str) -> int:
    """Approximate token count for EN and CJK content."""
    total = 0
    for seg in _SEG_RE.findall(str(text or "")):
        if "\u3400" <= seg[0] <= "\u9fff":
            total += len(seg)
        else:
            total += max(1, math.ceil(len(seg) / 4))
    return max(0, total)


def _split_sentences(text: str) -> list[str]:
    """Split text into clean non-empty sentences."""
    return [s.strip() for s in _SENT_SPLIT_RE.split(text) if s.strip()]


def _extractive_summary(texts: list[str], max_sentences: int = 2) -> str:
    """Select the most informative sentences using TF-salience and position."""
    sentences: list[str] = []
    for body in texts:
        sentences.extend(_split_sentences(body))
    if not sentences:
        return ""
    if len(sentences) <= max_sentences:
        return " ".join(sentences)

    sent_toks = [_tokenize(s) for s in sentences]
    df: Counter[str] = Counter()
    tf_all: Counter[str] = Counter()
    for toks in sent_toks:
        tf_all.update(toks)
        df.update(set(toks))

    n_sents = len(sentences)
    scored: list[tuple[float, int, str]] = []
    for idx, (sent, toks) in enumerate(zip(sentences, sent_toks)):
        if not toks:
            continue
        score = sum(
            tf_all[t] * math.log(1.0 + n_sents / (1.0 + df[t]))
            for t in set(toks)
        ) / (math.sqrt(len(toks)) + 1.0)
        pos_bonus = 1.15 if idx == 0 else (1.05 if idx == n_sents - 1 else 1.0)
        scored.append((score * pos_bonus, idx, sent))
    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = sorted(scored[: max(1, max_sentences)], key=lambda item: item[1])
    return " ".join(item[2] for item in chosen)


def _top_keywords(text: str, limit: int = 6) -> list[str]:
    """Extract top keywords by frequency with deterministic tie-breaking."""
    counts = Counter(_tokenize(text))
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [w for w, _ in ordered[:limit]]


def _make_leaves(
    text: str | None,
    sections: list[dict[str, Any]] | None,
    chunk_tokens: int,
) -> list[dict[str, Any]]:
    """Build level-0 leaf nodes from either raw text or explicit section dicts."""
    leaves: list[dict[str, Any]] = []
    if sections:
        if not isinstance(sections, list):
            raise ValueError("sections must be a list")
        for idx, raw in enumerate(sections):
            if not isinstance(raw, dict):
                raise ValueError(f"Section at index {idx} must be an object")
            body = str(raw.get("text", raw.get("content", "")) or "").strip()
            if not body:
                continue
            title = str(raw.get("title", f"section-{idx + 1}") or "").strip()
            leaves.append({
                "id": f"L0-{len(leaves)}",
                "level": 0,
                "title": title,
                "text": body,
                "token_count": _estimate_tokens(body),
                "keywords": _top_keywords(f"{title} {body}", limit=6),
                "children": [],
                "parent": None,
            })
    elif text and str(text).strip():
        paras = [p.strip() for p in re.split(r"\n{2,}", str(text).strip()) if p.strip()]
        buf: list[str] = []
        buf_tok = 0
        for p in paras:
            pt = max(1, _estimate_tokens(p))
            if buf and buf_tok + pt > chunk_tokens:
                body = "\n\n".join(buf)
                leaves.append({
                    "id": f"L0-{len(leaves)}",
                    "level": 0,
                    "title": f"chunk-{len(leaves) + 1}",
                    "text": body,
                    "token_count": _estimate_tokens(body),
                    "keywords": _top_keywords(body, limit=6),
                    "children": [],
                    "parent": None,
                })
                buf = [p]
                buf_tok = pt
            else:
                buf.append(p)
                buf_tok += pt
        if buf:
            body = "\n\n".join(buf)
            leaves.append({
                "id": f"L0-{len(leaves)}",
                "level": 0,
                "title": f"chunk-{len(leaves) + 1}",
                "text": body,
                "token_count": _estimate_tokens(body),
                "keywords": _top_keywords(body, limit=6),
                "children": [],
                "parent": None,
            })
    else:
        raise ValueError("Provide non-empty 'text' or 'sections'")
    if not leaves:
        raise ValueError("No non-empty content available to build summary tree")
    return leaves


def build_tree(
    text: str | None = None,
    sections: list[dict[str, Any]] | None = None,
    chunk_tokens: int = 80,
    branch_factor: int = 3,
    summary_sentences: int = 2,
    max_levels: int = 5,
) -> dict[str, Any]:
    """Build a multi-level RAPTOR-style summary tree."""
    if chunk_tokens < 10:
        raise ValueError("chunk_tokens must be >= 10")
    if branch_factor < 2:
        raise ValueError("branch_factor must be >= 2")
    if max_levels < 1:
        raise ValueError("max_levels must be >= 1")

    nodes: dict[str, dict[str, Any]] = {}
    current = _make_leaves(text, sections, chunk_tokens)
    for leaf in current:
        nodes[leaf["id"]] = leaf

    level = 0
    while len(current) > 1 and level < max_levels:
        level += 1
        next_level: list[dict[str, Any]] = []
        for start in range(0, len(current), branch_factor):
            group = current[start : start + branch_factor]
            combined_text = "\n\n".join(g["text"] for g in group)
            summary = _extractive_summary([g["text"] for g in group], max_sentences=summary_sentences)
            kw_counter: Counter[str] = Counter()
            for g in group:
                kw_counter.update(g["keywords"])
            kw_counter.update(_tokenize(summary))
            node_id = f"L{level}-{len(next_level)}"
            node = {
                "id": node_id,
                "level": level,
                "title": f"summary-L{level}-{len(next_level) + 1}",
                "text": summary,
                "token_count": _estimate_tokens(summary),
                "keywords": [k for k, _ in sorted(kw_counter.items(), key=lambda x: (-x[1], x[0]))[:8]],
                "children": [g["id"] for g in group],
                "parent": None,
            }
            for g in group:
                nodes[g["id"]]["parent"] = node_id
            nodes[node_id] = node
            next_level.append(node)
        current = next_level

    roots = [n["id"] for n in current]
    return {
        "levels": level + 1,
        "root_ids": roots,
        "node_count": len(nodes),
        "leaf_count": sum(1 for n in nodes.values() if n["level"] == 0),
        "nodes": nodes,
    }


def _query_score(query_tokens: list[str], node: dict[str, Any]) -> float:
    """Compute lexical overlap + keyword boost score for coarse-to-fine traversal."""
    if not query_tokens:
        return 0.0
    qset = set(query_tokens)
    ntoks = set(_tokenize(node["text"] + " " + node["title"]))
    kwset = set(node.get("keywords", []))
    text_hit = len(qset.intersection(ntoks)) / len(qset)
    kw_hit = len(qset.intersection(kwset)) / len(qset)
    return 0.65 * text_hit + 0.35 * kw_hit


def retrieve_coarse_to_fine(
    query: str,
    tree: dict[str, Any] | None = None,
    text: str | None = None,
    sections: list[dict[str, Any]] | None = None,
    token_budget: int = 120,
    beam_width: int = 2,
    chunk_tokens: int = 80,
    branch_factor: int = 3,
) -> dict[str, Any]:
    """Traverse from root summaries down to matching leaves within token_budget."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if token_budget < 1:
        raise ValueError("token_budget must be positive")
    t_obj = tree if isinstance(tree, dict) and "nodes" in tree else build_tree(
        text=text, sections=sections, chunk_tokens=chunk_tokens, branch_factor=branch_factor
    )
    nodes = t_obj["nodes"]
    q_tokens = _tokenize(query)

    frontier = list(t_obj["root_ids"])
    visited: list[dict[str, Any]] = []
    seen: set[str] = set()
    while frontier:
        scored = [
            (_query_score(q_tokens, nodes[nid]), nid)
            for nid in frontier
            if nid in nodes and nid not in seen
        ]
        scored.sort(key=lambda item: (-item[0], item[1]))
        top_beam = scored[: max(1, int(beam_width))]
        next_frontier: list[str] = []
        for sc, nid in top_beam:
            seen.add(nid)
            node = nodes[nid]
            visited.append({
                "id": nid,
                "level": node["level"],
                "score": round(sc, 4),
                "token_count": node["token_count"],
                "keywords": node["keywords"],
                "text": node["text"],
            })
            next_frontier.extend(node.get("children", []))
        frontier = next_frontier

    visited.sort(key=lambda r: (-r["score"], r["level"], r["id"]))
    selected: list[dict[str, Any]] = []
    used = 0
    for item in visited:
        if used + item["token_count"] <= token_budget:
            selected.append(item)
            used += item["token_count"]
    return {
        "query": query,
        "token_budget": token_budget,
        "used_tokens": used,
        "selected_count": len(selected),
        "visited_count": len(visited),
        "selected": selected,
    }


def summarize_level(
    level: int = 1,
    text: str | None = None,
    sections: list[dict[str, Any]] | None = None,
    chunk_tokens: int = 80,
    branch_factor: int = 3,
) -> dict[str, Any]:
    """Return all nodes and aggregated keywords for a requested tree level."""
    t_obj = build_tree(text=text, sections=sections, chunk_tokens=chunk_tokens, branch_factor=branch_factor)
    chosen = [
        n for n in t_obj["nodes"].values()
        if n["level"] == int(level)
    ]
    chosen.sort(key=lambda n: n["id"])
    return {
        "requested_level": int(level),
        "total_levels": t_obj["levels"],
        "node_count": len(chosen),
        "nodes": chosen,
    }


def flatten_tree(
    text: str | None = None,
    sections: list[dict[str, Any]] | None = None,
    chunk_tokens: int = 80,
    branch_factor: int = 3,
) -> dict[str, Any]:
    """Return a flat level-ordered array of all summary tree nodes."""
    t_obj = build_tree(text=text, sections=sections, chunk_tokens=chunk_tokens, branch_factor=branch_factor)
    ordered = sorted(t_obj["nodes"].values(), key=lambda n: (-n["level"], n["id"]))
    return {
        "levels": t_obj["levels"],
        "root_ids": t_obj["root_ids"],
        "node_count": len(ordered),
        "nodes": ordered,
    }


def tree_stats(
    text: str | None = None,
    sections: list[dict[str, Any]] | None = None,
    chunk_tokens: int = 80,
    branch_factor: int = 3,
) -> dict[str, Any]:
    """Compute structural statistics and compression ratio for the summary tree."""
    t_obj = build_tree(text=text, sections=sections, chunk_tokens=chunk_tokens, branch_factor=branch_factor)
    by_level: Counter[int] = Counter()
    tokens_by_level: Counter[int] = Counter()
    for n in t_obj["nodes"].values():
        by_level[n["level"]] += 1
        tokens_by_level[n["level"]] += n["token_count"]
    leaf_tokens = max(1, tokens_by_level.get(0, 0))
    top_lvl = t_obj["levels"] - 1
    top_tokens = tokens_by_level.get(top_lvl, leaf_tokens)
    root_keywords = sorted({kw for rid in t_obj["root_ids"] for kw in t_obj["nodes"][rid]["keywords"]})
    return {
        "levels": t_obj["levels"],
        "node_count": t_obj["node_count"],
        "leaf_count": t_obj["leaf_count"],
        "counts_by_level": {str(k): v for k, v in sorted(by_level.items())},
        "tokens_by_level": {str(k): v for k, v in sorted(tokens_by_level.items())},
        "root_compression_ratio": round(top_tokens / leaf_tokens, 4),
        "root_keywords": root_keywords,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_tree":
            result = build_tree(
                text=args.get("text"),
                sections=args.get("sections"),
                chunk_tokens=int(args.get("chunk_tokens", 80)),
                branch_factor=int(args.get("branch_factor", 3)),
                summary_sentences=int(args.get("summary_sentences", 2)),
                max_levels=int(args.get("max_levels", 5)),
            )
        elif tool_name == "retrieve_coarse_to_fine":
            result = retrieve_coarse_to_fine(
                args["query"],
                tree=args.get("tree"),
                text=args.get("text"),
                sections=args.get("sections"),
                token_budget=int(args.get("token_budget", 120)),
                beam_width=int(args.get("beam_width", 2)),
                chunk_tokens=int(args.get("chunk_tokens", 80)),
                branch_factor=int(args.get("branch_factor", 3)),
            )
        elif tool_name == "summarize_level":
            result = summarize_level(
                level=int(args.get("level", 1)),
                text=args.get("text"),
                sections=args.get("sections"),
                chunk_tokens=int(args.get("chunk_tokens", 80)),
                branch_factor=int(args.get("branch_factor", 3)),
            )
        elif tool_name == "flatten_tree":
            result = flatten_tree(
                text=args.get("text"),
                sections=args.get("sections"),
                chunk_tokens=int(args.get("chunk_tokens", 80)),
                branch_factor=int(args.get("branch_factor", 3)),
            )
        elif tool_name == "tree_stats":
            result = tree_stats(
                text=args.get("text"),
                sections=args.get("sections"),
                chunk_tokens=int(args.get("chunk_tokens", 80)),
                branch_factor=int(args.get("branch_factor", 3)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Hierarchical summary tree memory index")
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
