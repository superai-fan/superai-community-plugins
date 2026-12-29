"""Pure-Python 3.12 stdlib entity-relation knowledge graph with BFS and Mermaid export."""

from __future__ import annotations

import argparse
from collections import deque
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import time
from typing import Any

PLUGIN_ID = "superai-project-kg-builder"
DEFAULT_NAMESPACE = "default"

_ID_CLEAN_RE = re.compile(r"[^a-z0-9\u4e00-\u9fff]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "kg_upsert_triple",
        "description": "Upsert a (subject, predicate, object) triple and auto-create entity nodes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "minLength": 1},
                "predicate": {"type": "string", "minLength": 1},
                "object": {"type": "string", "minLength": 1},
                "subject_type": {"type": "string", "default": "entity"},
                "object_type": {"type": "string", "default": "entity"},
                "weight": {"type": "number", "default": 1.0},
                "properties": {"type": "object"},
                "source": {"type": "string"},
                "namespace": {"type": "string", "default": DEFAULT_NAMESPACE},
                "db_path": {"type": "string"},
            },
            "required": ["subject", "predicate", "object"],
        },
    },
    {
        "name": "kg_query_hops",
        "description": "BFS multi-hop traversal from a seed entity returning reachable nodes, edges, and paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entity": {"type": "string", "minLength": 1},
                "max_hops": {"type": "integer", "minimum": 1, "maximum": 6, "default": 2},
                "direction": {"type": "string", "enum": ["out", "in", "both"], "default": "both"},
                "predicate_filter": {"type": "array", "items": {"type": "string"}},
                "namespace": {"type": "string", "default": DEFAULT_NAMESPACE},
                "db_path": {"type": "string"},
            },
            "required": ["entity"],
        },
    },
    {
        "name": "kg_export_mermaid",
        "description": "Export the full knowledge graph or a multi-hop subgraph as Mermaid flowchart LR syntax.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "string"},
                "max_hops": {"type": "integer", "minimum": 1, "maximum": 6, "default": 2},
                "direction": {"type": "string", "enum": ["out", "in", "both"], "default": "both"},
                "namespace": {"type": "string", "default": DEFAULT_NAMESPACE},
                "db_path": {"type": "string"},
            },
        },
    },
    {
        "name": "kg_export_json",
        "description": "Export all entities and triples in a namespace as a portable JSON object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string", "default": DEFAULT_NAMESPACE},
                "db_path": {"type": "string"},
            },
        },
    },
]


def _default_db_path() -> str:
    return str(Path(tempfile.gettempdir()) / "superai_project_kg.sqlite3")


def _normalize_id(label: str) -> str:
    cleaned = _ID_CLEAN_RE.sub("_", label.strip().lower()).strip("_")
    if not cleaned:
        raise ValueError(f"cannot derive entity id from: {label!r}")
    return cleaned


def _mermaid_escape(text: str) -> str:
    return text.replace("\\", " ").replace('"', "'").replace("\n", " ").strip()


