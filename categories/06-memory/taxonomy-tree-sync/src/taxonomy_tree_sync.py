"""Pure-stdlib hierarchical tag and memory taxonomy manager."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-taxonomy-tree-sync"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_tree",
        "description": "Validate taxonomy nodes for cycles, orphans, max depth violations, and duplicate labels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "items": {"type": "object"}},
                "max_depth": {"type": "integer"},
                "check_global_duplicates": {"type": "boolean"},
            },
            "required": ["nodes"],
        },
    },
    {
        "name": "find_lca",
        "description": "Compute ancestor paths and lowest common ancestor for a list of node IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "items": {"type": "object"}},
                "node_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["nodes", "node_ids"],
        },
    },
    {
        "name": "rollup_counts",
        "description": "Compute direct and recursive subtree item count rollups for every taxonomy node.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "items": {"type": "object"}},
                "item_counts": {"type": "object"},
            },
            "required": ["nodes"],
        },
    },
    {
        "name": "apply_tree_ops",
        "description": "Apply reparent and merge operations on a taxonomy with cycle prevention and audit trail.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "items": {"type": "object"}},
                "operations": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["nodes", "operations"],
        },
    },
    {
        "name": "export_tree",
        "description": "Export a taxonomy as an indented text outline or nested JSON tree.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "items": {"type": "object"}},
                "format": {"type": "string", "enum": ["indented", "json"]},
                "include_counts": {"type": "boolean"},
            },
            "required": ["nodes"],
        },
    },
]


def _normalize_nodes(nodes: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Validate basic node fields and return an id-indexed node dictionary."""
    if not isinstance(nodes, list):
        raise ValueError("nodes must be a list")
    out: dict[str, dict[str, Any]] = {}
    for idx, raw in enumerate(nodes):
        if not isinstance(raw, dict):
            raise ValueError(f"Node at index {idx} must be an object")
        nid = str(raw.get("id", "")).strip()
        if not nid:
            raise ValueError(f"Node at index {idx} requires a non-empty 'id'")
        if nid in out:
            raise ValueError(f"Duplicate node id: {nid}")
        label = str(raw.get("label", raw.get("name", nid)) or nid).strip()
        parent_raw = raw.get("parent", raw.get("parent_id"))
        parent = str(parent_raw).strip() if parent_raw not in (None, "") else None
        count = max(0, int(raw.get("count", 0)))
        out[nid] = {
            "id": nid,
            "label": label,
            "parent": parent,
            "count": count,
        }
    return out


def _children_map(node_map: dict[str, dict[str, Any]]) -> dict[str | None, list[str]]:
    """Map each parent ID (or None for roots) to sorted child node IDs."""
    kids: dict[str | None, list[str]] = defaultdict(list)
    for nid, info in node_map.items():
        kids[info["parent"]].append(nid)
    for key in list(kids.keys()):
        kids[key].sort()
    return kids


def _detect_cycles_and_depths(node_map: dict[str, dict[str, Any]]) -> tuple[list[list[str]], dict[str, int]]:
    """Find directed cycles in parent pointers and compute depth for acyclic nodes."""
    cycles: list[list[str]] = []
    seen_cycle_sigs: set[tuple[str, ...]] = set()
    depths: dict[str, int] = {}

    for nid in sorted(node_map.keys()):
        path: list[str] = []
        pos_map: dict[str, int] = {}
        cur: str | None = nid
        hit_cycle = False
        while cur is not None and cur in node_map:
            if cur in pos_map:
                cyc = path[pos_map[cur] :]
                min_i = cyc.index(min(cyc))
                sig = tuple(cyc[min_i:] + cyc[:min_i])
                if sig not in seen_cycle_sigs:
                    seen_cycle_sigs.add(sig)
                    cycles.append(list(sig))
                hit_cycle = True
                break
            if cur in depths:
                break
            pos_map[cur] = len(path)
            path.append(cur)
            cur = node_map[cur]["parent"]

        if hit_cycle:
            continue
        base_depth = depths[cur] + 1 if (cur is not None and cur in depths) else 0
        for step, node_id in enumerate(reversed(path)):
            depths[node_id] = base_depth + step

    return cycles, depths


