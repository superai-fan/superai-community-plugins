"""Pure-stdlib note and knowledge citation-graph analyzer."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-citation-graph-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_pagerank",
        "description": "Compute iterative PageRank scores over directed citation edges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "citations": {"type": "array", "items": {"type": "object"}},
                "damping": {"type": "number"},
                "iterations": {"type": "integer"},
                "top_k": {"type": "integer"},
            },
            "required": ["citations"],
        },
    },
    {
        "name": "compute_hits",
        "description": "Compute normalized HITS-lite hub and authority scores over citations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "citations": {"type": "array", "items": {"type": "object"}},
                "iterations": {"type": "integer"},
                "top_k": {"type": "integer"},
            },
            "required": ["citations"],
        },
    },
    {
        "name": "find_cocitations",
        "description": "Find source pairs frequently co-cited together by the same downstream notes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "citations": {"type": "array", "items": {"type": "object"}},
                "min_count": {"type": "integer"},
                "top_k": {"type": "integer"},
            },
            "required": ["citations"],
        },
    },
    {
        "name": "detect_cycles",
        "description": "Detect self-citations and directed circular citation loops.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "citations": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["citations"],
        },
    },
    {
        "name": "rank_foundational",
        "description": "Rank foundational knowledge sources by combined PageRank, HITS authority, and in-degree.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "citations": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer"},
            },
            "required": ["citations"],
        },
    },
]


def _parse_citations(citations: list[dict[str, Any]]) -> tuple[list[tuple[str, str]], list[str]]:
    """Validate and deduplicate directed (citing, cited) citation edges."""
    if not isinstance(citations, list) or not citations:
        raise ValueError("citations must be a non-empty list")
    edge_set: set[tuple[str, str]] = set()
    node_set: set[str] = set()
    for idx, raw in enumerate(citations):
        if isinstance(raw, (list, tuple)) and len(raw) == 2:
            src, dst = str(raw[0]).strip(), str(raw[1]).strip()
        elif isinstance(raw, dict):
            src = str(raw.get("src", raw.get("from", raw.get("citing", "")))).strip()
            dst = str(raw.get("dst", raw.get("to", raw.get("cited", "")))).strip()
        else:
            raise ValueError(f"Citation entry {idx} must be an object or 2-element array")
        if not src or not dst:
            raise ValueError(f"Citation entry {idx} requires non-empty src and dst")
        edge_set.add((src, dst))
        node_set.add(src)
        node_set.add(dst)
    return sorted(edge_set), sorted(node_set)


def compute_pagerank(
    citations: list[dict[str, Any]],
    damping: float = 0.85,
    iterations: int = 40,
    top_k: int = 10,
) -> dict[str, Any]:
    """Compute directed PageRank with dangling mass redistribution."""
    if not (0.0 < damping < 1.0):
        raise ValueError("damping must be strictly between 0 and 1")
    if iterations < 1 or iterations > 200:
        raise ValueError("iterations must be between 1 and 200")
    edges, nodes = _parse_citations(citations)
    n = len(nodes)
    out_adj: dict[str, list[str]] = defaultdict(list)
    for src, dst in edges:
        out_adj[src].append(dst)

    scores = {u: 1.0 / n for u in nodes}
    base = (1.0 - damping) / n
    for _ in range(iterations):
        dangling = sum(scores[u] for u in nodes if not out_adj[u])
        nxt = {u: base + damping * (dangling / n) for u in nodes}
        for src in nodes:
            nbrs = out_adj[src]
            if nbrs:
                share = damping * scores[src] / len(nbrs)
                for dst in nbrs:
                    nxt[dst] += share
        scores = nxt

    ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))[: max(1, int(top_k))]
    return {
        "node_count": n,
        "edge_count": len(edges),
        "damping": damping,
        "iterations": iterations,
        "scores": {u: round(s, 6) for u, s in sorted(scores.items())},
        "top_nodes": [{"rank": i, "id": u, "pagerank": round(s, 6)} for i, (u, s) in enumerate(ranked, start=1)],
    }


def compute_hits(
    citations: list[dict[str, Any]],
    iterations: int = 30,
    top_k: int = 10,
) -> dict[str, Any]:
    """Compute normalized HITS-lite hub and authority scores."""
    if iterations < 1 or iterations > 200:
        raise ValueError("iterations must be between 1 and 200")
    edges, nodes = _parse_citations(citations)
    in_adj: dict[str, list[str]] = defaultdict(list)
    out_adj: dict[str, list[str]] = defaultdict(list)
    for src, dst in edges:
        out_adj[src].append(dst)
        in_adj[dst].append(src)

    hub = {u: 1.0 for u in nodes}
    auth = {u: 1.0 for u in nodes}
    for _ in range(iterations):
        new_auth = {u: sum(hub[s] for s in in_adj[u]) for u in nodes}
        norm_a = math.sqrt(sum(v * v for v in new_auth.values())) or 1.0
        auth = {u: v / norm_a for u, v in new_auth.items()}

        new_hub = {u: sum(auth[d] for d in out_adj[u]) for u in nodes}
        norm_h = math.sqrt(sum(v * v for v in new_hub.values())) or 1.0
        hub = {u: v / norm_h for u, v in new_hub.items()}

    limit = max(1, int(top_k))
    top_auth = sorted(auth.items(), key=lambda x: (-x[1], x[0]))[:limit]
    top_hubs = sorted(hub.items(), key=lambda x: (-x[1], x[0]))[:limit]
    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "authorities": [{"rank": i, "id": u, "authority": round(s, 6)} for i, (u, s) in enumerate(top_auth, start=1)],
        "hubs": [{"rank": i, "id": u, "hub": round(s, 6)} for i, (u, s) in enumerate(top_hubs, start=1)],
        "scores": {u: {"authority": round(auth[u], 6), "hub": round(hub[u], 6)} for u in nodes},
    }


def find_cocitations(
    citations: list[dict[str, Any]],
    min_count: int = 1,
    top_k: int = 15,
) -> dict[str, Any]:
    """Find source pairs co-cited by the same downstream citing notes."""
    edges, _ = _parse_citations(citations)
    cited_by: dict[str, set[str]] = defaultdict(set)
    out_groups: dict[str, list[str]] = defaultdict(list)
    for src, dst in edges:
        cited_by[dst].add(src)
        out_groups[src].append(dst)

    pair_counts: Counter[tuple[str, str]] = Counter()
    for _, dsts in out_groups.items():
        uniq = sorted(set(dsts))
        for i in range(len(uniq)):
            for j in range(i + 1, len(uniq)):
                pair_counts[(uniq[i], uniq[j])] += 1

    rows = []
    for (a, b), cnt in pair_counts.items():
        if cnt < max(1, int(min_count)):
            continue
        denom = math.sqrt(len(cited_by[a]) * len(cited_by[b])) or 1.0
        rows.append({
            "pair": [a, b],
            "cocitation_count": cnt,
            "cosine_similarity": round(cnt / denom, 4),
            "shared_citers": sorted(cited_by[a].intersection(cited_by[b])),
        })
    rows.sort(key=lambda r: (-r["cocitation_count"], -r["cosine_similarity"], r["pair"]))
    return {
        "pair_count": len(rows),
        "cocitations": rows[: max(1, int(top_k))],
    }


def detect_cycles(citations: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect self-citations and directed circular citation loops."""
    edges, nodes = _parse_citations(citations)
    out_adj: dict[str, list[str]] = defaultdict(list)
    self_citations = []
    for src, dst in edges:
        if src == dst:
            self_citations.append(src)
        else:
            out_adj[src].append(dst)

    color: dict[str, int] = {u: 0 for u in nodes}
    stack: list[str] = []
    pos: dict[str, int] = {}
    cycles: list[list[str]] = []
    seen_sigs: set[tuple[str, ...]] = set()

    def dfs(u: str) -> None:
        color[u] = 1
        pos[u] = len(stack)
        stack.append(u)
        for v in sorted(out_adj.get(u, ())):
            if color[v] == 0:
                dfs(v)
            elif color[v] == 1:
                cyc = stack[pos[v] :]
                mi = cyc.index(min(cyc))
                sig = tuple(cyc[mi:] + cyc[:mi])
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    cycles.append(list(sig))
        stack.pop()
        pos.pop(u, None)
        color[u] = 2

    for u in nodes:
        if color[u] == 0:
            dfs(u)

    return {
        "acyclic": not self_citations and not cycles,
        "self_citation_count": len(self_citations),
        "cycle_count": len(cycles),
        "self_citations": sorted(self_citations),
        "cycles": cycles,
    }


