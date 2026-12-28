"""Pure-stdlib memory lifecycle and forgetting-curve pruning planner."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-memory-decay-prune"

_VALID_CURVES = frozenset({"exponential", "ebbinghaus", "power_law"})
_SEG_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+|[A-Za-z0-9_]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_memories",
        "description": "Compute retention scores combining forgetting-curve decay, access frequency, importance, and pin status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memories": {"type": "array", "items": {"type": "object"}},
                "reference_time": {"type": "string"},
                "curve": {"type": "string", "enum": ["exponential", "ebbinghaus", "power_law"]},
                "half_life_days": {"type": "number"},
                "archive_threshold": {"type": "number"},
                "prune_threshold": {"type": "number"},
            },
            "required": ["memories"],
        },
    },
    {
        "name": "plan_prune",
        "description": "Plan keep, merge_candidates, archive, and prune buckets under optional item/token storage budgets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memories": {"type": "array", "items": {"type": "object"}},
                "max_items": {"type": "integer"},
                "max_tokens": {"type": "integer"},
                "reference_time": {"type": "string"},
                "curve": {"type": "string", "enum": ["exponential", "ebbinghaus", "power_law"]},
                "half_life_days": {"type": "number"},
                "archive_threshold": {"type": "number"},
                "prune_threshold": {"type": "number"},
                "merge_similarity": {"type": "number"},
            },
            "required": ["memories"],
        },
    },
    {
        "name": "simulate_retention",
        "description": "Deterministically simulate memory retention and budget pruning across N days.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memories": {"type": "array", "items": {"type": "object"}},
                "days": {"type": "integer"},
                "step_days": {"type": "integer"},
                "daily_new_items": {"type": "integer"},
                "avg_new_tokens": {"type": "integer"},
                "max_items": {"type": "integer"},
                "max_tokens": {"type": "integer"},
                "curve": {"type": "string", "enum": ["exponential", "ebbinghaus", "power_law"]},
                "half_life_days": {"type": "number"},
                "prune_threshold": {"type": "number"},
                "reference_time": {"type": "string"},
            },
            "required": ["memories"],
        },
    },
    {
        "name": "find_merge_candidates",
        "description": "Identify redundant or overlapping memory pairs suitable for consolidation before pruning.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memories": {"type": "array", "items": {"type": "object"}},
                "min_similarity": {"type": "number"},
                "same_source_only": {"type": "boolean"},
            },
            "required": ["memories"],
        },
    },
    {
        "name": "explain_score",
        "description": "Return a detailed decay/access/importance/pin breakdown for a single memory ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memories": {"type": "array", "items": {"type": "object"}},
                "memory_id": {"type": "string"},
                "reference_time": {"type": "string"},
                "curve": {"type": "string", "enum": ["exponential", "ebbinghaus", "power_law"]},
                "half_life_days": {"type": "number"},
                "archive_threshold": {"type": "number"},
                "prune_threshold": {"type": "number"},
            },
            "required": ["memories", "memory_id"],
        },
    },
]


def _parse_ts(value: Any) -> datetime | None:
    """Parse ISO-8601 string or epoch seconds into a UTC datetime."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    raise ValueError(f"Unsupported timestamp: {value!r}")


def _tokenize(text: str) -> set[str]:
    """Tokenize EN words and CJK bigrams into a normalized set for overlap scoring."""
    tokens: set[str] = set()
    for seg in _SEG_RE.findall(text):
        if "\u3400" <= seg[0] <= "\u9fff":
            if len(seg) == 1:
                tokens.add(seg)
            else:
                for i in range(len(seg) - 1):
                    tokens.add(seg[i : i + 2])
        else:
            if len(seg) >= 2:
                tokens.add(seg.lower())
    return tokens


def _estimate_tokens(text: str) -> int:
    """Approximate token footprint across English and CJK text."""
    total = 0
    for seg in _SEG_RE.findall(text):
        if "\u3400" <= seg[0] <= "\u9fff":
            total += len(seg)
        else:
            total += max(1, math.ceil(len(seg) / 4))
    return max(1, total)


def _jaccard(a: set[str], b: set[str]) -> float:
    """Compute Jaccard similarity between two token sets."""
    if not a or not b:
        return 0.0
    inter = len(a.intersection(b))
    if inter == 0:
        return 0.0
    return inter / len(a.union(b))


