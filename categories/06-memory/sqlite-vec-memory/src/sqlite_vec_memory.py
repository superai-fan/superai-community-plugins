"""Pure-Python 3.12 stdlib SQLite + TF-IDF cosine hybrid memory store with RRF and TTL."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import time
from typing import Any
import uuid

PLUGIN_ID = "superai-sqlite-vec-memory"
DEFAULT_NAMESPACE = "default"
DEFAULT_RRF_K = 60

_WORD_RE = re.compile(r"[a-z0-9_]+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "memory_upsert",
        "description": "Insert or update a memory entry with optional namespace, tags, metadata, and TTL expiry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "minLength": 1},
                "id": {"type": "string"},
                "namespace": {"type": "string", "default": DEFAULT_NAMESPACE},
                "tags": {"type": "array", "items": {"type": "string"}},
                "metadata": {"type": "object"},
                "ttl_seconds": {"type": "number", "minimum": 1},
                "db_path": {"type": "string"},
                "now_ts": {"type": "number"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "memory_search",
        "description": "Hybrid lexical and TF-IDF cosine similarity search fused with Reciprocal Rank Fusion (RRF).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1},
                "namespace": {"type": "string", "default": DEFAULT_NAMESPACE},
                "tags": {"type": "array", "items": {"type": "string"}},
                "match_all_tags": {"type": "boolean", "default": False},
                "top_k": {"type": "integer", "minimum": 1, "maximum": 100, "default": 5},
                "rrf_k": {"type": "integer", "minimum": 1, "default": DEFAULT_RRF_K},
                "db_path": {"type": "string"},
                "now_ts": {"type": "number"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "memory_list",
        "description": "List active (non-expired) memories in a namespace, optionally filtered by tag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string", "default": DEFAULT_NAMESPACE},
                "tag": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 500, "default": 50},
                "db_path": {"type": "string"},
                "now_ts": {"type": "number"},
            },
        },
    },
    {
        "name": "memory_delete",
        "description": "Delete a memory entry by id or purge expired entries in a namespace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "namespace": {"type": "string", "default": DEFAULT_NAMESPACE},
                "purge_expired": {"type": "boolean", "default": False},
                "db_path": {"type": "string"},
                "now_ts": {"type": "number"},
            },
        },
    },
]


def _default_db_path() -> str:
    return str(Path(tempfile.gettempdir()) / "superai_sqlite_vec_memory.sqlite3")


def _connect(db_path: str | None) -> sqlite3.Connection:
    resolved = db_path if db_path else _default_db_path()
    if resolved != ":memory:":
        Path(resolved).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.Connection(resolved)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS memories (
            id TEXT PRIMARY KEY,
            namespace TEXT NOT NULL,
            content TEXT NOT NULL,
            tags_json TEXT NOT NULL,
            metadata_json TEXT NOT NULL,
            token_counts_json TEXT NOT NULL,
            doc_len INTEGER NOT NULL,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            expires_at REAL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_memories_ns_exp ON memories(namespace, expires_at)"
    )
    return conn


def tokenize(text: str) -> list[str]:
    """Tokenize English words and CJK unigrams/bigrams for bilingual retrieval."""
    lowered = text.lower()
    tokens: list[str] = _WORD_RE.findall(lowered)
    for run in _CJK_RE.findall(lowered):
        tokens.extend(list(run))
        if len(run) >= 2:
            tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
    return tokens


def _normalize_tags(tags: Any) -> list[str]:
    if tags is None:
        return []
    if not isinstance(tags, list):
        raise ValueError("tags must be a list of strings")
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in tags:
        tag = str(item).strip().lower()
        if tag and tag not in seen:
            seen.add(tag)
            cleaned.append(tag)
    return cleaned


def _purge_expired(conn: sqlite3.Connection, namespace: str | None, now_ts: float) -> int:
    if namespace:
        cur = conn.execute(
            "DELETE FROM memories WHERE namespace = ? AND expires_at IS NOT NULL AND expires_at <= ?",
            (namespace, now_ts),
        )
    else:
        cur = conn.execute(
            "DELETE FROM memories WHERE expires_at IS NOT NULL AND expires_at <= ?",
            (now_ts,),
        )
    conn.commit()
    return cur.rowcount


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "namespace": row["namespace"],
        "content": row["content"],
        "tags": json.loads(row["tags_json"]),
        "metadata": json.loads(row["metadata_json"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "expires_at": row["expires_at"],
    }


def _compute_tfidf_cosine(
    query_counts: Counter[str],
    docs: list[tuple[dict[str, Any], dict[str, int], int]],
) -> dict[str, float]:
    n_docs = len(docs)
    if n_docs == 0 or not query_counts:
        return {}
    df: Counter[str] = Counter()
    for _, counts, _ in docs:
        for term in counts:
            df[term] += 1
    idf = {term: math.log((n_docs + 1.0) / (freq + 1.0)) + 1.0 for term, freq in df.items()}

    q_vec = {t: (1.0 + math.log(c)) * idf.get(t, math.log(n_docs + 1.0) + 1.0) for t, c in query_counts.items()}
    q_norm = math.sqrt(sum(v * v for v in q_vec.values()))
    if q_norm == 0.0:
        return {}

    scores: dict[str, float] = {}
    for item, counts, _ in docs:
        if not counts:
            scores[item["id"]] = 0.0
            continue
        dot = 0.0
        d_norm_sq = 0.0
        for term, freq in counts.items():
            w = (1.0 + math.log(freq)) * idf[term]
            d_norm_sq += w * w
            if term in q_vec:
                dot += q_vec[term] * w
        d_norm = math.sqrt(d_norm_sq)
        scores[item["id"]] = (dot / (q_norm * d_norm)) if d_norm > 0.0 else 0.0
    return scores


def _compute_lexical_scores(
    query_terms: set[str],
    docs: list[tuple[dict[str, Any], dict[str, int], int]],
) -> dict[str, float]:
    if not query_terms or not docs:
        return {}
    avg_len = sum(max(d_len, 1) for _, _, d_len in docs) / len(docs)
    scores: dict[str, float] = {}
    for item, counts, d_len in docs:
        if not counts:
            scores[item["id"]] = 0.0
            continue
        matched = 0
        tf_sum = 0.0
        for term in query_terms:
            freq = counts.get(term, 0)
            if freq > 0:
                matched += 1
                tf_sum += (freq * 2.2) / (freq + 1.2 * (0.25 + 0.75 * (d_len / avg_len)))
        coverage = matched / len(query_terms)
        scores[item["id"]] = round(tf_sum * (0.5 + 0.5 * coverage), 8)
    return scores


def _memory_upsert(args: dict[str, Any]) -> dict[str, Any]:
    content = args.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty string")
    namespace = str(args.get("namespace") or DEFAULT_NAMESPACE).strip() or DEFAULT_NAMESPACE
    mem_id = str(args.get("id") or f"mem_{uuid.uuid4().hex[:12]}").strip()
    if not mem_id:
        raise ValueError("id must be non-empty when provided")
    tags = _normalize_tags(args.get("tags"))
    metadata = args.get("metadata") if args.get("metadata") is not None else {}
    if not isinstance(metadata, dict):
        raise ValueError("metadata must be an object")

    now_ts = float(args["now_ts"]) if args.get("now_ts") is not None else time.time()
    ttl_seconds = args.get("ttl_seconds")
    expires_at: float | None = None
    if ttl_seconds is not None:
        ttl_val = float(ttl_seconds)
        if ttl_val <= 0:
            raise ValueError("ttl_seconds must be positive")
        expires_at = now_ts + ttl_val

    counts = dict(Counter(tokenize(content)))
    doc_len = sum(counts.values())

    with _connect(args.get("db_path")) as conn:
        _purge_expired(conn, namespace, now_ts)
        existing = conn.execute("SELECT created_at FROM memories WHERE id = ?", (mem_id,)).fetchone()
        created_at = float(existing["created_at"]) if existing else now_ts
        conn.execute(
            """
            INSERT INTO memories (
                id, namespace, content, tags_json, metadata_json,
                token_counts_json, doc_len, created_at, updated_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                namespace = excluded.namespace,
                content = excluded.content,
                tags_json = excluded.tags_json,
                metadata_json = excluded.metadata_json,
                token_counts_json = excluded.token_counts_json,
                doc_len = excluded.doc_len,
                updated_at = excluded.updated_at,
                expires_at = excluded.expires_at
            """,
            (
                mem_id,
                namespace,
                content.strip(),
                json.dumps(tags, ensure_ascii=False),
                json.dumps(metadata, ensure_ascii=False, sort_keys=True),
                json.dumps(counts, ensure_ascii=False, sort_keys=True),
                doc_len,
                created_at,
                now_ts,
                expires_at,
            ),
        )
        conn.commit()
    return {
        "id": mem_id,
        "namespace": namespace,
        "tags": tags,
        "updated_at": now_ts,
        "expires_at": expires_at,
        "token_count": doc_len,
        "replaced": existing is not None,
    }


def _memory_search(args: dict[str, Any]) -> dict[str, Any]:
    query = args.get("query")
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    namespace = str(args.get("namespace") or DEFAULT_NAMESPACE).strip() or DEFAULT_NAMESPACE
    filter_tags = set(_normalize_tags(args.get("tags")))
    match_all = bool(args.get("match_all_tags", False))
    top_k = int(args.get("top_k", 5))
    rrf_k = int(args.get("rrf_k", DEFAULT_RRF_K))
    if top_k < 1 or rrf_k < 1:
        raise ValueError("top_k and rrf_k must be >= 1")
    now_ts = float(args["now_ts"]) if args.get("now_ts") is not None else time.time()

    with _connect(args.get("db_path")) as conn:
        purged = _purge_expired(conn, namespace, now_ts)
        rows = conn.execute(
            "SELECT * FROM memories WHERE namespace = ?",
            (namespace,),
        ).fetchall()

    docs: list[tuple[dict[str, Any], dict[str, int], int]] = []
    for row in rows:
        item = _row_to_dict(row)
        if filter_tags:
            item_tags = set(item["tags"])
            if match_all and not filter_tags.issubset(item_tags):
                continue
            if not match_all and not (filter_tags & item_tags):
                continue
        docs.append((item, json.loads(row["token_counts_json"]), int(row["doc_len"])))

    q_counts = Counter(tokenize(query))
    vec_scores = _compute_tfidf_cosine(q_counts, docs)
    lex_scores = _compute_lexical_scores(set(q_counts.keys()), docs)

    vec_ranked = sorted(
        (doc_id for doc_id, s in vec_scores.items() if s > 0.0),
        key=lambda d: (-vec_scores[d], d),
    )
    lex_ranked = sorted(
        (doc_id for doc_id, s in lex_scores.items() if s > 0.0),
        key=lambda d: (-lex_scores[d], d),
    )
    vec_rank_map = {doc_id: idx + 1 for idx, doc_id in enumerate(vec_ranked)}
    lex_rank_map = {doc_id: idx + 1 for idx, doc_id in enumerate(lex_ranked)}

    item_map = {item["id"]: item for item, _, _ in docs}
    hits: list[dict[str, Any]] = []
    candidate_ids = set(vec_rank_map.keys()) | set(lex_rank_map.keys())
    for doc_id in candidate_ids:
        rrf_score = 0.0
        if doc_id in vec_rank_map:
            rrf_score += 1.0 / (rrf_k + vec_rank_map[doc_id])
        if doc_id in lex_rank_map:
            rrf_score += 1.0 / (rrf_k + lex_rank_map[doc_id])
        hit = dict(item_map[doc_id])
        hit["scores"] = {
            "rrf": round(rrf_score, 8),
            "tfidf_cosine": round(vec_scores.get(doc_id, 0.0), 6),
            "lexical": round(lex_scores.get(doc_id, 0.0), 6),
        }
        hits.append(hit)

    hits.sort(
        key=lambda h: (-h["scores"]["rrf"], -h["scores"]["tfidf_cosine"], -h["updated_at"], h["id"])
    )
    return {
        "query": query.strip(),
        "namespace": namespace,
        "purged_expired": purged,
        "total_candidates": len(docs),
        "hits": hits[:top_k],
    }


def _memory_list(args: dict[str, Any]) -> dict[str, Any]:
    namespace = str(args.get("namespace") or DEFAULT_NAMESPACE).strip() or DEFAULT_NAMESPACE
    tag = str(args.get("tag")).strip().lower() if args.get("tag") else None
    limit = int(args.get("limit", 50))
    if limit < 1:
        raise ValueError("limit must be >= 1")
    now_ts = float(args["now_ts"]) if args.get("now_ts") is not None else time.time()

    with _connect(args.get("db_path")) as conn:
        purged = _purge_expired(conn, namespace, now_ts)
        rows = conn.execute(
            "SELECT * FROM memories WHERE namespace = ? ORDER BY updated_at DESC, id ASC",
            (namespace,),
        ).fetchall()

    items: list[dict[str, Any]] = []
    for row in rows:
        item = _row_to_dict(row)
        if tag and tag not in item["tags"]:
            continue
        items.append(item)
        if len(items) >= limit:
            break
    return {"namespace": namespace, "purged_expired": purged, "count": len(items), "items": items}


def _memory_delete(args: dict[str, Any]) -> dict[str, Any]:
    namespace = str(args.get("namespace") or DEFAULT_NAMESPACE).strip() or DEFAULT_NAMESPACE
    mem_id = args.get("id")
    purge_expired = bool(args.get("purge_expired", False))
    now_ts = float(args["now_ts"]) if args.get("now_ts") is not None else time.time()

    if not mem_id and not purge_expired:
        raise ValueError("provide id or set purge_expired=true")

    deleted = 0
    purged = 0
    with _connect(args.get("db_path")) as conn:
        if purge_expired:
            purged = _purge_expired(conn, namespace, now_ts)
        if mem_id:
            cur = conn.execute("DELETE FROM memories WHERE id = ?", (str(mem_id),))
            conn.commit()
            deleted = cur.rowcount
    return {"deleted": deleted, "purged_expired": purged, "namespace": namespace}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured ok/result or ok/error envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    if arguments is not None and not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    handlers = {
        "memory_upsert": _memory_upsert,
        "memory_search": _memory_search,
        "memory_list": _memory_list,
        "memory_delete": _memory_delete,
    }
    fn = handlers.get(tool_name)
    if fn is None:
        return {"ok": False, "error": f"unknown tool: {tool_name}"}
    try:
        return {"ok": True, "result": fn(args)}
    except (ValueError, TypeError, sqlite3.Error) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SQLite + TF-IDF hybrid memory store.")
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
