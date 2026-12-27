"""Multi-Source Feed Deduper & Priority Rank (superai-digest-dedup-rank).

Pure Python 3.12 standard-library module performing URL canonicalization,
Jaccard title deduplication, topic-weighted exponential recency ranking, and
Markdown digest rendering.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-digest-dedup-rank"
TRACKING_PARAMS = frozenset({"ref", "fbclid", "gclid", "mc_cid", "mc_eid", "source"})
STOPWORDS = frozenset({"the", "and", "for", "with", "from", "that", "this", "how", "why", "a", "an", "in", "on", "of", "to"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "canonicalize_url",
        "description": "Normalize a URL by lowercasing host/scheme, removing fragments, stripping tracking query params, and trimming trailing slash.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "dedup_feed_items",
        "description": "Deduplicate cross-source feed items by canonical URL and Jaccard title token similarity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "similarity_threshold": {"type": "number", "minimum": 0.1, "maximum": 1.0, "default": 0.6},
            },
            "required": ["items"],
        },
    },
    {
        "name": "rank_feed_items",
        "description": "Rank feed items by topic weights, editorial priority, cross-source mentions, and exponential recency decay.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string", "default": "2026-06-30T12:00:00Z"},
                "topic_weights": {"type": "object", "default": {}},
                "half_life_hours": {"type": "number", "exclusiveMinimum": 0, "default": 48.0},
            },
            "required": ["items"],
        },
    },
    {
        "name": "build_ranked_digest",
        "description": "Deduplicate, rank, select top-N feed items, and render a concise Markdown digest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Top Curated Digest"},
                "as_of": {"type": "string", "default": "2026-06-30T12:00:00Z"},
                "topic_weights": {"type": "object", "default": {}},
                "similarity_threshold": {"type": "number", "minimum": 0.1, "maximum": 1.0, "default": 0.6},
                "half_life_hours": {"type": "number", "exclusiveMinimum": 0, "default": 48.0},
                "top_n": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
            },
            "required": ["items"],
        },
    },
]


def _parse_iso_utc(raw: str) -> datetime:
    text = str(raw or "").strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 timestamp: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _tokenize(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9\u4e00-\u9fff]{2,}", text.lower())
    return {t for t in tokens if t not in STOPWORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def canonicalize_url(url: str) -> dict[str, str]:
    """Normalize a URL without external libraries by stripping tracking params."""
    raw = str(url or "").strip()
    if not (raw.lower().startswith("https://") or raw.lower().startswith("http://")):
        raise ValueError(f"Unsupported URL scheme: {url!r}; only https:// or http:// allowed")

    scheme, rest = raw.split("://", 1)
    no_frag = rest.split("#", 1)[0]
    if "?" in no_frag:
        base, query = no_frag.split("?", 1)
    else:
        base, query = no_frag, ""

    if "/" in base:
        host, path = base.split("/", 1)
        path = "/" + path.rstrip("/")
    else:
        host, path = base, ""

    kept_params: list[str] = []
    for pair in query.split("&"):
        if not pair:
            continue
        k = pair.split("=", 1)[0].strip().lower()
        if k.startswith("utm_") or k in TRACKING_PARAMS:
            continue
        kept_params.append(pair)
    kept_params.sort()

    canon = f"{scheme.lower()}://{host.lower()}{path}"
    if kept_params:
        canon = f"{canon}?{'&'.join(kept_params)}"
    return {"original": raw, "canonical": canon}


def dedup_feed_items(
    items: list[dict[str, Any]],
    similarity_threshold: float = 0.6,
) -> dict[str, Any]:
    """Deduplicate feed items by canonical URL and Jaccard title similarity."""
    if not isinstance(items, list):
        raise ValueError("items must be a list")
    thresh = float(similarity_threshold)
    if thresh < 0.1 or thresh > 1.0:
        raise ValueError("similarity_threshold must be between 0.1 and 1.0")

    kept: list[dict[str, Any]] = []
    url_map: dict[str, dict[str, Any]] = {}
    duplicates_removed = 0

    for idx, raw in enumerate(items):
        if not isinstance(raw, dict):
            raise ValueError(f"items[{idx}] must be an object")
        title = str(raw.get("title", "")).strip()
        if not title:
            raise ValueError(f"items[{idx}].title must be non-empty")
        canon = canonicalize_url(str(raw.get("url", "https://docs.example.com/item")))["canonical"]
        source = str(raw.get("source", "feed")).strip() or "feed"
        tokens = _tokenize(title)

        match = url_map.get(canon)
        if match is None:
            for existing in kept:
                if _jaccard(tokens, existing["_tokens"]) >= thresh:
                    match = existing
                    break

        if match is not None:
            duplicates_removed += 1
            if source not in match["sources"]:
                match["sources"].append(source)
            match["priority"] = max(match["priority"], float(raw.get("priority", 1.0)))
            continue

        entry = {
            "title": title,
            "url": canon,
            "topic": str(raw.get("topic", "general")).strip().lower() or "general",
            "published_at": str(raw.get("published_at", "2026-06-30T00:00:00Z")).strip(),
            "priority": float(raw.get("priority", 1.0)),
            "sources": [source],
            "_tokens": tokens,
        }
        kept.append(entry)
        url_map[canon] = entry

    clean_items = [{k: v for k, v in item.items() if k != "_tokens"} for item in kept]
    return {
        "input_count": len(items),
        "unique_count": len(clean_items),
        "duplicates_removed": duplicates_removed,
        "items": clean_items,
    }


def rank_feed_items(
    items: list[dict[str, Any]],
    as_of: str = "2026-06-30T12:00:00Z",
    topic_weights: dict[str, float] | None = None,
    half_life_hours: float = 48.0,
) -> dict[str, Any]:
    """Rank feed items using topic weights, mentions, priority, and recency decay."""
    if not isinstance(items, list):
        raise ValueError("items must be a list")
    hl = float(half_life_hours)
    if hl <= 0:
        raise ValueError("half_life_hours must be positive")
    now_dt = _parse_iso_utc(as_of)
    weights = {str(k).strip().lower(): float(v) for k, v in (topic_weights or {}).items()}

    scored: list[dict[str, Any]] = []
    for raw in items:
        topic = str(raw.get("topic", "general")).strip().lower() or "general"
        t_weight = weights.get(topic, 1.0)
        prio = float(raw.get("priority", 1.0))
        sources = list(raw.get("sources") or [str(raw.get("source", "feed"))])
        mention_boost = 1.0 + 0.2 * max(0, len(sources) - 1)
        pub_dt = _parse_iso_utc(str(raw.get("published_at", as_of)))
        age_hours = max(0.0, (now_dt - pub_dt).total_seconds() / 3600.0)
        recency = math.exp(-math.log(2.0) * (age_hours / hl))
        score = round(prio * t_weight * mention_boost * recency * 100.0, 2)
        scored.append(
            {
                "title": str(raw.get("title", "")),
                "url": str(raw.get("url", "")),
                "topic": topic,
                "published_at": str(raw.get("published_at", as_of)),
                "sources": sources,
                "age_hours": round(age_hours, 1),
                "recency_factor": round(recency, 3),
                "score": score,
            }
        )

    scored.sort(key=lambda r: (-r["score"], r["title"]))
    return {"as_of": now_dt.strftime("%Y-%m-%dT%H:%M:%SZ"), "item_count": len(scored), "items": scored}


def build_ranked_digest(
    items: list[dict[str, Any]],
    title: str = "Top Curated Digest",
    as_of: str = "2026-06-30T12:00:00Z",
    topic_weights: dict[str, float] | None = None,
    similarity_threshold: float = 0.6,
    half_life_hours: float = 48.0,
    top_n: int = 10,
) -> dict[str, Any]:
    """Deduplicate, rank, select top-N, and render a Markdown digest."""
    cap = int(top_n)
    if cap < 1 or cap > 50:
        raise ValueError("top_n must be between 1 and 50")
    deduped = dedup_feed_items(items, similarity_threshold=similarity_threshold)
    ranked = rank_feed_items(deduped["items"], as_of=as_of, topic_weights=topic_weights, half_life_hours=half_life_hours)
    selected = ranked["items"][:cap]

    lines = [f"# {title}", "", f"_{len(selected)} selected from {deduped['input_count']} ({deduped['duplicates_removed']} duplicates merged)_", ""]
    for idx, item in enumerate(selected, start=1):
        srcs = ", ".join(item["sources"])
        lines.append(f"{idx}. [{item['title']}]({item['url']}) — `{item['topic']}` | score={item['score']:.1f} ({srcs})")

    return {
        "input_count": deduped["input_count"],
        "duplicates_removed": deduped["duplicates_removed"],
        "selected_count": len(selected),
        "items": selected,
        "markdown": "\n".join(lines),
    }


TOOL_HANDLERS = {
    "canonicalize_url": canonicalize_url,
    "dedup_feed_items": dedup_feed_items,
    "rank_feed_items": rank_feed_items,
    "build_ranked_digest": build_ranked_digest,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Source Feed Deduper & Priority Rank CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
