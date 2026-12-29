"""Pure-stdlib offline plugin registry inverted search index, facet engine, and sharder."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-registry-shard-idx"

_LATIN_RE = re.compile(r"[a-z0-9][a-z0-9_-]*")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_inverted_index",
        "description": "Build a JSON-serializable inverted search index and facet maps from a plugin catalog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "search_index",
        "description": "Run ranked multi-term and multi-facet filtered search with pagination against an index.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "index": {"type": "object"},
                "query": {"type": "string"},
                "category": {"type": "string"},
                "execution_mode": {"type": "string"},
                "compat": {"type": "string"},
                "tag": {"type": "string"},
                "page": {"type": "integer"},
                "page_size": {"type": "integer"},
            },
            "required": ["index"],
        },
    },
    {
        "name": "compute_facets",
        "description": "Compute facet counts and shares for category, execution_mode, compat, and top intent_tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "top_tags": {"type": "integer"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "suggest_query_completions",
        "description": "Provide prefix autocomplete suggestions over indexed plugin slugs and intent tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "index": {"type": "object"},
                "prefix": {"type": "string"},
                "limit": {"type": "integer"},
            },
            "required": ["index", "prefix"],
        },
    },
    {
        "name": "shard_registry_index",
        "description": "Partition a plugin catalog into N balanced shards using sha256 or round_robin strategy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "shard_count": {"type": "integer"},
                "strategy": {"type": "string", "enum": ["sha256", "round_robin"]},
            },
            "required": ["catalog", "shard_count"],
        },
    },
]


def _tokenize(text: str) -> list[str]:
    low = text.lower()
    tokens: list[str] = []
    for tok in _LATIN_RE.findall(low):
        if len(tok) >= 2:
            tokens.append(tok)
            for part in re.split(r"[-_]", tok):
                if len(part) >= 2 and part != tok:
                    tokens.append(part)
    for chunk in _CJK_RE.findall(low):
        if len(chunk) == 1:
            tokens.append(chunk)
        else:
            for i in range(len(chunk) - 1):
                tokens.append(chunk[i : i + 2])
    return tokens


def build_inverted_index(catalog: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a compact JSON-serializable inverted index from a plugin catalog."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin objects")
    docs: dict[str, dict[str, Any]] = {}
    postings: dict[str, dict[str, int]] = {}
    vocab_terms: set[str] = set()

    for entry in catalog:
        if not isinstance(entry, dict):
            raise ValueError("Each catalog entry must be an object")
        pid = str(entry.get("id") or entry.get("slug") or "").strip()
        if not pid:
            raise ValueError("Each catalog entry must have 'id' or 'slug'")
        slug = str(entry.get("slug") or pid).strip().lower()
        tags = [str(t).strip().lower() for t in (entry.get("intent_tags") or []) if str(t).strip()]
        compat = [str(c).strip().lower() for c in (entry.get("compat") or []) if str(c).strip()]
        docs[pid] = {
            "id": pid,
            "slug": slug,
            "category": str(entry.get("category", "")),
            "execution_mode": str(entry.get("execution_mode", "")),
            "compat": compat,
            "intent_tags": tags,
        }
        vocab_terms.add(slug)
        vocab_terms.update(tags)

        text_parts = [
            slug,
            str(entry.get("name_en", "")),
            str(entry.get("name_zh", "")),
            " ".join(tags),
            " ".join(tags),
            str(entry.get("summary_en", "")),
            str(entry.get("summary_zh", "")),
        ]
        tf: dict[str, int] = {}
        for tok in _tokenize(" ".join(text_parts)):
            tf[tok] = tf.get(tok, 0) + 1
        for tok, count in tf.items():
            postings.setdefault(tok, {})[pid] = count

    return {
        "doc_count": len(docs),
        "term_count": len(postings),
        "docs": docs,
        "postings": postings,
        "vocabulary": sorted(vocab_terms),
    }


def search_index(
    index: dict[str, Any],
    query: str = "",
    category: str | None = None,
    execution_mode: str | None = None,
    compat: str | None = None,
    tag: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> dict[str, Any]:
    """Run ranked search and facet filtering with pagination."""
    if not isinstance(index, dict) or not isinstance(index.get("docs"), dict) or not isinstance(index.get("postings"), dict):
        raise ValueError("index must be an object produced by build_inverted_index")
    docs: dict[str, dict[str, Any]] = index["docs"]
    postings: dict[str, dict[str, int]] = index["postings"]
    doc_count = max(1, len(docs))

    allowed: set[str] = set()
    tag_low = tag.strip().lower() if tag else ""
    compat_low = compat.strip().lower() if compat else ""
    for pid, meta in docs.items():
        if category and meta.get("category") != category:
            continue
        if execution_mode and meta.get("execution_mode") != execution_mode:
            continue
        if compat_low and compat_low not in meta.get("compat", []):
            continue
        if tag_low and tag_low not in meta.get("intent_tags", []):
            continue
        allowed.add(pid)

    q_clean = str(query or "").strip()
    scores: dict[str, float] = {}
    if q_clean:
        q_tokens = _tokenize(q_clean)
        for pid in allowed:
            meta = docs[pid]
            sc = 0.0
            if q_clean.lower() == meta["slug"]:
                sc += 6.0
            elif q_clean.lower() in meta["intent_tags"]:
                sc += 4.0
            for tok in q_tokens:
                hits = postings.get(tok, {})
                if pid in hits:
                    idf = math.log(1.0 + (doc_count / (1.0 + len(hits))))
                    sc += hits[pid] * idf
            if sc > 0.0:
                scores[pid] = round(sc, 4)
    else:
        for pid in allowed:
            scores[pid] = 1.0

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    p_size = max(1, int(page_size))
    p_num = max(1, int(page))
    start = (p_num - 1) * p_size
    sliced = ranked[start : start + p_size]
    total = len(ranked)
    total_pages = math.ceil(total / p_size) if total else 0

    return {
        "query": q_clean,
        "total": total,
        "page": p_num,
        "page_size": p_size,
        "total_pages": total_pages,
        "results": [{"id": pid, "score": sc, "doc": docs[pid]} for pid, sc in sliced],
    }


def compute_facets(catalog: list[dict[str, Any]], top_tags: int = 10) -> dict[str, Any]:
    """Compute facet distributions across a plugin catalog."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin objects")
    cats: dict[str, int] = {}
    modes: dict[str, int] = {}
    compats: dict[str, int] = {}
    tags: dict[str, int] = {}

    for entry in catalog:
        cat = str(entry.get("category") or "uncategorized")
        cats[cat] = cats.get(cat, 0) + 1
        mode = str(entry.get("execution_mode") or "unspecified")
        modes[mode] = modes.get(mode, 0) + 1
        for c in set(str(x).strip().lower() for x in (entry.get("compat") or []) if str(x).strip()):
            compats[c] = compats.get(c, 0) + 1
        for t in set(str(x).strip().lower() for x in (entry.get("intent_tags") or []) if str(x).strip()):
            tags[t] = tags.get(t, 0) + 1

    limit = max(1, int(top_tags))
    top_tag_list = sorted(tags.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]
    return {
        "total_plugins": len(catalog),
        "category": dict(sorted(cats.items())),
        "execution_mode": dict(sorted(modes.items())),
        "compat": dict(sorted(compats.items())),
        "top_tags": [{"tag": t, "count": c} for t, c in top_tag_list],
    }


