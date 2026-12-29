"""Docs Knowledge Graph & Orphan Page Finder (文档知识图谱与孤岛页面排查器).

Pure Python 3.12 standard-library plugin providing:
- Markdown relative-link and [[WikiLink]] graph extraction
- Pure-Python power-iteration PageRank hub scoring (dangling-node safe)
- Unreachable orphan, isolated node, and dead-end stub detection
- Color-coded Mermaid flowchart sitemap rendering
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import json
import posixpath
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wiki-orphan-graph"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_wiki_graph",
        "description": "Build a directed internal link graph from Markdown and [[WikiLink]] pages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["pages"],
        },
    },
    {
        "name": "rank_pages_pagerank",
        "description": "Rank wiki pages using pure-Python power-iteration PageRank.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pages": {"type": "array", "items": {"type": "object"}},
                "damping": {"type": "number", "default": 0.85},
                "iterations": {"type": "integer", "default": 40},
            },
            "required": ["pages"],
        },
    },
    {
        "name": "find_orphan_and_dead_ends",
        "description": "Identify unreachable orphan pages, isolated nodes, and dead-end stubs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pages": {"type": "array", "items": {"type": "object"}},
                "entry_paths": {"type": "array", "items": {"type": "string"}},
                "stub_max_chars": {"type": "integer", "default": 80},
            },
            "required": ["pages"],
        },
    },
    {
        "name": "render_sitemap_mermaid",
        "description": "Render a color-coded Mermaid knowledge-graph sitemap flowchart.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pages": {"type": "array", "items": {"type": "object"}},
                "direction": {"type": "string", "enum": ["LR", "TD"], "default": "LR"},
                "entry_paths": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["pages"],
        },
    },
]


def _norm_path(raw: str) -> str:
    cleaned = raw.replace("\\", "/").strip()
    norm = posixpath.normpath(cleaned)
    return norm.lstrip("./") if norm.startswith("./") else norm


def _safe_id(path: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", path) or "page"


def build_wiki_graph(pages: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract directed Markdown and [[WikiLink]] edges across wiki pages."""
    if not isinstance(pages, list) or not pages:
        raise ValueError("pages must be a non-empty list")

    nodes: list[str] = []
    titles: dict[str, str] = {}
    char_counts: dict[str, int] = {}
    path_lookup: dict[str, str] = {}
    title_lookup: dict[str, str] = {}

    for idx, page in enumerate(pages, start=1):
        p = _norm_path(str(page.get("path") or f"page-{idx}.md"))
        t = str(page.get("title") or posixpath.splitext(posixpath.basename(p))[0]).strip()
        md = str(page.get("markdown", ""))
        nodes.append(p)
        titles[p] = t
        char_counts[p] = len(md.strip())
        path_lookup[p.lower()] = p
        path_lookup[posixpath.splitext(p)[0].lower()] = p
        path_lookup[posixpath.basename(p).lower()] = p
        path_lookup[posixpath.splitext(posixpath.basename(p))[0].lower()] = p
        title_lookup[t.lower()] = p

    adj: dict[str, set[str]] = {n: set() for n in nodes}
    in_deg: dict[str, int] = {n: 0 for n in nodes}
    broken_links: list[dict[str, str]] = []

    for page in pages:
        src = _norm_path(str(page.get("path", "")))
        if src not in adj:
            continue
        md = str(page.get("markdown", ""))
        base_dir = posixpath.dirname(src)
        in_fence = False

        for line in md.splitlines():
            s = line.strip()
            if s.startswith("```") or s.startswith("~~~"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            clean = re.sub(r"`[^`]+`", "", line)

            # Standard Markdown links
            for m_md in re.finditer(r"(?<!!)\[[^\]]+\]\(([^)\s]+)\)", clean):
                raw_t = m_md.group(1).strip()
                low = raw_t.lower()
                if raw_t.startswith("#") or low.startswith(("https://", "http://", "mailto:", "javascript:", "data:")):
                    continue
                fp = raw_t.partition("#")[0]
                joined = _norm_path(posixpath.join(base_dir, fp) if base_dir else fp)
                target = path_lookup.get(joined.lower()) or path_lookup.get(fp.lower())
                if target:
                    if target != src:
                        adj[src].add(target)
                else:
                    broken_links.append({"source": src, "target": raw_t, "kind": "markdown"})

            # [[WikiLink]] references
            for m_wk in re.finditer(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]", clean):
                wk = m_wk.group(1).strip()
                target = title_lookup.get(wk.lower()) or path_lookup.get(wk.lower()) or path_lookup.get(f"{wk.lower()}.md")
                if target:
                    if target != src:
                        adj[src].add(target)
                else:
                    broken_links.append({"source": src, "target": wk, "kind": "wikilink"})

    edges: list[tuple[str, str]] = []
    for u, nbrs in adj.items():
        for v in sorted(nbrs):
            edges.append((u, v))
            in_deg[v] = in_deg.get(v, 0) + 1

    out_deg = {u: len(adj[u]) for u in nodes}
    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "nodes": nodes,
        "titles": titles,
        "char_counts": char_counts,
        "adjacency": {u: sorted(adj[u]) for u in nodes},
        "in_degree": in_deg,
        "out_degree": out_deg,
        "broken_links": broken_links,
    }


