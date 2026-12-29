"""Pure-Python Weighted Quick-Union Disjoint-Set (DSU) equivalence linker."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict, deque
from typing import Any

PLUGIN_ID = "superai-union-find-cluster"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_clusters",
        "description": "Merge entities using weighted quick-union with path compression and return clusters.",
        "parameters": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "default": []},
                "merges": {"type": "array", "default": []},
            },
        },
    },
    {
        "name": "check_equivalence",
        "description": "Check pairwise equivalence and return the shortest merge-edge proof path.",
        "parameters": {
            "type": "object",
            "properties": {
                "merges": {"type": "array"},
                "queries": {"type": "array"},
            },
            "required": ["merges", "queries"],
        },
    },
    {
        "name": "rollback_replay",
        "description": "Execute interleaved union, snapshot, rollback, and query operations on a rollback DSU.",
        "parameters": {
            "type": "object",
            "properties": {
                "ops": {"type": "array"},
            },
            "required": ["ops"],
        },
    },
    {
        "name": "component_stats",
        "description": "Compute connected-component distribution, singleton ratio, and mega-cluster alerts.",
        "parameters": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "default": []},
                "merges": {"type": "array", "default": []},
                "giant_ratio_threshold": {"type": "number", "default": 0.6},
            },
        },
    },
    {
        "name": "explain_merge_tree",
        "description": "Return the rooted BFS merge-explanation tree for a given entity.",
        "parameters": {
            "type": "object",
            "properties": {
                "merges": {"type": "array"},
                "entity": {"type": "string"},
            },
            "required": ["merges", "entity"],
        },
    },
]


def _normalize_merge(raw: Any, idx: int) -> dict[str, Any]:
    if isinstance(raw, list) and len(raw) == 2:
        a, b = str(raw[0]).strip(), str(raw[1]).strip()
        reason, conf = "link", 1.0
    elif isinstance(raw, dict):
        a = str(raw.get("a", raw.get("src", ""))).strip()
        b = str(raw.get("b", raw.get("dst", ""))).strip()
        reason = str(raw.get("reason", "link")).strip() or "link"
        conf = float(raw.get("confidence", 1.0))
    else:
        raise ValueError(f"merges[{idx}] must be [a, b] or {{a, b, reason?, confidence?}}")
    if not a or not b:
        raise ValueError(f"merges[{idx}] requires non-empty endpoints")
    return {"a": a, "b": b, "reason": reason, "confidence": round(conf, 4)}


class _WeightedDSU:
    """Weighted quick-union DSU with path compression and merge audit log."""

    def __init__(self, compress: bool = True) -> None:
        self.compress = compress
        self.parent: dict[str, str] = {}
        self.size: dict[str, int] = {}
        self.edges: list[dict[str, Any]] = []
        self.adj: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.undo_stack: list[tuple[str, str, int, int] | None] = []
        self.merges_applied = 0
        self.redundant_merges = 0
        self.compression_steps = 0

    def ensure(self, node: str) -> None:
        if node not in self.parent:
            self.parent[node] = node
            self.size[node] = 1

    def find(self, node: str) -> str:
        self.ensure(node)
        if self.compress:
            root = node
            while self.parent[root] != root:
                root = self.parent[root]
            cur = node
            while self.parent[cur] != root:
                nxt = self.parent[cur]
                self.parent[cur] = root
                self.compression_steps += 1
                cur = nxt
            return root
        cur = node
        while self.parent[cur] != cur:
            cur = self.parent[cur]
        return cur

    def union(self, a: str, b: str, reason: str = "link", confidence: float = 1.0) -> bool:
        self.ensure(a)
        self.ensure(b)
        ra, rb = self.find(a), self.find(b)
        edge = {"a": a, "b": b, "reason": reason, "confidence": confidence}
        if ra == rb:
            self.redundant_merges += 1
            self.undo_stack.append(None)
            return False
        # Weighted union with lexicographic tie-break for deterministic roots.
        if self.size[ra] < self.size[rb] or (self.size[ra] == self.size[rb] and rb < ra):
            ra, rb = rb, ra
        self.undo_stack.append((rb, ra, self.size[ra], len(self.edges)))
        self.parent[rb] = ra
        self.size[ra] += self.size[rb]
        self.merges_applied += 1
        self.edges.append(edge)
        self.adj[a].append({"to": b, "reason": reason, "confidence": confidence})
        self.adj[b].append({"to": a, "reason": reason, "confidence": confidence})
        return True

    def rollback_to(self, checkpoint: int) -> int:
        reverted = 0
        while len(self.undo_stack) > checkpoint:
            entry = self.undo_stack.pop()
            if entry is None:
                self.redundant_merges = max(0, self.redundant_merges - 1)
                continue
            child, parent, old_size, _ = entry
            self.parent[child] = child
            self.size[parent] = old_size
            self.merges_applied -= 1
            if self.edges:
                edge = self.edges.pop()
                self.adj[edge["a"]].pop()
                self.adj[edge["b"]].pop()
            reverted += 1
        return reverted

    def components(self) -> dict[str, list[str]]:
        groups: dict[str, list[str]] = defaultdict(list)
        for node in sorted(self.parent.keys()):
            groups[self.find(node)].append(node)
        return dict(sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0])))

    def proof_path(self, start: str, goal: str) -> list[dict[str, Any]]:
        if start == goal:
            return []
        queue: deque[tuple[str, list[dict[str, Any]]]] = deque([(start, [])])
        visited = {start}
        while queue:
            cur, path = queue.popleft()
            for step in self.adj.get(cur, []):
                nxt = step["to"]
                if nxt in visited:
                    continue
                nxt_path = path + [{"from": cur, "to": nxt, "reason": step["reason"], "confidence": step["confidence"]}]
                if nxt == goal:
                    return nxt_path
                visited.add(nxt)
                queue.append((nxt, nxt_path))
        return []


def _build_dsu(nodes: Any, merges_raw: Any) -> _WeightedDSU:
    dsu = _WeightedDSU(compress=True)
    if isinstance(nodes, list):
        for n in nodes:
            s = str(n).strip()
            if s:
                dsu.ensure(s)
    if not isinstance(merges_raw, list):
        raise ValueError("merges must be a list")
    for idx, m_raw in enumerate(merges_raw):
        m = _normalize_merge(m_raw, idx)
        dsu.union(m["a"], m["b"], reason=m["reason"], confidence=m["confidence"])
    return dsu


def _tool_build_clusters(args: dict[str, Any]) -> dict[str, Any]:
    dsu = _build_dsu(args.get("nodes", []), args.get("merges", []))
    comps = dsu.components()
    return {
        "node_count": len(dsu.parent),
        "component_count": len(comps),
        "merges_applied": dsu.merges_applied,
        "redundant_merges": dsu.redundant_merges,
        "compression_steps": dsu.compression_steps,
        "clusters": [
            {"root": root, "size": len(members), "members": members}
            for root, members in comps.items()
        ],
    }


def _tool_check_equivalence(args: dict[str, Any]) -> dict[str, Any]:
    dsu = _build_dsu([], args.get("merges", []))
    queries = args.get("queries")
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    results = []
    for idx, q in enumerate(queries):
        if isinstance(q, list) and len(q) == 2:
            a, b = str(q[0]).strip(), str(q[1]).strip()
        elif isinstance(q, dict):
            a, b = str(q.get("a", "")).strip(), str(q.get("b", "")).strip()
        else:
            raise ValueError(f"queries[{idx}] must be [a, b] or {{a, b}}")
        ra, rb = dsu.find(a), dsu.find(b)
        equiv = ra == rb
        proof = dsu.proof_path(a, b) if equiv else []
        results.append({
            "a": a,
            "b": b,
            "equivalent": equiv,
            "root": ra if equiv else None,
            "hops": len(proof),
            "proof_path": proof,
        })
    return {"query_count": len(results), "results": results}


def _tool_rollback_replay(args: dict[str, Any]) -> dict[str, Any]:
    ops = args.get("ops")
    if not isinstance(ops, list) or not ops:
        raise ValueError("ops must be a non-empty list")
    dsu = _WeightedDSU(compress=False)
    snapshots: dict[str, int] = {}
    outputs: list[dict[str, Any]] = []
    for idx, op in enumerate(ops):
        if not isinstance(op, dict):
            raise ValueError(f"ops[{idx}] must be an object")
        kind = str(op.get("op", "")).lower()
        if kind == "union":
            merged = dsu.union(str(op["a"]), str(op["b"]), str(op.get("reason", "link")), float(op.get("confidence", 1.0)))
            outputs.append({"step": idx, "op": "union", "merged": merged, "components": len(dsu.components())})
        elif kind == "snapshot":
            snap_name = str(op["name"])
            snapshots[snap_name] = len(dsu.undo_stack)
            outputs.append({"step": idx, "op": "snapshot", "name": snap_name, "depth": snapshots[snap_name]})
        elif kind == "rollback":
            snap_name = str(op["name"])
            if snap_name not in snapshots:
                raise ValueError(f"unknown snapshot: {snap_name}")
            reverted = dsu.rollback_to(snapshots[snap_name])
            outputs.append({"step": idx, "op": "rollback", "name": snap_name, "reverted_merges": reverted, "components": len(dsu.components())})
        elif kind == "connected":
            a, b = str(op["a"]), str(op["b"])
            outputs.append({"step": idx, "op": "connected", "a": a, "b": b, "result": dsu.find(a) == dsu.find(b)})
        else:
            raise ValueError(f"unsupported op '{kind}'")
    return {
        "final_component_count": len(dsu.components()),
        "final_clusters": [{"root": r, "members": m} for r, m in dsu.components().items()],
        "trace": outputs,
    }


def _tool_component_stats(args: dict[str, Any]) -> dict[str, Any]:
    dsu = _build_dsu(args.get("nodes", []), args.get("merges", []))
    giant_th = float(args.get("giant_ratio_threshold", 0.6))
    comps = dsu.components()
    total_nodes = len(dsu.parent)
    sizes = [len(m) for m in comps.values()]
    size_hist = Counter(sizes)
    largest = max(sizes) if sizes else 0
    singletons = size_hist.get(1, 0)
    giant_ratio = round(largest / float(max(1, total_nodes)), 4) if total_nodes else 0.0
    avg_conf = round(sum(e["confidence"] for e in dsu.edges) / float(len(dsu.edges)), 4) if dsu.edges else 1.0
    return {
        "node_count": total_nodes,
        "component_count": len(comps),
        "singleton_count": singletons,
        "largest_component_size": largest,
        "giant_component_ratio": giant_ratio,
        "mega_cluster_warning": total_nodes >= 3 and giant_ratio >= giant_th,
        "avg_merge_confidence": avg_conf,
        "size_histogram": {str(k): v for k, v in sorted(size_hist.items())},
    }


def _tool_explain_merge_tree(args: dict[str, Any]) -> dict[str, Any]:
    dsu = _build_dsu([], args.get("merges", []))
    entity = str(args.get("entity", "")).strip()
    if not entity:
        raise ValueError("entity must be a non-empty string")
    root = dsu.find(entity)
    queue: deque[tuple[str, int]] = deque([(root, 0)])
    visited = {root}
    nodes_out: list[dict[str, Any]] = []
    tree_edges: list[dict[str, Any]] = []
    while queue:
        cur, depth = queue.popleft()
        nodes_out.append({"id": cur, "depth": depth})
        for step in dsu.adj.get(cur, []):
            nxt = step["to"]
            if nxt not in visited:
                visited.add(nxt)
                tree_edges.append({"parent": cur, "child": nxt, "reason": step["reason"], "confidence": step["confidence"]})
                queue.append((nxt, depth + 1))
    return {
        "entity": entity,
        "root": root,
        "component_size": len(nodes_out),
        "tree_nodes": nodes_out,
        "tree_edges": tree_edges,
    }


_HANDLERS = {
    "build_clusters": _tool_build_clusters,
    "check_equivalence": _tool_check_equivalence,
    "rollback_replay": _tool_rollback_replay,
    "component_stats": _tool_component_stats,
    "explain_merge_tree": _tool_explain_merge_tree,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Union-Find Equivalence Linker CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
