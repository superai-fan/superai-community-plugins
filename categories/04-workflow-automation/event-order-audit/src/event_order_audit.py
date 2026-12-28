"""Pure-stdlib distributed event-stream ordering and partition-key skew analyzer."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-event-order-audit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_ordering_issues",
        "description": "Detect per-key sequence regressions, gaps, duplicates, and timestamp inversions.",
        "input_schema": {
            "type": "object",
            "required": ["events"],
            "properties": {
                "events": {"type": "array"},
            },
        },
    },
    {
        "name": "analyze_partition_skew",
        "description": "Compute Gini coefficient, hot-to-mean ratio, and hotspot partitions.",
        "input_schema": {
            "type": "object",
            "required": ["events"],
            "properties": {
                "events": {"type": "array"},
                "partition_count": {"type": "integer"},
                "top_k": {"type": "integer"},
            },
        },
    },
    {
        "name": "estimate_watermark_lag",
        "description": "Estimate event lateness distribution, late-drop rate, and allowed lateness.",
        "input_schema": {
            "type": "object",
            "required": ["events"],
            "properties": {
                "events": {"type": "array"},
                "allowed_lateness_ms": {"type": "number"},
                "target_on_time_rate": {"type": "number"},
            },
        },
    },
    {
        "name": "size_reorder_buffer",
        "description": "Compute reorder-buffer capacity required to achieve target in-order delivery.",
        "input_schema": {
            "type": "object",
            "required": ["events"],
            "properties": {
                "events": {"type": "array"},
                "target_ordered_rate": {"type": "number"},
                "avg_event_bytes": {"type": "integer"},
            },
        },
    },
    {
        "name": "audit_stream_ordering",
        "description": "Run combined ordering, skew, and watermark readiness audit on an event sample.",
        "input_schema": {
            "type": "object",
            "required": ["events"],
            "properties": {
                "events": {"type": "array"},
                "partition_count": {"type": "integer"},
                "allowed_lateness_ms": {"type": "number"},
            },
        },
    },
]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = int(math.floor(rank))
    high = int(math.ceil(rank))
    if low == high:
        return ordered[low]
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def _gini(counts: list[int]) -> float:
    if not counts:
        return 0.0
    total = sum(counts)
    n = len(counts)
    if total == 0 or n <= 1:
        return 0.0
    ordered = sorted(counts)
    weighted = sum((idx + 1) * val for idx, val in enumerate(ordered))
    return (2.0 * weighted) / (n * total) - (n + 1.0) / n


def _validate_events(events: Any) -> list[dict[str, Any]]:
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list")
    cleaned: list[dict[str, Any]] = []
    for idx, raw in enumerate(events):
        if not isinstance(raw, dict):
            raise ValueError(f"events[{idx}] must be an object")
        cleaned.append(dict(raw))
    return cleaned


def detect_ordering_issues(args: dict[str, Any]) -> dict[str, Any]:
    """Detect sequence regressions, gaps, duplicates, and timestamp inversions."""
    events = _validate_events(args.get("events"))
    seen_seq: dict[str, set[int]] = defaultdict(set)
    last_seq: dict[str, int] = {}
    last_ts: dict[str, float] = {}
    max_seq: dict[str, int] = {}

    inversions: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    ts_inversions: list[dict[str, Any]] = []

    for idx, ev in enumerate(events):
        key = str(ev.get("key", "_global"))
        if "seq" in ev and ev["seq"] is not None:
            seq = int(ev["seq"])
            if seq in seen_seq[key]:
                duplicates.append({"index": idx, "key": key, "seq": seq})
            else:
                if key in last_seq:
                    if seq < last_seq[key]:
                        inversions.append({"index": idx, "key": key, "prev_seq": last_seq[key], "seq": seq})
                    elif seq > last_seq[key] + 1:
                        gaps.append({"index": idx, "key": key, "from_seq": last_seq[key] + 1, "to_seq": seq - 1})
                seen_seq[key].add(seq)
                last_seq[key] = seq
                max_seq[key] = max(max_seq.get(key, seq), seq)

        if "event_ts" in ev and ev["event_ts"] is not None:
            ts = float(ev["event_ts"])
            if key in last_ts and ts < last_ts[key]:
                ts_inversions.append(
                    {"index": idx, "key": key, "prev_event_ts": last_ts[key], "event_ts": ts, "delta": round(last_ts[key] - ts, 3)}
                )
            last_ts[key] = max(last_ts.get(key, ts), ts)

    total_issues = len(inversions) + len(duplicates) + len(gaps) + len(ts_inversions)
    return {
        "event_count": len(events),
        "key_count": len(set(seen_seq.keys()) | set(last_ts.keys())),
        "inversion_count": len(inversions),
        "duplicate_count": len(duplicates),
        "gap_count": len(gaps),
        "timestamp_inversion_count": len(ts_inversions),
        "clean_order": total_issues == 0,
        "inversions": inversions[:20],
        "duplicates": duplicates[:20],
        "gaps": gaps[:20],
        "timestamp_inversions": ts_inversions[:20],
    }


def _assign_partition(ev: dict[str, Any], partition_count: int) -> int:
    if "partition" in ev and ev["partition"] is not None:
        part = int(ev["partition"])
        if part < 0:
            raise ValueError("partition index must be >= 0")
        return part
    key = str(ev.get("key", "_global"))
    digest = hashlib.blake2b(key.encode("utf-8"), digest_size=4).digest()
    return int.from_bytes(digest, "big") % partition_count


def analyze_partition_skew(args: dict[str, Any]) -> dict[str, Any]:
    """Measure partition-key skew using Gini coefficient and hot-to-mean ratio."""
    events = _validate_events(args.get("events"))
    part_count = args.get("partition_count")
    if part_count is None:
        explicit_parts = [int(ev["partition"]) for ev in events if ev.get("partition") is not None]
        part_count = (max(explicit_parts) + 1) if explicit_parts else 4
    part_count = max(1, int(part_count))
    top_k = max(1, int(args.get("top_k", 5)))

    counts_map: Counter[int] = Counter()
    for ev in events:
        counts_map[_assign_partition(ev, part_count)] += 1

    all_partitions = [counts_map.get(p, 0) for p in range(part_count)]
    gini = _gini(all_partitions)
    mean_load = len(events) / part_count
    max_load = max(all_partitions) if all_partitions else 0
    hot_ratio = max_load / mean_load if mean_load > 0 else 0.0
    empty_partitions = sum(1 for c in all_partitions if c == 0)

    ranked = sorted(
        (
            {"partition": p, "count": counts_map.get(p, 0), "share": round(counts_map.get(p, 0) / len(events), 4)}
            for p in range(part_count)
        ),
        key=lambda x: (-x["count"], x["partition"]),
    )
    severity = "high" if gini >= 0.45 or hot_ratio >= 2.5 else ("medium" if gini >= 0.25 or hot_ratio >= 1.6 else "low")
    return {
        "event_count": len(events),
        "partition_count": part_count,
        "empty_partitions": empty_partitions,
        "mean_events_per_partition": round(mean_load, 2),
        "max_partition_events": max_load,
        "hot_to_mean_ratio": round(hot_ratio, 3),
        "gini_coefficient": round(gini, 4),
        "skew_severity": severity,
        "hot_partitions": ranked[:top_k],
    }


def estimate_watermark_lag(args: dict[str, Any]) -> dict[str, Any]:
    """Compute watermark lag distribution and late-event drop rates."""
    events = _validate_events(args.get("events"))
    allowed_lateness = args.get("allowed_lateness_ms")
    target_rate = float(args.get("target_on_time_rate", 0.99))
    if not 0.5 <= target_rate <= 1.0:
        raise ValueError("target_on_time_rate must be in [0.5, 1.0]")

    lags: list[float] = []
    max_seen_ts: float | None = None
    out_of_order_lags: list[float] = []

    for ev in events:
        if "event_ts" not in ev or ev["event_ts"] is None:
            continue
        ev_ts = float(ev["event_ts"])
        if max_seen_ts is None or ev_ts > max_seen_ts:
            max_seen_ts = ev_ts
        else:
            out_of_order_lags.append(max_seen_ts - ev_ts)
        ingest_ts = float(ev["ingest_ts"]) if ev.get("ingest_ts") is not None else ev_ts
        lags.append(max(0.0, ingest_ts - ev_ts))

    if not lags:
        raise ValueError("events must contain event_ts fields for watermark analysis")

    recommended_lateness = _percentile(out_of_order_lags if out_of_order_lags else [0.0], target_rate * 100.0)
    cutoff = float(allowed_lateness) if allowed_lateness is not None else recommended_lateness
    late_dropped = sum(1 for lag in out_of_order_lags if lag > cutoff)
    drop_rate = late_dropped / len(lags) if lags else 0.0

    return {
        "sample_count": len(lags),
        "out_of_order_count": len(out_of_order_lags),
        "p50_ingest_lag_ms": round(_percentile(lags, 50.0), 2),
        "p95_ingest_lag_ms": round(_percentile(lags, 95.0), 2),
        "p99_ingest_lag_ms": round(_percentile(lags, 99.0), 2),
        "max_ooo_lateness_ms": round(max(out_of_order_lags) if out_of_order_lags else 0.0, 2),
        "recommended_allowed_lateness_ms": round(recommended_lateness, 2),
        "evaluated_lateness_ms": round(cutoff, 2),
        "late_drop_count": late_dropped,
        "late_drop_rate": round(drop_rate, 4),
    }


def size_reorder_buffer(args: dict[str, Any]) -> dict[str, Any]:
    """Estimate bounded reorder-buffer slot count from sequence displacements."""
    events = _validate_events(args.get("events"))
    target_rate = float(args.get("target_ordered_rate", 0.99))
    if not 0.5 <= target_rate <= 1.0:
        raise ValueError("target_ordered_rate must be in [0.5, 1.0]")
    avg_bytes = max(1, int(args.get("avg_event_bytes", 512)))

    max_seq_by_key: dict[str, int] = {}
    displacements: list[float] = []
    for ev in events:
        if "seq" not in ev or ev["seq"] is None:
            continue
        key = str(ev.get("key", "_global"))
        seq = int(ev["seq"])
        prev_max = max_seq_by_key.get(key)
        if prev_max is not None and seq < prev_max:
            displacements.append(float(prev_max - seq))
        else:
            displacements.append(0.0)
            max_seq_by_key[key] = seq if prev_max is None else max(prev_max, seq)

    if not displacements:
        raise ValueError("events must include seq values to size reorder buffer")

    recommended_slots = int(math.ceil(_percentile(displacements, target_rate * 100.0)))
    max_disp = int(max(displacements))
    return {
        "sample_count": len(displacements),
        "max_displacement": max_disp,
        "p95_displacement": round(_percentile(displacements, 95.0), 2),
        "target_ordered_rate": target_rate,
        "recommended_buffer_slots": max(1, recommended_slots),
        "estimated_buffer_bytes": max(1, recommended_slots) * avg_bytes,
    }


def audit_stream_ordering(args: dict[str, Any]) -> dict[str, Any]:
    """Run an integrated audit over ordering, partition skew, and watermark lag."""
    events = _validate_events(args.get("events"))
    ordering = detect_ordering_issues({"events": events})
    skew_args: dict[str, Any] = {"events": events}
    if args.get("partition_count") is not None:
        skew_args["partition_count"] = args["partition_count"]
    skew = analyze_partition_skew(skew_args)

    watermark: dict[str, Any] | None = None
    if any(ev.get("event_ts") is not None for ev in events):
        wm_args: dict[str, Any] = {"events": events}
        if args.get("allowed_lateness_ms") is not None:
            wm_args["allowed_lateness_ms"] = args["allowed_lateness_ms"]
        watermark = estimate_watermark_lag(wm_args)

    findings: list[dict[str, str]] = []
    score = 100
    if ordering["inversion_count"] > 0:
        findings.append({"severity": "high", "issue": "sequence_inversions", "detail": f"{ordering['inversion_count']} out-of-order seq regressions"})
        score -= 25
    if ordering["duplicate_count"] > 0:
        findings.append({"severity": "medium", "issue": "duplicate_events", "detail": f"{ordering['duplicate_count']} duplicate seq records"})
        score -= 12
    if ordering["gap_count"] > 0:
        findings.append({"severity": "medium", "issue": "sequence_gaps", "detail": f"{ordering['gap_count']} missing seq ranges"})
        score -= 12
    if skew["skew_severity"] == "high":
        findings.append({"severity": "high", "issue": "hot_partition_skew", "detail": f"gini={skew['gini_coefficient']} hot_ratio={skew['hot_to_mean_ratio']}"})
        score -= 22
    elif skew["skew_severity"] == "medium":
        findings.append({"severity": "low", "issue": "moderate_skew", "detail": f"gini={skew['gini_coefficient']}"})
        score -= 8
    if watermark and watermark["late_drop_rate"] > 0.05:
        findings.append({"severity": "high", "issue": "high_late_drop_rate", "detail": f"drop_rate={watermark['late_drop_rate']}"})
        score -= 20

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
        "ordering_summary": {k: ordering[k] for k in ("inversion_count", "duplicate_count", "gap_count", "timestamp_inversion_count")},
        "skew_summary": {k: skew[k] for k in ("gini_coefficient", "hot_to_mean_ratio", "skew_severity")},
        "watermark_summary": watermark,
    }


_DISPATCH = {
    "detect_ordering_issues": detect_ordering_issues,
    "analyze_partition_skew": analyze_partition_skew,
    "estimate_watermark_lag": estimate_watermark_lag,
    "size_reorder_buffer": size_reorder_buffer,
    "audit_stream_ordering": audit_stream_ordering,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with uniform response envelope."""
    handler = _DISPATCH.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments or {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description=PLUGIN_ID)
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
