"""BM25 full-text + role/date/tag search engine across multi-session chat transcripts."""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-cross-chat-search"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "search_sessions",
        "description": "Search across multiple chat sessions using BM25 ranking with role, tag, and date range filters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "sessions": {"type": "array", "items": {"type": "object"}},
                "roles": {"type": "array", "items": {"type": "string"}},
                "tags": {"type": "array", "items": {"type": "string"}},
                "date_from": {"type": "string"},
                "date_to": {"type": "string"},
                "top_k": {"type": "integer", "minimum": 1, "default": 10},
                "snippet_chars": {"type": "integer", "minimum": 40, "default": 140},
                "highlight_tag": {"type": "string", "default": "**"},
            },
            "required": ["query", "sessions"],
        },
    },
    {
        "name": "get_session_context",
        "description": "Fetch surrounding messages around a target message index within a session.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sessions": {"type": "array", "items": {"type": "object"}},
                "session_id": {"type": "string"},
                "message_index": {"type": "integer", "minimum": 0},
                "window": {"type": "integer", "minimum": 0, "default": 2},
            },
            "required": ["sessions", "session_id", "message_index"],
        },
    },
    {
        "name": "build_index_stats",
        "description": "Compute statistics and top vocabulary terms across chat sessions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sessions": {"type": "array", "items": {"type": "object"}},
                "top_terms": {"type": "integer", "minimum": 1, "default": 15},
            },
            "required": ["sessions"],
        },
    },
]

_WORD_RE = re.compile(r"[A-Za-z0-9_]+")
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
_DATE_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")


def tokenize(text: str) -> list[str]:
    """Tokenize bilingual Latin/numeric words and CJK unigrams + bigrams."""
    low = text.lower()
    tokens = _WORD_RE.findall(low)
    cjk_runs = re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff]+", low)
    for run in cjk_runs:
        if len(run) == 1:
            tokens.append(run)
        else:
            for i in range(len(run) - 1):
                tokens.append(run[i : i + 2])
            for ch in run:
                tokens.append(ch)
    return tokens


def _extract_date(value: Any) -> str:
    if not value:
        return ""
    match = _DATE_PREFIX_RE.match(str(value).strip())
    return match.group(1) if match else ""


def _validate_sessions(sessions: Any) -> list[dict[str, Any]]:
    if not isinstance(sessions, list):
        raise ValueError("'sessions' must be a list")
    cleaned: list[dict[str, Any]] = []
    for idx, sess in enumerate(sessions):
        if not isinstance(sess, dict):
            raise ValueError(f"Session at index {idx} must be an object")
        msgs = sess.get("messages", [])
        if not isinstance(msgs, list):
            raise ValueError(f"Session {sess.get('id', idx)} 'messages' must be a list")
        cleaned.append({
            "id": str(sess.get("id", f"session-{idx}")),
            "title": str(sess.get("title", "")),
            "tags": [str(t).strip().lower() for t in sess.get("tags", []) if str(t).strip()],
            "date": _extract_date(sess.get("date") or sess.get("updated_at") or sess.get("created_at")),
            "messages": msgs,
        })
    return cleaned


