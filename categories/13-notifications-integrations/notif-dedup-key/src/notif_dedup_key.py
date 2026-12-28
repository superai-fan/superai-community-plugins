"""Alert Fingerprinting & Grouping Key Tuner (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import sys
from typing import Any

PLUGIN_ID = "superai-notif-dedup-key"


def _normalize_alerts(alerts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(alerts, list) or not alerts:
        raise ValueError("alerts must be a non-empty list.")
    normalized: list[dict[str, Any]] = []
    for idx, entry in enumerate(alerts):
        if not isinstance(entry, dict):
            raise ValueError(f"Alert entry {idx} must be an object.")
        raw_labels = entry.get("labels", {})
        if not isinstance(raw_labels, dict):
            raise ValueError(f"Alert entry {idx} labels must be an object.")
        labels = {str(k).strip(): str(v).strip() for k, v in raw_labels.items()}
        fault_id = str(entry.get("fault_id", "")).strip()
        ts_seconds = int(entry.get("timestamp_seconds", 0))
        alert_id = str(entry.get("id", f"alert-{idx + 1}")).strip()
        normalized.append(
            {
                "id": alert_id,
                "labels": labels,
                "fault_id": fault_id,
                "timestamp_seconds": ts_seconds,
            }
        )
    return normalized


def _fingerprint(labels: dict[str, str], group_by: list[str], bucket: int | None = None) -> str:
    parts = [f"{k}={labels.get(k, '<missing>')}" for k in sorted(group_by)]
    if bucket is not None:
        parts.append(f"__bucket__={bucket}")
    canonical = "|".join(parts)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def compute_alert_fingerprints(
    alerts: list[dict[str, Any]],
    group_by: list[str],
) -> dict[str, Any]:
    """Compute deterministic SHA-256 fingerprints for alerts given a group_by key."""
    if not isinstance(group_by, list) or not group_by:
        raise ValueError("group_by must be a non-empty list of label names.")
    keys = sorted({str(k).strip() for k in group_by if str(k).strip()})
    if not keys:
        raise ValueError("group_by must contain at least one non-empty label name.")
    items = _normalize_alerts(alerts)

    clusters: dict[str, list[str]] = {}
    records: list[dict[str, Any]] = []
    for alert in items:
        fp = _fingerprint(alert["labels"], keys)
        clusters.setdefault(fp, []).append(alert["id"])
        records.append(
            {
                "id": alert["id"],
                "fingerprint": fp,
                "key_values": {k: alert["labels"].get(k, "<missing>") for k in keys},
            }
        )

    return {
        "group_by": keys,
        "alert_count": len(items),
        "group_count": len(clusters),
        "records": records,
        "clusters": clusters,
    }


def _score_clusters(
    items: list[dict[str, Any]],
    group_by: list[str],
    bucket_seconds: int | None = None,
) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = {}
    missing_label_hits = 0
    for alert in items:
        for k in group_by:
            if k not in alert["labels"]:
                missing_label_hits += 1
        bucket = (
            alert["timestamp_seconds"] // bucket_seconds
            if bucket_seconds is not None and bucket_seconds > 0
            else None
        )
        fp = _fingerprint(alert["labels"], group_by, bucket=bucket)
        groups.setdefault(fp, []).append(alert)

    total_alerts = len(items)
    group_count = len(groups)
    compression_ratio = round(total_alerts / group_count, 3) if group_count else 0.0
    noise_reduction_pct = (
        round(((total_alerts - group_count) / total_alerts) * 100.0, 2)
        if total_alerts
        else 0.0
    )

    has_fault_labels = any(a["fault_id"] for a in items)
    over_merged_groups = 0
    split_faults = 0
    purity_sum = 0
    total_labeled = 0
    fault_to_groups: dict[str, set[str]] = {}

    if has_fault_labels:
        for fp, members in groups.items():
            counts: dict[str, int] = {}
            for m in members:
                if not m["fault_id"]:
                    continue
                counts[m["fault_id"]] = counts.get(m["fault_id"], 0) + 1
                fault_to_groups.setdefault(m["fault_id"], set()).add(fp)
                total_labeled += 1
            if len(counts) > 1:
                over_merged_groups += 1
            if counts:
                purity_sum += max(counts.values())
        split_faults = sum(1 for fps in fault_to_groups.values() if len(fps) > 1)
        purity = round(purity_sum / total_labeled, 4) if total_labeled else 1.0
        distinct_faults = len(fault_to_groups)
        recall_cohesion = (
            round(distinct_faults / sum(len(fps) for fps in fault_to_groups.values()), 4)
            if fault_to_groups
            else 1.0
        )
        f1 = (
            round((2.0 * purity * recall_cohesion) / (purity + recall_cohesion), 4)
            if (purity + recall_cohesion) > 0
            else 0.0
        )
    else:
        purity = 1.0
        recall_cohesion = round(noise_reduction_pct / 100.0, 4)
        f1 = recall_cohesion

    return {
        "group_by": sorted(group_by),
        "alert_count": total_alerts,
        "group_count": group_count,
        "compression_ratio": compression_ratio,
        "noise_reduction_pct": noise_reduction_pct,
        "has_ground_truth_faults": has_fault_labels,
        "purity": purity,
        "cohesion": recall_cohesion,
        "composite_score": f1,
        "over_merged_groups": over_merged_groups,
        "split_faults": split_faults,
        "missing_label_hits": missing_label_hits,
    }


def evaluate_grouping_key(
    alerts: list[dict[str, Any]],
    group_by: list[str],
) -> dict[str, Any]:
    """Evaluate a single group_by combination for compression and over-merging."""
    if not isinstance(group_by, list) or not group_by:
        raise ValueError("group_by must be a non-empty list.")
    keys = sorted({str(k).strip() for k in group_by if str(k).strip()})
    if not keys:
        raise ValueError("group_by must contain at least one label name.")
    items = _normalize_alerts(alerts)
    return _score_clusters(items, keys)


def recommend_best_group_by(
    alerts: list[dict[str, Any]],
    candidates: list[list[str]] | None = None,
    max_keys: int = 3,
    min_purity: float = 0.95,
    top_n: int = 5,
) -> dict[str, Any]:
    """Rank candidate group_by label sets and pick the cleanest noise-reducing key."""
    if max_keys < 1 or top_n < 1:
        raise ValueError("max_keys and top_n must be positive integers.")
    if min_purity <= 0.0 or min_purity > 1.0:
        raise ValueError("min_purity must be in (0, 1].")
    items = _normalize_alerts(alerts)

    candidate_sets: list[list[str]] = []
    seen: set[tuple[str, ...]] = set()
    if candidates:
        for cand in candidates:
            cleaned = tuple(sorted({str(k).strip() for k in cand if str(k).strip()}))
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                candidate_sets.append(list(cleaned))
    else:
        all_labels = sorted({k for a in items for k in a["labels"]})
        if not all_labels:
            raise ValueError("No labels found in alerts to build candidate keys.")
        upper = min(max_keys, len(all_labels))
        for size in range(1, upper + 1):
            for combo in itertools.combinations(all_labels, size):
                if combo not in seen:
                    seen.add(combo)
                    candidate_sets.append(list(combo))

    evaluated = [_score_clusters(items, cand) for cand in candidate_sets]
    evaluated.sort(
        key=lambda r: (
            0 if r["purity"] >= min_purity else 1,
            -r["composite_score"],
            -r["noise_reduction_pct"],
            r["over_merged_groups"],
            len(r["group_by"]),
            r["group_by"],
        )
    )
    best = evaluated[0] if evaluated else None
    return {
        "evaluated_count": len(evaluated),
        "min_purity": min_purity,
        "recommended": best,
        "ranking": evaluated[:top_n],
    }


def simulate_time_bucket_grouping(
    alerts: list[dict[str, Any]],
    group_by: list[str],
    bucket_minutes: int = 15,
) -> dict[str, Any]:
    """Compare unbounded alert grouping against fixed time-bucketed grouping."""
    if bucket_minutes <= 0:
        raise ValueError("bucket_minutes must be positive.")
    keys = sorted({str(k).strip() for k in group_by if str(k).strip()})
    if not keys:
        raise ValueError("group_by must contain at least one label name.")
    items = _normalize_alerts(alerts)
    unbounded = _score_clusters(items, keys, bucket_seconds=None)
    bucketed = _score_clusters(items, keys, bucket_seconds=bucket_minutes * 60)
    return {
        "bucket_minutes": bucket_minutes,
        "unbounded": unbounded,
        "bucketed": bucketed,
        "purity_delta": round(bucketed["purity"] - unbounded["purity"], 4),
        "group_delta": bucketed["group_count"] - unbounded["group_count"],
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_alert_fingerprints",
        "description": "Compute deterministic SHA-256 alert fingerprints for a group_by label list.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "group_by": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["alerts", "group_by"],
        },
    },
    {
        "name": "evaluate_grouping_key",
        "description": "Score a group_by label combination on compression ratio, purity, and over-merge count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "group_by": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["alerts", "group_by"],
        },
    },
    {
        "name": "recommend_best_group_by",
        "description": "Rank candidate group_by label combinations and recommend the highest-scoring clean key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "candidates": {"type": "array", "items": {"type": "array"}},
                "max_keys": {"type": "integer", "default": 3},
                "min_purity": {"type": "number", "default": 0.95},
                "top_n": {"type": "integer", "default": 5},
            },
            "required": ["alerts"],
        },
    },
    {
        "name": "simulate_time_bucket_grouping",
        "description": "Compare unbounded grouping vs fixed time-bucketed alert grouping to avoid stale chaining.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "group_by": {"type": "array", "items": {"type": "string"}},
                "bucket_minutes": {"type": "integer", "default": 15},
            },
            "required": ["alerts", "group_by"],
        },
    },
]

TOOL_HANDLERS = {
    "compute_alert_fingerprints": compute_alert_fingerprints,
    "evaluate_grouping_key": evaluate_grouping_key,
    "recommend_best_group_by": recommend_best_group_by,
    "simulate_time_bucket_grouping": simulate_time_bucket_grouping,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Alert Fingerprinting & Grouping Key Tuner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