def validate_tree(
    nodes: list[dict[str, Any]],
    max_depth: int = 8,
    check_global_duplicates: bool = False,
) -> dict[str, Any]:
    """Validate taxonomy integrity for cycles, orphans, depth limit, and duplicate labels."""
    if max_depth < 0:
        raise ValueError("max_depth must be non-negative")
    node_map = _normalize_nodes(nodes)
    orphans: list[dict[str, str]] = []
    for nid, info in sorted(node_map.items()):
        p = info["parent"]
        if p is not None and p not in node_map:
            orphans.append({"id": nid, "missing_parent": p})

    cycles, depths = _detect_cycles_and_depths(node_map)
    depth_violations = [
        {"id": nid, "depth": d}
        for nid, d in sorted(depths.items())
        if d > max_depth
    ]

    dup_siblings: list[dict[str, Any]] = []
    by_parent_label: dict[tuple[str | None, str], list[str]] = defaultdict(list)
    global_labels: dict[str, list[str]] = defaultdict(list)
    for nid, info in sorted(node_map.items()):
        norm_label = info["label"].lower()
        by_parent_label[(info["parent"], norm_label)].append(nid)
        global_labels[norm_label].append(nid)

    for (parent, norm_label), ids in sorted(by_parent_label.items(), key=lambda x: (str(x[0][0]), x[0][1])):
        if len(ids) > 1:
            dup_siblings.append({"parent": parent, "label": norm_label, "node_ids": ids})

    dup_global: list[dict[str, Any]] = []
    if check_global_duplicates:
        for norm_label, ids in sorted(global_labels.items()):
            if len(ids) > 1:
                dup_global.append({"label": norm_label, "node_ids": ids})

    roots = sorted(nid for nid, info in node_map.items() if info["parent"] is None)
    valid = not (orphans or cycles or depth_violations or dup_siblings or dup_global)
    return {
        "valid": valid,
        "node_count": len(node_map),
        "root_count": len(roots),
        "roots": roots,
        "observed_max_depth": max(depths.values()) if depths else 0,
        "cycles": cycles,
        "orphans": orphans,
        "depth_violations": depth_violations,
        "duplicate_siblings": dup_siblings,
        "duplicate_global_labels": dup_global,
    }


def _ancestor_chain(node_map: dict[str, dict[str, Any]], node_id: str) -> list[str]:
    """Return root-to-node ancestor chain, raising on missing node or cycle."""
    if node_id not in node_map:
        raise ValueError(f"Node not found: {node_id}")
    chain: list[str] = []
    seen: set[str] = set()
    cur: str | None = node_id
    while cur is not None:
        if cur in seen:
            raise ValueError(f"Cycle detected involving node: {cur}")
        if cur not in node_map:
            raise ValueError(f"Orphan parent reference: {cur}")
        seen.add(cur)
        chain.append(cur)
        cur = node_map[cur]["parent"]
    chain.reverse()
    return chain


def find_lca(nodes: list[dict[str, Any]], node_ids: list[str]) -> dict[str, Any]:
    """Find the lowest common ancestor and root-to-node paths for given node IDs."""
    if not isinstance(node_ids, list) or len(node_ids) < 2:
        raise ValueError("node_ids must contain at least two node IDs")
    node_map = _normalize_nodes(nodes)
    paths = {str(nid): _ancestor_chain(node_map, str(nid)) for nid in node_ids}
    ordered_paths = list(paths.values())
    lca: str | None = None
    for idx in range(min(len(p) for p in ordered_paths)):
        candidate = ordered_paths[0][idx]
        if all(p[idx] == candidate for p in ordered_paths[1:]):
            lca = candidate
        else:
            break
    return {
        "node_ids": [str(nid) for nid in node_ids],
        "lca_id": lca,
        "lca_label": node_map[lca]["label"] if lca else None,
        "lca_depth": (ordered_paths[0].index(lca) if lca is not None else None),
        "paths": paths,
    }


