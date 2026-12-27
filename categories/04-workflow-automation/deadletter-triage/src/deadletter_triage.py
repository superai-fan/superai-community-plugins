"""Pure-stdlib dead-letter queue failure clusterer, classifier, and safe replay planner."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-deadletter-triage"

_UUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_ISO_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?\b")
_HEX_RE = re.compile(r"\b0x[0-9a-fA-F]+\b|\b[0-9a-fA-F]{12,}\b")
_NUM_RE = re.compile(r"\b\d+\b")

_TRANSIENT_HINTS = ("timeout", "timed out", "rate limit", "too many requests", "temporarily unavailable", "connection reset", "service unavailable", "bad gateway", "gateway timeout", "overloaded", "deadlock", "throttl")
_POISON_HINTS = ("jsondecodeerror", "schema validation", "invalid payload", "missing required", "keyerror", "valueerror", "typeerror", "deserialize", "malformed", "bad request", "unprocessable", "not found", "forbidden", "unauthorized", "constraint violation")
_TRANSIENT_CODES = {408, 425, 429, 500, 502, 503, 504}
_POISON_CODES = {400, 401, 403, 404, 405, 409, 415, 422}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "cluster_failures",
        "description": "Normalize error messages and cluster DLQ items by canonical failure signature.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "classify_messages",
        "description": "Classify DLQ messages as transient, poison_pill, or unknown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "compute_age_distribution",
        "description": "Compute DLQ age buckets, median/p95 age, and per-queue volumes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "plan_replay_batches",
        "description": "Emit ordered safe replay batches for transient items and quarantine poison pills.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "batch_size": {"type": "integer", "minimum": 1},
                "order": {"type": "string", "enum": ["oldest_first", "newest_first"]},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "emit_triage_report",
        "description": "Generate a combined DLQ triage report with clusters, classifications, and replay plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "batch_size": {"type": "integer", "minimum": 1},
            },
            "required": ["messages"],
        },
    },
]


def _normalize_error(text: str) -> str:
    cleaned = _ISO_RE.sub("<TS>", text.strip())
    cleaned = _UUID_RE.sub("<UUID>", cleaned)
    cleaned = _HEX_RE.sub("<HEX>", cleaned)
    cleaned = _NUM_RE.sub("<N>", cleaned)
    return re.sub(r"\s+", " ", cleaned).lower()


def _sig_hash(normalized: str) -> str:
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:10]


def _classify_one(msg: dict[str, Any]) -> tuple[str, str]:
    raw_err = str(msg.get("error", "")).lower()
    code_raw = msg.get("status_code")
    code = int(code_raw) if code_raw is not None and str(code_raw).isdigit() else None
    attempts = int(msg.get("attempts", 1))

    if code in _POISON_CODES:
        return ("poison_pill", f"non_retryable_status_{code}")
    for hint in _POISON_HINTS:
        if hint in raw_err:
            return ("poison_pill", f"error_pattern:{hint}")
    if code in _TRANSIENT_CODES:
        return ("transient", f"retryable_status_{code}")
    for hint in _TRANSIENT_HINTS:
        if hint in raw_err:
            return ("transient", f"error_pattern:{hint}")
    if attempts >= 8:
        return ("poison_pill", "repeated_failure_exhaustion")
    return ("unknown", "unclassified_error")


def cluster_failures(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Group DLQ messages into canonical normalized failure clusters."""
    if not isinstance(messages, list):
        raise ValueError("messages must be a list of objects")
    clusters: dict[str, dict[str, Any]] = {}

    for idx, msg in enumerate(messages):
        if not isinstance(msg, dict):
            raise ValueError(f"message[{idx}] must be an object")
        mid = str(msg.get("id") or f"msg_{idx + 1}")
        norm = _normalize_error(str(msg.get("error", "unspecified error")))
        sig = _sig_hash(norm)
        cls, _ = _classify_one(msg)
        entry = clusters.get(sig)
        if entry is None:
            clusters[sig] = {
                "signature_id": sig,
                "pattern": norm,
                "classification": cls,
                "count": 1,
                "sample_error": str(msg.get("error", "")),
                "message_ids": [mid],
                "queues": sorted({str(msg.get("queue", "default"))}),
            }
        else:
            entry["count"] += 1
            entry["message_ids"].append(mid)
            q_name = str(msg.get("queue", "default"))
            if q_name not in entry["queues"]:
                entry["queues"].append(q_name)
                entry["queues"].sort()

    ranked = sorted(clusters.values(), key=lambda c: (-c["count"], c["signature_id"]))
    total = len(messages)
    for item in ranked:
        item["share_pct"] = round(item["count"] / total * 100.0, 2) if total else 0.0

    return {
        "total_messages": total,
        "cluster_count": len(ranked),
        "clusters": ranked,
    }


