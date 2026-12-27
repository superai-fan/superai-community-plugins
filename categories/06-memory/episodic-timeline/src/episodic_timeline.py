"""Pure-Python 3.12 stdlib chronological episodic memory journal with daily/weekly rollups."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import tempfile
from typing import Any
import uuid

PLUGIN_ID = "superai-episodic-timeline"
DEFAULT_NAMESPACE = "default"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "episode_record",
        "description": "Record or update a timestamped episodic memory entry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "minLength": 1},
                "content": {"type": "string", "minLength": 1},
                "id": {"type": "string"},
                "timestamp": {"type": "string"},
                "importance": {"type": "integer", "minimum": 1, "maximum": 5, "default": 3},
                "tags": {"type": "array", "items": {"type": "string"}},
                "entities": {"type": "array", "items": {"type": "string"}},
                "namespace": {"type": "string", "default": DEFAULT_NAMESPACE},
                "db_path": {"type": "string"},
            },
            "required": ["title", "content"],
        },
    },
    {
        "name": "episode_search",
        "description": "Search episodes inside a temporal range with optional query, tags, and importance filters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start_time": {"type": "string"},
                "end_time": {"type": "string"},
                "query": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
                "min_importance": {"type": "integer", "minimum": 1, "maximum": 5, "default": 1},
                "order": {"type": "string", "enum": ["asc", "desc"], "default": "asc"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 500, "default": 50},
                "namespace": {"type": "string", "default": DEFAULT_NAMESPACE},
                "db_path": {"type": "string"},
            },
        },
    },
    {
        "name": "episode_rollup",
        "description": "Generate daily or weekly rollup summaries across a time window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "granularity": {"type": "string", "enum": ["daily", "weekly"], "default": "daily"},
                "start_time": {"type": "string"},
                "end_time": {"type": "string"},
                "top_n": {"type": "integer", "minimum": 1, "maximum": 20, "default": 3},
                "namespace": {"type": "string", "default": DEFAULT_NAMESPACE},
                "db_path": {"type": "string"},
            },
        },
    },
]


def _default_db_path() -> str:
    return str(Path(tempfile.gettempdir()) / "superai_episodic_timeline.sqlite3")


def _parse_ts(value: str | None) -> datetime:
    if not value:
        return datetime.now(tz=timezone.utc)
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _normalize_list(values: Any, lowercase: bool = True) -> list[str]:
    if values is None:
        return []
    if not isinstance(values, list):
        raise ValueError("expected a list of strings")
    seen: set[str] = set()
    out: list[str] = []
    for raw in values:
        item = str(raw).strip()
        if lowercase:
            item = item.lower()
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _connect(db_path: str | None) -> sqlite3.Connection:
    resolved = db_path if db_path else _default_db_path()
    if resolved != ":memory:":
        Path(resolved).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.Connection(resolved)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS episodes (
            id TEXT PRIMARY KEY,
            namespace TEXT NOT NULL,
            ts_iso TEXT NOT NULL,
            ts_epoch REAL NOT NULL,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            importance INTEGER NOT NULL,
            tags_json TEXT NOT NULL,
            entities_json TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_episodes_ns_ts ON episodes(namespace, ts_epoch)"
    )
    return conn


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "namespace": row["namespace"],
        "timestamp": row["ts_iso"],
        "ts_epoch": row["ts_epoch"],
        "title": row["title"],
        "content": row["content"],
        "importance": row["importance"],
        "tags": json.loads(row["tags_json"]),
        "entities": json.loads(row["entities_json"]),
    }


def _episode_record(args: dict[str, Any]) -> dict[str, Any]:
    title = args.get("title")
    content = args.get("content")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty string")
    importance = int(args.get("importance", 3))
    if importance < 1 or importance > 5:
        raise ValueError("importance must be between 1 and 5")
    dt = _parse_ts(args.get("timestamp"))
    ts_iso = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    ts_epoch = dt.timestamp()
    ep_id = str(args.get("id") or f"ep_{uuid.uuid4().hex[:12]}").strip()
    namespace = str(args.get("namespace") or DEFAULT_NAMESPACE).strip() or DEFAULT_NAMESPACE
    tags = _normalize_list(args.get("tags"), lowercase=True)
    entities = _normalize_list(args.get("entities"), lowercase=False)

    with _connect(args.get("db_path")) as conn:
        conn.execute(
            """
            INSERT INTO episodes (
                id, namespace, ts_iso, ts_epoch, title, content, importance, tags_json, entities_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                namespace = excluded.namespace,
                ts_iso = excluded.ts_iso,
                ts_epoch = excluded.ts_epoch,
                title = excluded.title,
                content = excluded.content,
                importance = excluded.importance,
                tags_json = excluded.tags_json,
                entities_json = excluded.entities_json
            """,
            (
                ep_id,
                namespace,
                ts_iso,
                ts_epoch,
                title.strip(),
                content.strip(),
                importance,
                json.dumps(tags, ensure_ascii=False),
                json.dumps(entities, ensure_ascii=False),
            ),
        )
        conn.commit()
    return {
        "id": ep_id,
        "namespace": namespace,
        "timestamp": ts_iso,
        "importance": importance,
        "tags": tags,
        "entities": entities,
    }


def _fetch_range(
    db_path: str | None,
    namespace: str,
    start_time: str | None,
    end_time: str | None,
    min_importance: int,
    order: str,
) -> list[dict[str, Any]]:
    clauses = ["namespace = ?", "importance >= ?"]
    params: list[Any] = [namespace, min_importance]
    if start_time:
        clauses.append("ts_epoch >= ?")
        params.append(_parse_ts(start_time).timestamp())
    if end_time:
        clauses.append("ts_epoch <= ?")
        params.append(_parse_ts(end_time).timestamp())
    direction_sql = "DESC" if order == "desc" else "ASC"
    sql = (
        f"SELECT * FROM episodes WHERE {' AND '.join(clauses)} "
        f"ORDER BY ts_epoch {direction_sql}, id ASC"
    )
    with _connect(db_path) as conn:
        rows = conn.execute(sql, tuple(params)).fetchall()
    return [_row_to_dict(row) for row in rows]


def _episode_search(args: dict[str, Any]) -> dict[str, Any]:
    namespace = str(args.get("namespace") or DEFAULT_NAMESPACE).strip() or DEFAULT_NAMESPACE
    min_imp = int(args.get("min_importance", 1))
    if min_imp < 1 or min_imp > 5:
        raise ValueError("min_importance must be between 1 and 5")
    order = str(args.get("order") or "asc").lower()
    if order not in ("asc", "desc"):
        raise ValueError("order must be 'asc' or 'desc'")
    limit = int(args.get("limit", 50))
    if limit < 1:
        raise ValueError("limit must be >= 1")
    filter_tags = set(_normalize_list(args.get("tags"), lowercase=True))
    query = str(args.get("query") or "").strip().lower()

    rows = _fetch_range(
        args.get("db_path"),
        namespace,
        args.get("start_time"),
        args.get("end_time"),
        min_imp,
        order,
    )
    matched: list[dict[str, Any]] = []
    for item in rows:
        if filter_tags and not (filter_tags & set(item["tags"])):
            continue
        if query:
            haystack = f"{item['title']} {item['content']} {' '.join(item['tags'])} {' '.join(item['entities'])}".lower()
            if query not in haystack:
                continue
        matched.append(item)
        if len(matched) >= limit:
            break
    return {"namespace": namespace, "count": len(matched), "episodes": matched}


def _bucket_key(ts_iso: str, granularity: str) -> str:
    dt = _parse_ts(ts_iso)
    if granularity == "weekly":
        iso_year, iso_week, _ = dt.isocalendar()
        return f"{iso_year}-W{iso_week:02d}"
    return dt.strftime("%Y-%m-%d")


def _episode_rollup(args: dict[str, Any]) -> dict[str, Any]:
    granularity = str(args.get("granularity") or "daily").lower()
    if granularity not in ("daily", "weekly"):
        raise ValueError("granularity must be 'daily' or 'weekly'")
    top_n = int(args.get("top_n", 3))
    if top_n < 1:
        raise ValueError("top_n must be >= 1")
    namespace = str(args.get("namespace") or DEFAULT_NAMESPACE).strip() or DEFAULT_NAMESPACE

    rows = _fetch_range(
        args.get("db_path"),
        namespace,
        args.get("start_time"),
        args.get("end_time"),
        1,
        "asc",
    )
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in rows:
        buckets[_bucket_key(item["timestamp"], granularity)].append(item)

    rollups: list[dict[str, Any]] = []
    md_lines: list[str] = [f"# Episodic Rollup ({granularity})"]
    for period in sorted(buckets.keys()):
        eps = buckets[period]
        tag_counts: Counter[str] = Counter()
        entity_counts: Counter[str] = Counter()
        for ep in eps:
            tag_counts.update(ep["tags"])
            entity_counts.update(ep["entities"])
        avg_imp = round(sum(ep["importance"] for ep in eps) / len(eps), 2)
        max_imp = max(ep["importance"] for ep in eps)
        highlights = sorted(eps, key=lambda e: (-e["importance"], e["ts_epoch"], e["id"]))[:top_n]
        rollup = {
            "period": period,
            "count": len(eps),
            "avg_importance": avg_imp,
            "max_importance": max_imp,
            "top_tags": [t for t, _ in tag_counts.most_common(top_n)],
            "top_entities": [e for e, _ in entity_counts.most_common(top_n)],
            "highlights": [
                {"id": h["id"], "timestamp": h["timestamp"], "title": h["title"], "importance": h["importance"]}
                for h in highlights
            ],
        }
        rollups.append(rollup)
        md_lines.append(f"\n## {period} ({len(eps)} events, avg={avg_imp}, max={max_imp})")
        if rollup["top_tags"]:
            md_lines.append(f"- Tags: {', '.join(rollup['top_tags'])}")
        for h in highlights:
            md_lines.append(f"- [P{h['importance']}] {h['title']} ({h['timestamp']})")

    return {
        "namespace": namespace,
        "granularity": granularity,
        "total_episodes": len(rows),
        "period_count": len(rollups),
        "rollups": rollups,
        "markdown": "\n".join(md_lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured ok/result or ok/error envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    if arguments is not None and not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    handlers = {
        "episode_record": _episode_record,
        "episode_search": _episode_search,
        "episode_rollup": _episode_rollup,
    }
    fn = handlers.get(tool_name)
    if fn is None:
        return {"ok": False, "error": f"unknown tool: {tool_name}"}
    try:
        return {"ok": True, "result": fn(args)}
    except (ValueError, TypeError, sqlite3.Error) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Episodic Timeline Journal CLI.")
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