def _normalize_memory(raw: dict[str, Any], idx: int, ref_ts: datetime | None) -> dict[str, Any]:
    """Validate and normalize a single memory record."""
    if not isinstance(raw, dict):
        raise ValueError(f"Memory at index {idx} must be an object")
    mem_id = str(raw.get("id", f"mem-{idx + 1}")).strip()
    if not mem_id:
        raise ValueError(f"Memory at index {idx} has empty id")
    text = str(raw.get("text", raw.get("content", "")) or "")
    source = str(raw.get("source", "default") or "default").strip().lower()
    tags_raw = raw.get("tags", [])
    tags = sorted({str(t).strip().lower() for t in tags_raw if str(t).strip()}) if isinstance(tags_raw, list) else []
    pinned = bool(raw.get("pinned", False))
    access_count = max(0, int(raw.get("access_count", 0)))
    importance = max(0.0, min(1.0, float(raw.get("importance", 0.5))))
    token_count = max(1, int(raw.get("tokens", _estimate_tokens(text))))

    if raw.get("age_days") is not None:
        age_days = max(0.0, float(raw["age_days"]))
    else:
        ts = _parse_ts(raw.get("last_accessed") or raw.get("timestamp") or raw.get("created_at"))
        if ts is not None and ref_ts is not None:
            age_days = max(0.0, (ref_ts - ts).total_seconds() / 86400.0)
        else:
            age_days = 0.0

    return {
        "id": mem_id,
        "text": text,
        "source": source,
        "tags": tags,
        "pinned": pinned,
        "access_count": access_count,
        "importance": round(importance, 4),
        "tokens": token_count,
        "age_days": round(age_days, 3),
        "_token_set": _tokenize(text + " " + " ".join(tags)),
    }


def _decay_value(age_days: float, half_life_days: float, curve: str, strength: float = 1.0) -> float:
    """Compute recency decay factor in (0, 1] using the chosen forgetting curve."""
    if half_life_days <= 0:
        raise ValueError("half_life_days must be positive")
    eff_hl = half_life_days * max(0.5, strength)
    t = max(0.0, age_days)
    if curve == "exponential":
        return math.exp(-math.log(2.0) * t / eff_hl)
    if curve == "ebbinghaus":
        return math.exp(-t / (eff_hl * 1.4427))
    if curve == "power_law":
        return (1.0 + t / (9.0 * eff_hl)) ** -1.0
    raise ValueError(f"curve must be one of {sorted(_VALID_CURVES)}")


def _score_one(
    mem: dict[str, Any],
    curve: str,
    half_life_days: float,
    archive_threshold: float,
    prune_threshold: float,
    extra_age_days: float = 0.0,
) -> dict[str, Any]:
    """Compute full retention score and classification for one normalized memory."""
    age = mem["age_days"] + max(0.0, extra_age_days)
    freq_strength = 1.0 + 0.35 * math.log1p(mem["access_count"])
    decay = _decay_value(age, half_life_days, curve, strength=freq_strength)
    access_boost = min(1.0, math.log1p(mem["access_count"]) / math.log1p(20))
    importance = mem["importance"]

    raw_score = 0.48 * decay + 0.22 * access_boost + 0.30 * importance
    final_score = 1.0 if mem["pinned"] else min(1.0, raw_score)

    if mem["pinned"]:
        action = "keep"
        reason = "Pinned memory is protected from decay pruning"
    elif final_score >= archive_threshold:
        action = "keep"
        reason = f"Retention score {final_score:.3f} >= archive threshold {archive_threshold:.3f}"
    elif final_score >= prune_threshold:
        action = "archive"
        reason = f"Retention score {final_score:.3f} in [{prune_threshold:.3f}, {archive_threshold:.3f})"
    else:
        action = "prune"
        reason = f"Retention score {final_score:.3f} < prune threshold {prune_threshold:.3f}"

    return {
        "id": mem["id"],
        "source": mem["source"],
        "tags": mem["tags"],
        "tokens": mem["tokens"],
        "pinned": mem["pinned"],
        "age_days": round(age, 2),
        "access_count": mem["access_count"],
        "importance": mem["importance"],
        "retention_score": round(final_score, 4),
        "raw_score": round(raw_score, 4),
        "decay_factor": round(decay, 4),
        "access_boost": round(access_boost, 4),
        "freq_strength": round(freq_strength, 4),
        "action": action,
        "reason": reason,
        "preview": mem["text"][:100],
    }


