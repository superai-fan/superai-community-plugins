"""Pure-stdlib cross-document shared-concept linker and bridge-term analyzer."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict, deque
from typing import Any

PLUGIN_ID = "superai-concept-map-bridge"

_STOPWORDS: frozenset[str] = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is",
    "it", "of", "on", "or", "that", "the", "to", "was", "were", "with", "this",
    "into", "over", "under", "using", "uses", "use", "can", "will", "not", "all",
})
_SEG_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+|[A-Za-z0-9_]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_concept_matrix",
        "description": "Extract EN+CJK concepts and return the sparse document-concept bipartite matrix summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "min_df": {"type": "integer"},
                "top_k": {"type": "integer"},
            },
            "required": ["documents"],
        },
    },
    {
        "name": "find_bridge_concepts",
        "description": "Rank shared concepts bridging multiple documents or distinct topic clusters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer"},
            },
            "required": ["documents"],
        },
    },
    {
        "name": "link_documents",
        "description": "Compute cross-document links ranked by shared concepts and Jaccard overlap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "min_shared": {"type": "integer"},
                "top_k": {"type": "integer"},
            },
            "required": ["documents"],
        },
    },
    {
        "name": "topic_coverage",
        "description": "Evaluate how thoroughly the document corpus covers a target list of concepts/topics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "topics": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["documents", "topics"],
        },
    },
    {
        "name": "suggest_reading_path",
        "description": "Find the shortest concept-bridging reading path between two documents.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "start_id": {"type": "string"},
                "end_id": {"type": "string"},
                "min_shared": {"type": "integer"},
            },
            "required": ["documents", "start_id", "end_id"],
        },
    },
]


def _extract_concepts(text: str, extra_terms: list[str] | None = None) -> set[str]:
    """Extract normalized EN words and CJK bigrams/phrases as concepts."""
    out: set[str] = set()
    for seg in _SEG_RE.findall(str(text or "")):
        if "\u3400" <= seg[0] <= "\u9fff":
            if len(seg) == 1:
                out.add(seg)
            else:
                for i in range(len(seg) - 1):
                    out.add(seg[i : i + 2])
        else:
            w = seg.lower()
            if len(w) >= 2 and w not in _STOPWORDS:
                out.add(w)
    for t in (extra_terms or []):
        ct = str(t).strip().lower()
        if ct:
            out.add(ct)
    return out


def _index_docs(documents: list[dict[str, Any]]) -> dict[str, Any]:
    """Build document-concept and concept-document bipartite mappings."""
    if not isinstance(documents, list) or not documents:
        raise ValueError("documents must be a non-empty list")
    doc_concepts: dict[str, set[str]] = {}
    concept_docs: dict[str, set[str]] = defaultdict(set)
    doc_clusters: dict[str, str] = {}
    doc_titles: dict[str, str] = {}

    for idx, raw in enumerate(documents):
        if not isinstance(raw, dict):
            raise ValueError(f"Document at index {idx} must be an object")
        did = str(raw.get("id", f"doc-{idx + 1}")).strip()
        if not did or did in doc_concepts:
            raise ValueError(f"Invalid or duplicate document id: {did!r}")
        title = str(raw.get("title", did) or did).strip()
        text = str(raw.get("text", raw.get("content", "")) or "")
        tags = raw.get("tags", []) if isinstance(raw.get("tags", []), list) else []
        cluster = str(raw.get("cluster", raw.get("topic", "default")) or "default").strip().lower()
        concepts = _extract_concepts(f"{title} {text}", extra_terms=[str(x) for x in tags])
        doc_concepts[did] = concepts
        doc_clusters[did] = cluster
        doc_titles[did] = title
        for c in concepts:
            concept_docs[c].add(did)

    return {
        "doc_concepts": doc_concepts,
        "concept_docs": dict(concept_docs),
        "doc_clusters": doc_clusters,
        "doc_titles": doc_titles,
        "doc_count": len(doc_concepts),
    }


def build_concept_matrix(
    documents: list[dict[str, Any]],
    min_df: int = 1,
    top_k: int = 20,
) -> dict[str, Any]:
    """Build and summarize the doc-term bipartite matrix."""
    idx = _index_docs(documents)
    cd = idx["concept_docs"]
    kept = [
        {"concept": c, "doc_freq": len(docs), "docs": sorted(docs)}
        for c, docs in cd.items()
        if len(docs) >= max(1, int(min_df))
    ]
    kept.sort(key=lambda r: (-r["doc_freq"], r["concept"]))
    total_edges = sum(len(v) for v in idx["doc_concepts"].values())
    return {
        "doc_count": idx["doc_count"],
        "concept_count": len(cd),
        "filtered_concept_count": len(kept),
        "bipartite_edges": total_edges,
        "avg_concepts_per_doc": round(total_edges / idx["doc_count"], 2),
        "top_concepts": kept[: max(1, int(top_k))],
    }


def find_bridge_concepts(
    documents: list[dict[str, Any]],
    top_k: int = 15,
) -> dict[str, Any]:
    """Rank bridge concepts that connect multiple documents and distinct topic clusters."""
    idx = _index_docs(documents)
    n_docs = idx["doc_count"]
    all_clusters = set(idx["doc_clusters"].values())
    max_clusters = max(1, len(all_clusters))
    rows = []
    for concept, docs in idx["concept_docs"].items():
        if len(docs) < 2:
            continue
        clusters = sorted({idx["doc_clusters"][d] for d in docs})
        # Favor concepts spanning multiple clusters without being universally present in every doc.
        df_ratio = len(docs) / n_docs
        specificity = 1.0 - max(0.0, df_ratio - 0.5)
        spread = len(clusters) / max_clusters
        bridge_score = spread * math.log1p(len(docs)) * specificity
        rows.append({
            "concept": concept,
            "bridge_score": round(bridge_score, 4),
            "doc_freq": len(docs),
            "cluster_count": len(clusters),
            "clusters": clusters,
            "documents": sorted(docs),
        })
    rows.sort(key=lambda r: (-r["bridge_score"], -r["cluster_count"], r["concept"]))
    return {
        "doc_count": n_docs,
        "cluster_count": len(all_clusters),
        "bridge_count": len(rows),
        "bridges": rows[: max(1, int(top_k))],
    }


def link_documents(
    documents: list[dict[str, Any]],
    min_shared: int = 1,
    top_k: int = 20,
) -> dict[str, Any]:
    """Build cross-document links ranked by shared concepts and Jaccard similarity."""
    idx = _index_docs(documents)
    doc_ids = sorted(idx["doc_concepts"].keys())
    links = []
    for i in range(len(doc_ids)):
        a = doc_ids[i]
        ca = idx["doc_concepts"][a]
        for j in range(i + 1, len(doc_ids)):
            b = doc_ids[j]
            cb = idx["doc_concepts"][b]
            shared = sorted(ca.intersection(cb))
            if len(shared) < max(1, int(min_shared)):
                continue
            union_len = len(ca.union(cb)) or 1
            links.append({
                "pair": [a, b],
                "shared_count": len(shared),
                "jaccard": round(len(shared) / union_len, 4),
                "cross_cluster": idx["doc_clusters"][a] != idx["doc_clusters"][b],
                "shared_concepts": shared[:10],
            })
    links.sort(key=lambda r: (-r["jaccard"], -r["shared_count"], r["pair"]))
    return {
        "doc_count": len(doc_ids),
        "link_count": len(links),
        "links": links[: max(1, int(top_k))],
    }


def topic_coverage(
    documents: list[dict[str, Any]],
    topics: list[str],
) -> dict[str, Any]:
    """Measure how thoroughly the document corpus covers each requested topic."""
    if not isinstance(topics, list) or not topics:
        raise ValueError("topics must be a non-empty list")
    idx = _index_docs(documents)
    details = []
    covered = 0
    for raw_t in topics:
        topic = str(raw_t).strip().lower()
        if not topic:
            continue
        matched_docs = sorted(
            did for did, concepts in idx["doc_concepts"].items()
            if topic in concepts
        )
        if matched_docs:
            covered += 1
        details.append({
            "topic": topic,
            "covered": bool(matched_docs),
            "doc_count": len(matched_docs),
            "documents": matched_docs,
        })
    total = len(details)
    return {
        "total_topics": total,
        "covered_topics": covered,
        "coverage_ratio": round(covered / total, 4) if total else 0.0,
        "missing_topics": [d["topic"] for d in details if not d["covered"]],
        "details": details,
    }


def suggest_reading_path(
    documents: list[dict[str, Any]],
    start_id: str,
    end_id: str,
    min_shared: int = 1,
) -> dict[str, Any]:
    """Find the shortest concept-bridging reading path between two documents via BFS."""
    idx = _index_docs(documents)
    sid = str(start_id).strip()
    eid = str(end_id).strip()
    if sid not in idx["doc_concepts"] or eid not in idx["doc_concepts"]:
        raise ValueError("start_id and end_id must exist in documents")
    if sid == eid:
        return {"found": True, "hops": 0, "path": [sid], "bridges": []}

    links = link_documents(documents, min_shared=min_shared, top_k=10000)["links"]
    adj: dict[str, list[tuple[str, list[str]]]] = defaultdict(list)
    for lk in links:
        a, b = lk["pair"]
        adj[a].append((b, lk["shared_concepts"]))
        adj[b].append((a, lk["shared_concepts"]))
    for k in list(adj.keys()):
        adj[k].sort(key=lambda item: (-len(item[1]), item[0]))

    queue: deque[tuple[str, list[str], list[dict[str, Any]]]] = deque([(sid, [sid], [])])
    visited = {sid}
    while queue:
        cur, path, hops = queue.popleft()
        for nxt, shared in adj.get(cur, ()):
            if nxt in visited:
                continue
            step = {"from": cur, "to": nxt, "via_concepts": shared[:5]}
            new_path = path + [nxt]
            new_hops = hops + [step]
            if nxt == eid:
                return {"found": True, "hops": len(new_hops), "path": new_path, "bridges": new_hops}
            visited.add(nxt)
            queue.append((nxt, new_path, new_hops))
    return {"found": False, "hops": None, "path": [], "bridges": []}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_concept_matrix":
            result = build_concept_matrix(
                args["documents"],
                min_df=int(args.get("min_df", 1)),
                top_k=int(args.get("top_k", 20)),
            )
        elif tool_name == "find_bridge_concepts":
            result = find_bridge_concepts(args["documents"], top_k=int(args.get("top_k", 15)))
        elif tool_name == "link_documents":
            result = link_documents(
                args["documents"],
                min_shared=int(args.get("min_shared", 1)),
                top_k=int(args.get("top_k", 20)),
            )
        elif tool_name == "topic_coverage":
            result = topic_coverage(args["documents"], args["topics"])
        elif tool_name == "suggest_reading_path":
            result = suggest_reading_path(
                args["documents"],
                args["start_id"],
                args["end_id"],
                min_shared=int(args.get("min_shared", 1)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Cross-document concept bridge analyzer")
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