def rollup_counts(
    nodes: list[dict[str, Any]],
    item_counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Aggregate direct and recursive subtree item counts per category node."""
    node_map = _normalize_nodes(nodes)
    cycles, depths = _detect_cycles_and_depths(node_map)
    if cycles:
        raise ValueError(f"Cannot rollup taxonomy with cycles: {cycles}")
    overrides = {str(k): max(0, int(v)) for k, v in (item_counts or {}).items()}
    kids = _children_map(node_map)
    memo: dict[str, int] = {}

    def total_for(nid: str) -> int:
        if nid in memo:
            return memo[nid]
        direct = overrides.get(nid, node_map[nid]["count"])
        total = direct + sum(total_for(ch) for ch in kids.get(nid, []))
        memo[nid] = total
        return total

    rollups: dict[str, dict[str, Any]] = {}
    for nid in sorted(node_map.keys()):
        direct = overrides.get(nid, node_map[nid]["count"])
        tot = total_for(nid)
        rollups[nid] = {
            "label": node_map[nid]["label"],
            "depth": depths.get(nid, 0),
            "direct_count": direct,
            "descendant_count": tot - direct,
            "total_count": tot,
            "child_count": len(kids.get(nid, [])),
        }
    root_total = sum(rollups[nid]["total_count"] for nid, info in node_map.items() if info["parent"] is None)
    return {
        "node_count": len(node_map),
        "root_total_count": root_total,
        "rollups": rollups,
    }


def apply_tree_ops(
    nodes: list[dict[str, Any]],
    operations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Apply audited reparent and merge operations while preventing cycles."""
    if not isinstance(operations, list):
        raise ValueError("operations must be a list")
    node_map = _normalize_nodes(nodes)
    audit: list[dict[str, Any]] = []

    for idx, op in enumerate(operations):
        if not isinstance(op, dict):
            raise ValueError(f"Operation {idx} must be an object")
        kind = str(op.get("op", "")).lower()
        if kind == "reparent":
            nid = str(op.get("node_id", "")).strip()
            new_p_raw = op.get("new_parent")
            new_parent = str(new_p_raw).strip() if new_p_raw not in (None, "") else None
            if nid not in node_map:
                raise ValueError(f"reparent node_id not found: {nid}")
            if new_parent is not None and new_parent not in node_map:
                raise ValueError(f"reparent new_parent not found: {new_parent}")
            if new_parent == nid:
                raise ValueError(f"Cannot reparent node '{nid}' to itself")
            old_parent = node_map[nid]["parent"]
            node_map[nid]["parent"] = new_parent
            cycles, _ = _detect_cycles_and_depths(node_map)
            if cycles:
                node_map[nid]["parent"] = old_parent
                raise ValueError(f"reparent would create a cycle: {cycles}")
            audit.append({"op": "reparent", "node_id": nid, "from": old_parent, "to": new_parent})
        elif kind == "merge":
            src_id = str(op.get("source_id", "")).strip()
            tgt_id = str(op.get("target_id", "")).strip()
            if src_id not in node_map or tgt_id not in node_map:
                raise ValueError("merge requires valid source_id and target_id")
            if src_id == tgt_id:
                raise ValueError("merge source_id and target_id must differ")
            tgt_anc = _ancestor_chain(node_map, tgt_id)
            if src_id in tgt_anc:
                raise ValueError("Cannot merge an ancestor into its own descendant")
            src_node = node_map.pop(src_id)
            node_map[tgt_id]["count"] += src_node["count"]
            moved_children = []
            for child_id, info in node_map.items():
                if info["parent"] == src_id:
                    info["parent"] = tgt_id
                    moved_children.append(child_id)
            audit.append({
                "op": "merge",
                "source_id": src_id,
                "target_id": tgt_id,
                "absorbed_count": src_node["count"],
                "reparented_children": sorted(moved_children),
            })
        else:
            raise ValueError(f"Unsupported tree operation: {kind!r}")

    out_nodes = [node_map[nid] for nid in sorted(node_map.keys())]
    return {
        "node_count": len(out_nodes),
        "operations_applied": len(audit),
        "audit": audit,
        "nodes": out_nodes,
    }


def export_tree(
    nodes: list[dict[str, Any]],
    fmt: str = "indented",
    include_counts: bool = True,
) -> dict[str, Any]:
    """Export the taxonomy tree as an indented outline or nested JSON structure."""
    if fmt not in ("indented", "json"):
        raise ValueError("format must be 'indented' or 'json'")
    check = validate_tree(nodes)
    if not check["valid"]:
        raise ValueError("Cannot export invalid taxonomy; fix cycles/orphans/duplicates first")
    node_map = _normalize_nodes(nodes)
    kids = _children_map(node_map)
    roll = rollup_counts(nodes)["rollups"]

    if fmt == "json":
        def build_obj(nid: str) -> dict[str, Any]:
            entry: dict[str, Any] = {
                "id": nid,
                "label": node_map[nid]["label"],
            }
            if include_counts:
                entry["direct_count"] = roll[nid]["direct_count"]
                entry["total_count"] = roll[nid]["total_count"]
            entry["children"] = [build_obj(ch) for ch in kids.get(nid, [])]
            return entry

        roots = [build_obj(r) for r in check["roots"]]
        return {"format": "json", "node_count": len(node_map), "tree": roots}

    lines: list[str] = []

    def render(nid: str, depth: int) -> None:
        indent = "  " * depth
        label = node_map[nid]["label"]
        if include_counts:
            lines.append(f"{indent}- {label} ({nid}) [direct={roll[nid]['direct_count']}, total={roll[nid]['total_count']}]")
        else:
            lines.append(f"{indent}- {label} ({nid})")
        for ch in kids.get(nid, []):
            render(ch, depth + 1)

    for root in check["roots"]:
        render(root, 0)
    return {"format": "indented", "node_count": len(node_map), "text": "\n".join(lines)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_tree":
            result = validate_tree(
                args["nodes"],
                max_depth=int(args.get("max_depth", 8)),
                check_global_duplicates=bool(args.get("check_global_duplicates", False)),
            )
        elif tool_name == "find_lca":
            result = find_lca(args["nodes"], args["node_ids"])
        elif tool_name == "rollup_counts":
            result = rollup_counts(args["nodes"], item_counts=args.get("item_counts"))
        elif tool_name == "apply_tree_ops":
            result = apply_tree_ops(args["nodes"], args["operations"])
        elif tool_name == "export_tree":
            result = export_tree(
                args["nodes"],
                fmt=str(args.get("format", "indented")),
                include_counts=bool(args.get("include_counts", True)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Hierarchical memory taxonomy manager")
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