def _find_overlaps(
    normed: list[dict[str, Any]],
    min_similarity: float = 0.55,
    same_source_only: bool = False,
) -> list[dict[str, Any]]:
    """Detect memory pairs with high token Jaccard overlap."""
    pairs: list[dict[str, Any]] = []
    n = len(normed)
    for i in range(n):
        a = normed[i]
        for j in range(i + 1, n):
            b = normed[j]
            if same_source_only and a["source"] != b["source"]:
                continue
            sim = _jaccard(a["_token_set"], b["_token_set"])
            if sim >= min_similarity:
                shared = sorted(a["_token_set"].intersection(b["_token_set"]))
                pairs.append({
                    "pair": [a["id"], b["id"]],
                    "similarity": round(sim, 4),
                    "shared_tokens": shared[:12],
                    "combined_tokens": a["tokens"] + b["tokens"],
                    "estimated_saved_tokens": min(a["tokens"], b["tokens"]),
                })
    pairs.sort(key=lambda p: (-p["similarity"], p["pair"]))
    return pairs


def _prepare_memories(memories: list[dict[str, Any]], reference_time: str | None) -> tuple[list[dict[str, Any]], datetime | None]:
    """Validate memories list, check unique IDs, and resolve reference timestamp."""
    if not isinstance(memories, list):
        raise ValueError("memories must be a list")
    ref_ts = _parse_ts(reference_time)
    if ref_ts is None:
        raw_ts = []
        for raw in memories:
            if isinstance(raw, dict):
                ts = _parse_ts(raw.get("last_accessed") or raw.get("timestamp") or raw.get("created_at"))
                if ts is not None:
                    raw_ts.append(ts)
        ref_ts = max(raw_ts) if raw_ts else None

    normed: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(memories):
        item = _normalize_memory(raw, idx, ref_ts)
        if item["id"] in seen:
            raise ValueError(f"Duplicate memory id: {item['id']}")
        seen.add(item["id"])
        normed.append(item)
    return normed, ref_ts


def score_memories(
    memories: list[dict[str, Any]],
    reference_time: str | None = None,
    curve: str = "ebbinghaus",
    half_life_days: float = 30.0,
    archive_threshold: float = 0.55,
    prune_threshold: float = 0.30,
) -> dict[str, Any]:
    """Score every memory record and summarize action distribution."""
    if curve not in _VALID_CURVES:
        raise ValueError(f"curve must be one of {sorted(_VALID_CURVES)}")
    if not (0.0 <= prune_threshold <= archive_threshold <= 1.0):
        raise ValueError("Thresholds must satisfy 0 <= prune_threshold <= archive_threshold <= 1")
    normed, ref_ts = _prepare_memories(memories, reference_time)
    scored = [
        _score_one(m, curve, half_life_days, archive_threshold, prune_threshold)
        for m in normed
    ]
    scored.sort(key=lambda s: (-s["retention_score"], s["id"]))
    counts = Counter(s["action"] for s in scored)
    avg_ret = (sum(s["retention_score"] for s in scored) / len(scored)) if scored else 0.0
    return {
        "curve": curve,
        "half_life_days": half_life_days,
        "reference_time": ref_ts.isoformat() if ref_ts else None,
        "total_memories": len(scored),
        "total_tokens": sum(s["tokens"] for s in scored),
        "avg_retention_score": round(avg_ret, 4),
        "counts_by_action": dict(sorted(counts.items())),
        "scored": scored,
    }