def rank_pages_pagerank(
    pages: list[dict[str, Any]],
    damping: float = 0.85,
    iterations: int = 40,
) -> dict[str, Any]:
    """Rank wiki pages using pure-Python power-iteration PageRank."""
    if not (0.1 <= damping <= 0.99):
        raise ValueError("damping must be between 0.1 and 0.99")
    if iterations <= 0:
        raise ValueError("iterations must be positive")

    graph = build_wiki_graph(pages)
    nodes = graph["nodes"]
    n = len(nodes)
    adj = graph["adjacency"]
    ranks = {u: 1.0 / n for u in nodes}

    for _ in range(iterations):
        new_ranks = {u: (1.0 - damping) / n for u in nodes}
        dangling_sum = sum(ranks[u] for u in nodes if not adj[u])
        dangling_share = damping * dangling_sum / n
        for u in nodes:
            new_ranks[u] += dangling_share
            if adj[u]:
                share = damping * ranks[u] / len(adj[u])
                for v in adj[u]:
                    new_ranks[v] += share
        ranks = new_ranks

    ranked = sorted(
        [
            {
                "path": u,
                "title": graph["titles"][u],
                "score": round(ranks[u], 5),
                "in_degree": graph["in_degree"][u],
                "out_degree": graph["out_degree"][u],
            }
            for u in nodes
        ],
        key=lambda x: x["score"],
        reverse=True,
    )
    return {
        "node_count": n,
        "damping": damping,
        "top_hub": ranked[0]["path"] if ranked else "",
        "rankings": ranked,
    }


def find_orphan_and_dead_ends(
    pages: list[dict[str, Any]],
    entry_paths: list[str] | None = None,
    stub_max_chars: int = 80,
) -> dict[str, Any]:
    """Identify unreachable orphans, isolated nodes, and dead-end stub pages."""
    graph = build_wiki_graph(pages)
    nodes = graph["nodes"]
    node_set = {n.lower(): n for n in nodes}

    if entry_paths:
        roots = [node_set[_norm_path(ep).lower()] for ep in entry_paths if _norm_path(ep).lower() in node_set]
    else:
        defaults = [n for n in nodes if posixpath.basename(n).lower() in ("index.md", "readme.md", "home.md")]
        roots = defaults if defaults else nodes[:1]

    visited = set(roots)
    q = deque(roots)
    while q:
        cur = q.popleft()
        for nxt in graph["adjacency"].get(cur, []):
            if nxt not in visited:
                visited.add(nxt)
                q.append(nxt)

    orphans = sorted(n for n in nodes if n not in visited)
    isolated = sorted(n for n in nodes if graph["in_degree"][n] == 0 and graph["out_degree"][n] == 0)
    dead_ends = sorted(n for n in nodes if graph["out_degree"][n] == 0)
    stubs = sorted(n for n in nodes if graph["char_counts"][n] <= stub_max_chars)

    return {
        "entry_paths": roots,
        "total_pages": len(nodes),
        "reachable_count": len(visited),
        "orphan_pages": orphans,
        "isolated_pages": isolated,
        "dead_end_pages": dead_ends,
        "stub_pages": stubs,
        "broken_link_count": len(graph["broken_links"]),
        "broken_links": graph["broken_links"],
    }


def render_sitemap_mermaid(
    pages: list[dict[str, Any]],
    direction: str = "LR",
    entry_paths: list[str] | None = None,
) -> dict[str, Any]:
    """Render a color-coded Mermaid knowledge-graph sitemap."""
    if direction not in ("LR", "TD"):
        raise ValueError(f"Unsupported direction: {direction}")
    graph = build_wiki_graph(pages)
    diag = find_orphan_and_dead_ends(pages, entry_paths=entry_paths)
    pr = rank_pages_pagerank(pages)
    hub_path = pr["top_hub"]
    orphan_set = set(diag["orphan_pages"])
    dead_set = set(diag["dead_end_pages"])

    lines = [
        f"flowchart {direction}",
        "  classDef hub fill:#dbeafe,stroke:#1d4ed8,color:#1e3a8a",
        "  classDef orphan fill:#fee2e2,stroke:#b91c1c,color:#7f1d1d",
        "  classDef deadend fill:#fef3c7,stroke:#b45309,color:#78350f",
        "  classDef normal fill:#f8fafc,stroke:#475569,color:#0f172a",
    ]
    for node in graph["nodes"]:
        nid = _safe_id(node)
        lbl = graph["titles"][node].replace('"', "'")
        if node in orphan_set:
            cls = "orphan"
        elif node == hub_path:
            cls = "hub"
        elif node in dead_set:
            cls = "deadend"
        else:
            cls = "normal"
        lines.append(f'  {nid}["{lbl}"]:::{cls}')

    for src, nbrs in graph["adjacency"].items():
        s_id = _safe_id(src)
        for dst in nbrs:
            lines.append(f"  {s_id} --> {_safe_id(dst)}")

    return {
        "node_count": graph["node_count"],
        "edge_count": graph["edge_count"],
        "mermaid": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "build_wiki_graph":
        return build_wiki_graph(pages=args.get("pages", []))
    if name == "rank_pages_pagerank":
        return rank_pages_pagerank(
            pages=args.get("pages", []),
            damping=float(args.get("damping", 0.85)),
            iterations=int(args.get("iterations", 40)),
        )
    if name == "find_orphan_and_dead_ends":
        return find_orphan_and_dead_ends(
            pages=args.get("pages", []),
            entry_paths=args.get("entry_paths"),
            stub_max_chars=int(args.get("stub_max_chars", 80)),
        )
    if name == "render_sitemap_mermaid":
        return render_sitemap_mermaid(
            pages=args.get("pages", []),
            direction=args.get("direction", "LR"),
            entry_paths=args.get("entry_paths"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Docs Knowledge Graph & Orphan Page Finder CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