def suggest_query_completions(index: dict[str, Any], prefix: str, limit: int = 8) -> dict[str, Any]:
    """Return sorted prefix matches across indexed slugs and tags."""
    if not isinstance(index, dict) or not isinstance(index.get("vocabulary"), list):
        raise ValueError("index must be an object produced by build_inverted_index")
    pref = str(prefix).strip().lower()
    if not pref:
        raise ValueError("prefix must be a non-empty string")
    cap = max(1, int(limit))
    matches = [term for term in index["vocabulary"] if str(term).startswith(pref)][:cap]
    return {"prefix": pref, "count": len(matches), "suggestions": matches}


def shard_registry_index(
    catalog: list[dict[str, Any]],
    shard_count: int,
    strategy: str = "sha256",
) -> dict[str, Any]:
    """Partition catalog entries across N deterministic shards."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin objects")
    n = int(shard_count)
    if n < 1 or n > 64:
        raise ValueError("shard_count must be between 1 and 64")
    if strategy not in ("sha256", "round_robin"):
        raise ValueError("strategy must be 'sha256' or 'round_robin'")

    shards: dict[str, list[str]] = {f"shard-{i:02d}": [] for i in range(n)}
    for idx, entry in enumerate(sorted(catalog, key=lambda e: str(e.get("id") or e.get("slug") or ""))):
        pid = str(entry.get("id") or entry.get("slug") or f"item-{idx}")
        if strategy == "sha256":
            digest = hashlib.sha256(pid.encode("utf-8")).digest()
            slot = int.from_bytes(digest[:4], "big") % n
        else:
            slot = idx % n
        shards[f"shard-{slot:02d}"].append(pid)

    sizes = [len(v) for v in shards.values()]
    avg = (sum(sizes) / n) if n else 0.0
    skew = round((max(sizes) - min(sizes)) / avg, 4) if avg > 0 else 0.0
    return {
        "strategy": strategy,
        "shard_count": n,
        "total_plugins": len(catalog),
        "skew_ratio": skew,
        "shard_sizes": {k: len(v) for k, v in shards.items()},
        "shards": shards,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_inverted_index":
            res = build_inverted_index(args["catalog"])
        elif tool_name == "search_index":
            res = search_index(
                args["index"],
                query=str(args.get("query", "")),
                category=args.get("category"),
                execution_mode=args.get("execution_mode"),
                compat=args.get("compat"),
                tag=args.get("tag"),
                page=int(args.get("page", 1)),
                page_size=int(args.get("page_size", 10)),
            )
        elif tool_name == "compute_facets":
            res = compute_facets(args["catalog"], top_tags=int(args.get("top_tags", 10)))
        elif tool_name == "suggest_query_completions":
            res = suggest_query_completions(args["index"], str(args["prefix"]), limit=int(args.get("limit", 8)))
        elif tool_name == "shard_registry_index":
            res = shard_registry_index(
                args["catalog"],
                int(args["shard_count"]),
                strategy=str(args.get("strategy", "sha256")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline registry inverted search index and sharder")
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