def plan_prune(
    memories: list[dict[str, Any]],
    max_items: int | None = None,
    max_tokens: int | None = None,
    reference_time: str | None = None,
    curve: str = "ebbinghaus",
    half_life_days: float = 30.0,
    archive_threshold: float = 0.55,
    prune_threshold: float = 0.30,
    merge_similarity: float = 0.55,
) -> dict[str, Any]:
    """Generate a budget-aware keep/merge/archive/prune plan with explanations."""
    if max_items is not None and max_items < 0:
        raise ValueError("max_items must be non-negative")
    if max_tokens is not None and max_tokens < 0:
        raise ValueError("max_tokens must be non-negative")
    normed, ref_ts = _prepare_memories(memories, reference_time)
    scored = [
        _score_one(m, curve, half_life_days, archive_threshold, prune_threshold)
        for m in normed
    ]
    scored.sort(key=lambda s: (not s["pinned"], -s["retention_score"], s["id"]))
    merge_pairs = _find_overlaps(normed, min_similarity=merge_similarity)

    keep: list[dict[str, Any]] = []
    archive: list[dict[str, Any]] = []
    prune: list[dict[str, Any]] = []
    kept_tokens = 0

    for item in scored:
        if item["pinned"]:
            keep.append(item)
            kept_tokens += item["tokens"]
            continue
        if item["action"] == "prune":
            prune.append(item)
            continue
        if item["action"] == "archive":
            archive.append(item)
            continue
        over_items = max_items is not None and len(keep) >= max_items
        over_tokens = max_tokens is not None and (kept_tokens + item["tokens"] > max_tokens)
        if over_items or over_tokens:
            item["action"] = "archive"
            item["reason"] = (
                "Exceeded max_items budget" if over_items else "Exceeded max_tokens budget"
            )
            archive.append(item)
        else:
            keep.append(item)
            kept_tokens += item["tokens"]

    return {
        "curve": curve,
        "reference_time": ref_ts.isoformat() if ref_ts else None,
        "budgets": {"max_items": max_items, "max_tokens": max_tokens},
        "summary": {
            "total_input": len(scored),
            "keep_count": len(keep),
            "archive_count": len(archive),
            "prune_count": len(prune),
            "merge_candidate_pairs": len(merge_pairs),
            "kept_tokens": kept_tokens,
            "reclaimed_tokens": sum(x["tokens"] for x in archive) + sum(x["tokens"] for x in prune),
        },
        "keep": keep,
        "archive": archive,
        "prune": prune,
        "merge_candidates": merge_pairs,
    }


def simulate_retention(
    memories: list[dict[str, Any]],
    days: int = 90,
    step_days: int = 15,
    daily_new_items: int = 0,
    avg_new_tokens: int = 40,
    max_items: int | None = None,
    max_tokens: int | None = None,
    curve: str = "ebbinghaus",
    half_life_days: float = 30.0,
    prune_threshold: float = 0.30,
    reference_time: str | None = None,
) -> dict[str, Any]:
    """Deterministically simulate memory pool size and retention across N days."""
    if days < 1 or days > 730:
        raise ValueError("days must be between 1 and 730")
    if step_days < 1:
        raise ValueError("step_days must be positive")
    normed, _ = _prepare_memories(memories, reference_time)
    checkpoints = list(range(0, days + 1, step_days))
    if checkpoints[-1] != days:
        checkpoints.append(days)

    timeline: list[dict[str, Any]] = []
    for day in checkpoints:
        pool = list(normed)
        if daily_new_items > 0 and day > 0:
            for d in range(1, day + 1):
                for slot in range(daily_new_items):
                    pool.append({
                        "id": f"sim-{d}-{slot}",
                        "text": "simulated incoming memory",
                        "source": "simulation",
                        "tags": [],
                        "pinned": False,
                        "access_count": 0,
                        "importance": 0.5,
                        "tokens": max(1, int(avg_new_tokens)),
                        "age_days": float(day - d),
                        "_token_set": {"simulated", "memory"},
                    })
        scored = [
            _score_one(
                m,
                curve,
                half_life_days,
                archive_threshold=max(prune_threshold, 0.55),
                prune_threshold=prune_threshold,
                extra_age_days=float(day) if not m["id"].startswith("sim-") else 0.0,
            )
            for m in pool
        ]
        survivors = [s for s in scored if s["pinned"] or s["action"] != "prune"]
        survivors.sort(key=lambda s: (not s["pinned"], -s["retention_score"], s["id"]))
        active: list[dict[str, Any]] = []
        used_tokens = 0
        for item in survivors:
            if item["pinned"]:
                active.append(item)
                used_tokens += item["tokens"]
                continue
            if max_items is not None and len(active) >= max_items:
                continue
            if max_tokens is not None and used_tokens + item["tokens"] > max_tokens:
                continue
            active.append(item)
            used_tokens += item["tokens"]
        avg_ret = (sum(s["retention_score"] for s in active) / len(active)) if active else 0.0
        timeline.append({
            "day": day,
            "pool_before_prune": len(scored),
            "active_count": len(active),
            "pruned_count": len(scored) - len(active),
            "active_tokens": used_tokens,
            "avg_retention": round(avg_ret, 4),
        })

    return {
        "curve": curve,
        "days": days,
        "half_life_days": half_life_days,
        "prune_threshold": prune_threshold,
        "budgets": {"max_items": max_items, "max_tokens": max_tokens},
        "timeline": timeline,
    }