def classify_messages(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify every DLQ message as transient, poison_pill, or unknown."""
    if not isinstance(messages, list):
        raise ValueError("messages must be a list of objects")
    items: list[dict[str, Any]] = []
    counts = {"transient": 0, "poison_pill": 0, "unknown": 0}
    for idx, msg in enumerate(messages):
        mid = str(msg.get("id") or f"msg_{idx + 1}")
        label, reason = _classify_one(msg)
        counts[label] += 1
        items.append({"id": mid, "classification": label, "reason": reason, "queue": str(msg.get("queue", "default"))})
    return {"total_messages": len(messages), "counts": counts, "items": items}


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * (pct / 100.0)
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def compute_age_distribution(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute DLQ age buckets, median/p95/max lag, and per-queue volumes."""
    if not isinstance(messages, list):
        raise ValueError("messages must be a list of objects")
    ages: list[float] = []
    buckets = {"lt_15m": 0, "15m_to_1h": 0, "1h_to_24h": 0, "gt_24h": 0}
    by_queue: dict[str, int] = {}

    for msg in messages:
        age = max(0.0, float(msg.get("age_min", 0.0)))
        ages.append(age)
        q = str(msg.get("queue", "default"))
        by_queue[q] = by_queue.get(q, 0) + 1
        if age < 15.0:
            buckets["lt_15m"] += 1
        elif age < 60.0:
            buckets["15m_to_1h"] += 1
        elif age < 1440.0:
            buckets["1h_to_24h"] += 1
        else:
            buckets["gt_24h"] += 1

    ages.sort()
    return {
        "total_messages": len(messages),
        "age_buckets": buckets,
        "median_age_min": round(_percentile(ages, 50), 2),
        "p95_age_min": round(_percentile(ages, 95), 2),
        "max_age_min": round(max(ages) if ages else 0.0, 2),
        "by_queue": dict(sorted(by_queue.items())),
    }


def plan_replay_batches(
    messages: list[dict[str, Any]],
    batch_size: int = 25,
    order: str = "oldest_first",
) -> dict[str, Any]:
    """Pack safe transient messages into ordered replay batches and quarantine poison pills."""
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")
    if order not in ("oldest_first", "newest_first"):
        raise ValueError("order must be 'oldest_first' or 'newest_first'")

    replayable: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []
    needs_review: list[dict[str, Any]] = []

    for idx, msg in enumerate(messages):
        mid = str(msg.get("id") or f"msg_{idx + 1}")
        label, reason = _classify_one(msg)
        age = float(msg.get("age_min", 0.0))
        entry = {"id": mid, "queue": str(msg.get("queue", "default")), "age_min": age, "reason": reason}
        if label == "transient":
            replayable.append(entry)
        elif label == "poison_pill":
            quarantined.append(entry)
        else:
            needs_review.append(entry)

    reverse = order == "oldest_first"
    replayable.sort(key=lambda m: (m["age_min"], m["id"]), reverse=reverse)
    batches: list[dict[str, Any]] = []
    for start in range(0, len(replayable), batch_size):
        chunk = replayable[start : start + batch_size]
        batches.append({
            "batch_index": len(batches),
            "size": len(chunk),
            "message_ids": [c["id"] for c in chunk],
        })

    return {
        "order": order,
        "batch_size": batch_size,
        "replayable_count": len(replayable),
        "quarantined_count": len(quarantined),
        "needs_review_count": len(needs_review),
        "batch_count": len(batches),
        "batches": batches,
        "quarantined": quarantined,
        "needs_review": needs_review,
    }


def emit_triage_report(messages: list[dict[str, Any]], batch_size: int = 25) -> dict[str, Any]:
    """Emit a comprehensive DLQ triage report combining clustering, age, and replay plan."""
    clusters = cluster_failures(messages)
    cls = classify_messages(messages)
    age = compute_age_distribution(messages)
    replay = plan_replay_batches(messages, batch_size=batch_size)

    notes: list[str] = []
    if replay["quarantined_count"] > 0:
        notes.append(f"Quarantine {replay['quarantined_count']} poison-pill message(s) for schema/payload remediation.")
    if replay["replayable_count"] > 0:
        notes.append(f"Replay {replay['replayable_count']} transient message(s) across {replay['batch_count']} ordered batch(es).")
    if age["age_buckets"]["gt_24h"] > 0:
        notes.append(f"Investigate {age['age_buckets']['gt_24h']} stale message(s) older than 24h before replay.")
    if replay["needs_review_count"] > 0:
        notes.append(f"Manually review {replay['needs_review_count']} unclassified message(s).")

    return {
        "total_messages": len(messages),
        "classifications": cls["counts"],
        "cluster_summary": clusters,
        "age_distribution": age,
        "replay_plan": replay,
        "recommendations": notes,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "cluster_failures":
            result = cluster_failures(args["messages"])
        elif tool_name == "classify_messages":
            result = classify_messages(args["messages"])
        elif tool_name == "compute_age_distribution":
            result = compute_age_distribution(args["messages"])
        elif tool_name == "plan_replay_batches":
            result = plan_replay_batches(
                args["messages"],
                batch_size=int(args.get("batch_size", 25)),
                order=str(args.get("order", "oldest_first")),
            )
        elif tool_name == "emit_triage_report":
            result = emit_triage_report(args["messages"], batch_size=int(args.get("batch_size", 25)))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Dead-letter queue failure triage planner")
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