def _make_snippet(content: str, query_terms: list[str], snippet_chars: int, marker: str) -> str:
    if not content:
        return ""
    low = content.lower()
    pos = -1
    for term in query_terms:
        if not term:
            continue
        idx = low.find(term.lower())
        if idx != -1 and (pos == -1 or idx < pos):
            pos = idx
    if pos == -1:
        snippet = content[:snippet_chars]
        suffix = "..." if len(content) > snippet_chars else ""
        return snippet + suffix

    half = max(12, snippet_chars // 2)
    start = max(0, pos - half)
    end = min(len(content), start + snippet_chars)
    start = max(0, end - snippet_chars)
    snippet = content[start:end]
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(content) else ""

    unique_terms = sorted({t for t in query_terms if len(t) >= 2 or _CJK_RE.match(t)}, key=len, reverse=True)
    if marker and unique_terms:
        pattern = re.compile("(" + "|".join(re.escape(t) for t in unique_terms) + ")", re.IGNORECASE)
        snippet = pattern.sub(lambda m: f"{marker}{m.group(1)}{marker}", snippet)
    return f"{prefix}{snippet}{suffix}"


def _search_sessions(args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("query", "")).strip()
    if not query:
        raise ValueError("'query' must be a non-empty string")
    sessions = _validate_sessions(args.get("sessions"))
    roles_filter = {str(r).strip().lower() for r in args.get("roles", []) if str(r).strip()}
    tags_filter = {str(t).strip().lower() for t in args.get("tags", []) if str(t).strip()}
    date_from = _extract_date(args.get("date_from"))
    date_to = _extract_date(args.get("date_to"))
    top_k = max(1, int(args.get("top_k", 10)))
    snippet_chars = max(40, int(args.get("snippet_chars", 140)))
    marker = str(args.get("highlight_tag", "**"))

    docs: list[dict[str, Any]] = []
    for sess in sessions:
        if tags_filter and not (tags_filter & set(sess["tags"])):
            continue
        for msg_idx, msg in enumerate(sess["messages"]):
            if not isinstance(msg, dict):
                continue
            role = str(msg.get("role", "")).strip().lower()
            if roles_filter and role not in roles_filter:
                continue
            msg_date = _extract_date(msg.get("timestamp") or msg.get("date")) or sess["date"]
            if date_from and (not msg_date or msg_date < date_from):
                continue
            if date_to and (not msg_date or msg_date > date_to):
                continue
            content = str(msg.get("content", ""))
            tokens = tokenize(f"{sess['title']} {content}")
            docs.append({
                "session_id": sess["id"],
                "session_title": sess["title"],
                "tags": sess["tags"],
                "message_index": msg_idx,
                "role": role,
                "date": msg_date,
                "content": content,
                "tokens": tokens,
                "tf": Counter(tokens),
                "dl": len(tokens),
            })

    if not docs:
        return {"query": query, "total_matches": 0, "results": [], "docs_scanned": 0}

    q_terms = tokenize(query)
    if not q_terms:
        raise ValueError("'query' produced no searchable terms")
    raw_terms = [t for t in re.split(r"\s+", query) if t] + [t for t in q_terms if len(t) >= 2]

    num_docs = len(docs)
    avgdl = sum(d["dl"] for d in docs) / max(1, num_docs)
    df: Counter[str] = Counter()
    for term in set(q_terms):
        for d in docs:
            if term in d["tf"]:
                df[term] += 1

    k1 = 1.5
    b = 0.75
    scored: list[dict[str, Any]] = []
    for d in docs:
        score = 0.0
        for term in q_terms:
            tf = d["tf"].get(term, 0)
            if tf == 0:
                continue
            idf = math.log(1.0 + (num_docs - df[term] + 0.5) / (df[term] + 0.5))
            denom = tf + k1 * (1.0 - b + b * (d["dl"] / max(1e-6, avgdl)))
            score += idf * (tf * (k1 + 1.0)) / max(1e-6, denom)
        if score > 0.0:
            scored.append({
                "session_id": d["session_id"],
                "session_title": d["session_title"],
                "tags": d["tags"],
                "message_index": d["message_index"],
                "role": d["role"],
                "date": d["date"],
                "score": round(score, 4),
                "snippet": _make_snippet(d["content"], raw_terms, snippet_chars, marker),
            })

    scored.sort(key=lambda item: (-item["score"], item["session_id"], item["message_index"]))
    return {
        "query": query,
        "total_matches": len(scored),
        "docs_scanned": num_docs,
        "results": scored[:top_k],
    }


def _get_session_context(args: dict[str, Any]) -> dict[str, Any]:
    sessions = _validate_sessions(args.get("sessions"))
    session_id = str(args.get("session_id", ""))
    message_index = int(args.get("message_index", -1))
    window = max(0, int(args.get("window", 2)))
    if not session_id or message_index < 0:
        raise ValueError("Valid 'session_id' and non-negative 'message_index' are required")

    for sess in sessions:
        if sess["id"] == session_id:
            msgs = sess["messages"]
            if message_index >= len(msgs):
                raise ValueError(f"message_index {message_index} out of range (size={len(msgs)})")
            start = max(0, message_index - window)
            end = min(len(msgs), message_index + window + 1)
            return {
                "session_id": sess["id"],
                "session_title": sess["title"],
                "focus_index": message_index,
                "start_index": start,
                "end_index": end - 1,
                "messages": msgs[start:end],
            }
    raise ValueError(f"Session not found: {session_id}")


def _build_index_stats(args: dict[str, Any]) -> dict[str, Any]:
    sessions = _validate_sessions(args.get("sessions"))
    top_terms = max(1, int(args.get("top_terms", 15)))
    role_counts: Counter[str] = Counter()
    tag_counts: Counter[str] = Counter()
    term_counts: Counter[str] = Counter()
    dates: list[str] = []
    message_count = 0

    for sess in sessions:
        for t in sess["tags"]:
            tag_counts[t] += 1
        if sess["date"]:
            dates.append(sess["date"])
        for msg in sess["messages"]:
            if not isinstance(msg, dict):
                continue
            message_count += 1
            role_counts[str(msg.get("role", "unknown")).lower()] += 1
            md = _extract_date(msg.get("timestamp") or msg.get("date"))
            if md:
                dates.append(md)
            for tok in tokenize(str(msg.get("content", ""))):
                if len(tok) >= 2:
                    term_counts[tok] += 1

    return {
        "session_count": len(sessions),
        "message_count": message_count,
        "role_counts": dict(role_counts),
        "tag_counts": dict(tag_counts),
        "date_range": {"min": min(dates) if dates else "", "max": max(dates) if dates else ""},
        "top_terms": [{"term": term, "count": cnt} for term, cnt in term_counts.most_common(top_terms)],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a standardized result envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "search_sessions":
            return {"ok": True, "result": _search_sessions(args)}
        if tool_name == "get_session_context":
            return {"ok": True, "result": _get_session_context(args)}
        if tool_name == "build_index_stats":
            return {"ok": True, "result": _build_index_stats(args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross Chat Search MCP CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tool schemas")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 2
    res = handle_tool(parsed.tool, arguments)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