def find_merge_candidates(
    memories: list[dict[str, Any]],
    min_similarity: float = 0.55,
    same_source_only: bool = False,
) -> dict[str, Any]:
    """Find overlapping memory pairs suitable for consolidation."""
    if not (0.1 <= min_similarity <= 1.0):
        raise ValueError("min_similarity must be within [0.1, 1.0]")
    normed, _ = _prepare_memories(memories, None)
    pairs = _find_overlaps(normed, min_similarity=min_similarity, same_source_only=same_source_only)
    return {
        "total_memories": len(normed),
        "min_similarity": min_similarity,
        "candidate_count": len(pairs),
        "potential_saved_tokens": sum(p["estimated_saved_tokens"] for p in pairs),
        "candidates": pairs,
    }


def explain_score(
    memories: list[dict[str, Any]],
    memory_id: str,
    reference_time: str | None = None,
    curve: str = "ebbinghaus",
    half_life_days: float = 30.0,
    archive_threshold: float = 0.55,
    prune_threshold: float = 0.30,
) -> dict[str, Any]:
    """Explain the retention score calculation for a single memory ID."""
    normed, ref_ts = _prepare_memories(memories, reference_time)
    target = next((m for m in normed if m["id"] == memory_id), None)
    if target is None:
        raise ValueError(f"Memory not found: {memory_id}")
    scored = _score_one(target, curve, half_life_days, archive_threshold, prune_threshold)
    return {
        "memory_id": memory_id,
        "curve": curve,
        "half_life_days": half_life_days,
        "reference_time": ref_ts.isoformat() if ref_ts else None,
        "thresholds": {
            "archive_threshold": archive_threshold,
            "prune_threshold": prune_threshold,
            "gap_to_archive": round(scored["retention_score"] - archive_threshold, 4),
            "gap_to_prune": round(scored["retention_score"] - prune_threshold, 4),
        },
        "weights": {"decay": 0.48, "access_boost": 0.22, "importance": 0.30},
        "explanation": scored,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "score_memories":
            result = score_memories(
                args["memories"],
                reference_time=args.get("reference_time"),
                curve=str(args.get("curve", "ebbinghaus")),
                half_life_days=float(args.get("half_life_days", 30.0)),
                archive_threshold=float(args.get("archive_threshold", 0.55)),
                prune_threshold=float(args.get("prune_threshold", 0.30)),
            )
        elif tool_name == "plan_prune":
            result = plan_prune(
                args["memories"],
                max_items=int(args["max_items"]) if args.get("max_items") is not None else None,
                max_tokens=int(args["max_tokens"]) if args.get("max_tokens") is not None else None,
                reference_time=args.get("reference_time"),
                curve=str(args.get("curve", "ebbinghaus")),
                half_life_days=float(args.get("half_life_days", 30.0)),
                archive_threshold=float(args.get("archive_threshold", 0.55)),
                prune_threshold=float(args.get("prune_threshold", 0.30)),
                merge_similarity=float(args.get("merge_similarity", 0.55)),
            )
        elif tool_name == "simulate_retention":
            result = simulate_retention(
                args["memories"],
                days=int(args.get("days", 90)),
                step_days=int(args.get("step_days", 15)),
                daily_new_items=int(args.get("daily_new_items", 0)),
                avg_new_tokens=int(args.get("avg_new_tokens", 40)),
                max_items=int(args["max_items"]) if args.get("max_items") is not None else None,
                max_tokens=int(args["max_tokens"]) if args.get("max_tokens") is not None else None,
                curve=str(args.get("curve", "ebbinghaus")),
                half_life_days=float(args.get("half_life_days", 30.0)),
                prune_threshold=float(args.get("prune_threshold", 0.30)),
                reference_time=args.get("reference_time"),
            )
        elif tool_name == "find_merge_candidates":
            result = find_merge_candidates(
                args["memories"],
                min_similarity=float(args.get("min_similarity", 0.55)),
                same_source_only=bool(args.get("same_source_only", False)),
            )
        elif tool_name == "explain_score":
            result = explain_score(
                args["memories"],
                args["memory_id"],
                reference_time=args.get("reference_time"),
                curve=str(args.get("curve", "ebbinghaus")),
                half_life_days=float(args.get("half_life_days", 30.0)),
                archive_threshold=float(args.get("archive_threshold", 0.55)),
                prune_threshold=float(args.get("prune_threshold", 0.30)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Memory decay and pruning planner")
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