def rank_foundational(
    citations: list[dict[str, Any]],
    top_k: int = 10,
) -> dict[str, Any]:
    """Rank foundational sources combining PageRank, HITS authority, and normalized in-degree."""
    edges, nodes = _parse_citations(citations)
    pr = compute_pagerank(citations, top_k=len(nodes))["scores"]
    hits = compute_hits(citations, top_k=len(nodes))["scores"]
    in_deg = Counter(dst for _, dst in edges)
    out_deg = Counter(src for src, _ in edges)
    max_pr = max(pr.values()) or 1.0
    max_auth = max(v["authority"] for v in hits.values()) or 1.0
    max_in = max(in_deg.values()) if in_deg else 1

    rows = []
    for u in nodes:
        pr_n = pr[u] / max_pr
        au_n = hits[u]["authority"] / max_auth
        in_n = in_deg.get(u, 0) / max_in
        combined = 0.45 * pr_n + 0.35 * au_n + 0.20 * in_n
        rows.append({
            "id": u,
            "foundational_score": round(combined, 4),
            "pagerank": pr[u],
            "authority": hits[u]["authority"],
            "hub": hits[u]["hub"],
            "in_degree": in_deg.get(u, 0),
            "out_degree": out_deg.get(u, 0),
        })
    rows.sort(key=lambda r: (-r["foundational_score"], -r["in_degree"], r["id"]))
    trimmed = rows[: max(1, int(top_k))]
    for rank, item in enumerate(trimmed, start=1):
        item["rank"] = rank
    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "ranked": trimmed,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compute_pagerank":
            result = compute_pagerank(
                args["citations"],
                damping=float(args.get("damping", 0.85)),
                iterations=int(args.get("iterations", 40)),
                top_k=int(args.get("top_k", 10)),
            )
        elif tool_name == "compute_hits":
            result = compute_hits(
                args["citations"],
                iterations=int(args.get("iterations", 30)),
                top_k=int(args.get("top_k", 10)),
            )
        elif tool_name == "find_cocitations":
            result = find_cocitations(
                args["citations"],
                min_count=int(args.get("min_count", 1)),
                top_k=int(args.get("top_k", 15)),
            )
        elif tool_name == "detect_cycles":
            result = detect_cycles(args["citations"])
        elif tool_name == "rank_foundational":
            result = rank_foundational(args["citations"], top_k=int(args.get("top_k", 10)))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Knowledge citation-graph analyzer")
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