def _connect(db_path: str | None) -> sqlite3.Connection:
    resolved = db_path if db_path else _default_db_path()
    if resolved != ":memory:":
        Path(resolved).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.Connection(resolved)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS entities (
            namespace TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            label TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            updated_at REAL NOT NULL,
            PRIMARY KEY (namespace, entity_id)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS triples (
            namespace TEXT NOT NULL,
            subject_id TEXT NOT NULL,
            predicate TEXT NOT NULL,
            object_id TEXT NOT NULL,
            weight REAL NOT NULL,
            properties_json TEXT NOT NULL,
            source TEXT,
            updated_at REAL NOT NULL,
            PRIMARY KEY (namespace, subject_id, predicate, object_id)
        )
        """
    )
    return conn


def _upsert_entity(
    conn: sqlite3.Connection,
    namespace: str,
    label: str,
    entity_type: str,
    now_ts: float,
) -> str:
    entity_id = _normalize_id(label)
    conn.execute(
        """
        INSERT INTO entities (namespace, entity_id, label, entity_type, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(namespace, entity_id) DO UPDATE SET
            label = excluded.label,
            entity_type = CASE
                WHEN excluded.entity_type != 'entity' THEN excluded.entity_type
                ELSE entities.entity_type
            END,
            updated_at = excluded.updated_at
        """,
        (namespace, entity_id, label.strip(), entity_type.strip() or "entity", now_ts),
    )
    return entity_id


def _load_graph(
    conn: sqlite3.Connection, namespace: str
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    entities: dict[str, dict[str, Any]] = {}
    for row in conn.execute(
        "SELECT entity_id, label, entity_type, updated_at FROM entities WHERE namespace = ? ORDER BY entity_id",
        (namespace,),
    ).fetchall():
        entities[row["entity_id"]] = {
            "id": row["entity_id"],
            "label": row["label"],
            "type": row["entity_type"],
            "updated_at": row["updated_at"],
        }
    triples: list[dict[str, Any]] = []
    for row in conn.execute(
        """
        SELECT subject_id, predicate, object_id, weight, properties_json, source, updated_at
        FROM triples WHERE namespace = ?
        ORDER BY subject_id, predicate, object_id
        """,
        (namespace,),
    ).fetchall():
        triples.append(
            {
                "subject": row["subject_id"],
                "predicate": row["predicate"],
                "object": row["object_id"],
                "weight": row["weight"],
                "properties": json.loads(row["properties_json"]),
                "source": row["source"],
                "updated_at": row["updated_at"],
            }
        )
    return entities, triples


def _bfs_subgraph(
    entities: dict[str, dict[str, Any]],
    triples: list[dict[str, Any]],
    root_id: str,
    max_hops: int,
    direction: str,
    pred_filter: set[str] | None,
) -> dict[str, Any]:
    if root_id not in entities:
        return {"root": root_id, "found": False, "nodes": [], "edges": [], "paths": {}}

    adj: dict[str, list[tuple[str, dict[str, Any]]]] = {eid: [] for eid in entities}
    for edge in triples:
        if pred_filter and edge["predicate"] not in pred_filter:
            continue
        if direction in ("out", "both"):
            adj.setdefault(edge["subject"], []).append((edge["object"], edge))
        if direction in ("in", "both"):
            adj.setdefault(edge["object"], []).append((edge["subject"], edge))

    visited: dict[str, int] = {root_id: 0}
    paths: dict[str, list[str]] = {root_id: [root_id]}
    queue: deque[str] = deque([root_id])
    seen_edges: set[tuple[str, str, str]] = set()
    edges_out: list[dict[str, Any]] = []

    while queue:
        current = queue.popleft()
        depth = visited[current]
        if depth >= max_hops:
            continue
        for nxt, edge in adj.get(current, []):
            key = (edge["subject"], edge["predicate"], edge["object"])
            if key not in seen_edges:
                seen_edges.add(key)
                edges_out.append(edge)
            if nxt not in visited:
                visited[nxt] = depth + 1
                paths[nxt] = paths[current] + [nxt]
                queue.append(nxt)

    nodes_out = [
        {**entities[eid], "hop": hop}
        for eid, hop in sorted(visited.items(), key=lambda kv: (kv[1], kv[0]))
    ]
    edges_out.sort(key=lambda e: (e["subject"], e["predicate"], e["object"]))
    return {
        "root": root_id,
        "found": True,
        "max_hops": max_hops,
        "direction": direction,
        "nodes": nodes_out,
        "edges": edges_out,
        "paths": paths,
    }


def _kg_upsert_triple(args: dict[str, Any]) -> dict[str, Any]:
    subj = args.get("subject")
    pred = args.get("predicate")
    obj = args.get("object")
    if not all(isinstance(v, str) and v.strip() for v in (subj, pred, obj)):
        raise ValueError("subject, predicate, and object must be non-empty strings")
    namespace = str(args.get("namespace") or DEFAULT_NAMESPACE).strip() or DEFAULT_NAMESPACE
    pred_norm = pred.strip().lower().replace(" ", "_")
    weight = float(args.get("weight", 1.0))
    props = args.get("properties") if args.get("properties") is not None else {}
    if not isinstance(props, dict):
        raise ValueError("properties must be an object")
    source = str(args["source"]).strip() if args.get("source") else None
    now_ts = time.time()

    with _connect(args.get("db_path")) as conn:
        subj_id = _upsert_entity(conn, namespace, subj, str(args.get("subject_type") or "entity"), now_ts)
        obj_id = _upsert_entity(conn, namespace, obj, str(args.get("object_type") or "entity"), now_ts)
        conn.execute(
            """
            INSERT INTO triples (
                namespace, subject_id, predicate, object_id, weight, properties_json, source, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(namespace, subject_id, predicate, object_id) DO UPDATE SET
                weight = excluded.weight,
                properties_json = excluded.properties_json,
                source = excluded.source,
                updated_at = excluded.updated_at
            """,
            (
                namespace,
                subj_id,
                pred_norm,
                obj_id,
                weight,
                json.dumps(props, ensure_ascii=False, sort_keys=True),
                source,
                now_ts,
            ),
        )
        conn.commit()
    return {
        "namespace": namespace,
        "subject_id": subj_id,
        "predicate": pred_norm,
        "object_id": obj_id,
        "weight": weight,
    }


def _kg_query_hops(args: dict[str, Any]) -> dict[str, Any]:
    entity = args.get("entity")
    if not isinstance(entity, str) or not entity.strip():
        raise ValueError("entity must be a non-empty string")
    max_hops = int(args.get("max_hops", 2))
    if max_hops < 1 or max_hops > 6:
        raise ValueError("max_hops must be between 1 and 6")
    direction = str(args.get("direction") or "both")
    if direction not in ("out", "in", "both"):
        raise ValueError("direction must be one of: out, in, both")
    raw_preds = args.get("predicate_filter")
    pred_filter = {str(p).strip().lower().replace(" ", "_") for p in raw_preds} if raw_preds else None
    namespace = str(args.get("namespace") or DEFAULT_NAMESPACE).strip() or DEFAULT_NAMESPACE
    root_id = _normalize_id(entity)

    with _connect(args.get("db_path")) as conn:
        entities, triples = _load_graph(conn, namespace)
    return _bfs_subgraph(entities, triples, root_id, max_hops, direction, pred_filter)


def _kg_export_mermaid(args: dict[str, Any]) -> dict[str, Any]:
    namespace = str(args.get("namespace") or DEFAULT_NAMESPACE).strip() or DEFAULT_NAMESPACE
    with _connect(args.get("db_path")) as conn:
        entities, triples = _load_graph(conn, namespace)

    root = args.get("root")
    if isinstance(root, str) and root.strip():
        max_hops = int(args.get("max_hops", 2))
        direction = str(args.get("direction") or "both")
        if direction not in ("out", "in", "both"):
            raise ValueError("direction must be one of: out, in, both")
        sub = _bfs_subgraph(entities, triples, _normalize_id(root), max_hops, direction, None)
        node_list = sub["nodes"]
        edge_list = sub["edges"]
    else:
        node_list = list(entities.values())
        edge_list = triples

    lines = ["flowchart LR"]
    node_ids: dict[str, str] = {}
    for idx, node in enumerate(node_list):
        safe_key = f"n{idx}"
        node_ids[node["id"]] = safe_key
        label = _mermaid_escape(node["label"])
        lines.append(f'    {safe_key}["{label}"]')
    for edge in edge_list:
        s_key = node_ids.get(edge["subject"])
        o_key = node_ids.get(edge["object"])
        if s_key and o_key:
            pred = _mermaid_escape(edge["predicate"])
            lines.append(f'    {s_key} -->|"{pred}"| {o_key}')
    return {
        "namespace": namespace,
        "node_count": len(node_list),
        "edge_count": len(edge_list),
        "mermaid": "\n".join(lines),
    }


def _kg_export_json(args: dict[str, Any]) -> dict[str, Any]:
    namespace = str(args.get("namespace") or DEFAULT_NAMESPACE).strip() or DEFAULT_NAMESPACE
    with _connect(args.get("db_path")) as conn:
        entities, triples = _load_graph(conn, namespace)
    return {
        "namespace": namespace,
        "entities": list(entities.values()),
        "triples": triples,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured ok/result or ok/error envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    if arguments is not None and not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    handlers = {
        "kg_upsert_triple": _kg_upsert_triple,
        "kg_query_hops": _kg_query_hops,
        "kg_export_mermaid": _kg_export_mermaid,
        "kg_export_json": _kg_export_json,
    }
    fn = handlers.get(tool_name)
    if fn is None:
        return {"ok": False, "error": f"unknown tool: {tool_name}"}
    try:
        return {"ok": True, "result": fn(args)}
    except (ValueError, TypeError, sqlite3.Error) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Project Knowledge Graph Builder CLI.")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "specify --list-tools or --tool"}, ensure_ascii=False))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"invalid JSON args: {exc}"}, ensure_ascii=False))
        return 2

    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
