"""Origin Shield, Cache-Key & Purge Planner - stdlib only.

Analyzes CDN cache-key query-param bloat, surrogate-key purge blast radius,
origin-shield fan-in reduction across PoPs, and builds rate-capped purge plans.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-cdn-origin-shield"

_TRACKING_QUERY_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
    "msclkid",
    "mc_cid",
    "mc_eid",
    "ref",
    "_ts",
    "cb",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_cache_key_bloat",
        "description": "Audit query parameters included in CDN cache keys for cardinality explosion and tracking-param fragmentation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "included_params": {"type": "array", "description": "List of {name, cardinality} query params in cache key."},
                "max_multiplier": {"type": "integer", "description": "Soft key-explosion warning cap (default 20)."},
            },
            "required": ["included_params"],
        },
    },
    {
        "name": "analyze_purge_blast_radius",
        "description": "Map surrogate keys to cached object entries and flag overly broad purge keys exceeding blast-radius caps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "objects": {"type": "array", "description": "List of {id, bytes, tags} cached object entries."},
                "broad_pct_threshold": {"type": "number", "description": "Flag tags covering >= this percent of objects (default 40.0)."},
            },
            "required": ["objects"],
        },
    },
    {
        "name": "model_origin_shield",
        "description": "Model origin-shield fan-in reduction, origin RPS offload, and collapse savings across edge PoPs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edge_pops": {"type": "integer", "description": "Total regional edge PoPs (e.g. 24)."},
                "shield_regions": {"type": "integer", "description": "Number of origin-shield tier nodes (e.g. 2)."},
                "origin_rps_per_pop": {"type": "number", "description": "Cache-miss RPS per edge PoP before shield."},
                "shield_hit_ratio": {"type": "number", "description": "Expected cache hit ratio at shield tier (0..0.98, default 0.65)."},
                "collapse_savings_ratio": {"type": "number", "description": "Request-coalescing savings on simultaneous misses (0..0.6, default 0.15)."},
            },
            "required": ["edge_pops", "shield_regions", "origin_rps_per_pop"],
        },
    },
    {
        "name": "plan_batched_purge",
        "description": "Partition surrogate keys into rate-capped purge waves ordered by priority.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "keys": {"type": "array", "description": "List of {key, priority} or bare string surrogate keys."},
                "keys_per_wave": {"type": "integer", "description": "Maximum surrogate keys per purge batch (default 50)."},
                "wave_interval_sec": {"type": "integer", "description": "Cooldown seconds between purge waves (default 2)."},
            },
            "required": ["keys"],
        },
    },
]


def audit_cache_key_bloat(
    included_params: list[dict[str, Any]],
    max_multiplier: int = 20,
) -> dict[str, Any]:
    """Analyze cache-key fragmentation caused by query parameters."""
    if not isinstance(included_params, list):
        raise ValueError("included_params must be a list")

    cap = max(2, int(max_multiplier))
    raw_multiplier = 1
    clean_multiplier = 1
    strip_candidates: list[str] = []
    high_cardinality: list[dict[str, Any]] = []
    findings: list[dict[str, str]] = []

    for idx, p in enumerate(included_params):
        if not isinstance(p, dict):
            continue
        name = str(p.get("name") or f"param-{idx + 1}").strip()
        card = max(1, int(p.get("cardinality", 1)))
        raw_multiplier *= card
        low = name.lower()
        if low in _TRACKING_QUERY_PARAMS:
            strip_candidates.append(name)
            findings.append(
                {
                    "rule_id": "COS-KEY-001",
                    "severity": "HIGH",
                    "param": name,
                    "message": f"Tracking/cache-busting param '{name}' fragments cache key (cardinality {card}).",
                }
            )
        else:
            clean_multiplier *= card
            if card >= 10:
                high_cardinality.append({"name": name, "cardinality": card})
                findings.append(
                    {
                        "rule_id": "COS-KEY-002",
                        "severity": "MEDIUM",
                        "param": name,
                        "message": f"High-cardinality param '{name}' ({card} values) multiplies cache variants.",
                    }
                )

    if raw_multiplier > cap:
        findings.append(
            {
                "rule_id": "COS-KEY-003",
                "severity": "HIGH" if strip_candidates else "MEDIUM",
                "param": "*",
                "message": f"Total cache-key variant multiplier ({raw_multiplier}x) exceeds threshold ({cap}x).",
            }
        )

    reduction_pct = (
        round((1.0 - (clean_multiplier / raw_multiplier)) * 100.0, 2)
        if raw_multiplier > 0
        else 0.0
    )
    high_count = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "passed": high_count == 0,
        "raw_variant_multiplier": raw_multiplier,
        "clean_variant_multiplier": clean_multiplier,
        "variant_reduction_pct": reduction_pct,
        "strip_candidates": sorted(set(strip_candidates)),
        "high_cardinality_params": high_cardinality,
        "findings": findings,
    }


def analyze_purge_blast_radius(
    objects: list[dict[str, Any]],
    broad_pct_threshold: float = 40.0,
) -> dict[str, Any]:
    """Analyze surrogate-key fan-out and flag overly broad purge tags."""
    if not isinstance(objects, list) or not objects:
        raise ValueError("objects must be a non-empty list")

    thr = max(1.0, min(100.0, float(broad_pct_threshold)))
    total_objs = len(objects)
    total_bytes = 0
    tag_objs: dict[str, set[str]] = {}
    tag_bytes: dict[str, int] = {}

    for idx, obj in enumerate(objects):
        if not isinstance(obj, dict):
            continue
        oid = str(obj.get("id") or f"obj-{idx + 1}")
        sz = max(0, int(obj.get("bytes", 0)))
        total_bytes += sz
        for t in set(str(x).strip() for x in (obj.get("tags") or []) if str(x).strip()):
            tag_objs.setdefault(t, set()).add(oid)
            tag_bytes[t] = tag_bytes.get(t, 0) + sz

    rows: list[dict[str, Any]] = []
    broad_keys: list[str] = []
    for tag, oids in tag_objs.items():
        pct = round((len(oids) / total_objs) * 100.0, 2)
        is_broad = pct >= thr and total_objs >= 2
        if is_broad:
            broad_keys.append(tag)
        rows.append(
            {
                "surrogate_key": tag,
                "object_count": len(oids),
                "object_pct": pct,
                "bytes_invalidated": tag_bytes[tag],
                "broad_risk": is_broad,
            }
        )

    rows.sort(key=lambda r: (-r["object_count"], r["surrogate_key"]))
    return {
        "total_objects": total_objs,
        "total_bytes": total_bytes,
        "unique_key_count": len(rows),
        "broad_pct_threshold": thr,
        "broad_key_count": len(broad_keys),
        "broad_keys": sorted(broad_keys),
        "keys": rows,
    }


def model_origin_shield(
    edge_pops: int,
    shield_regions: int,
    origin_rps_per_pop: float,
    shield_hit_ratio: float = 0.65,
    collapse_savings_ratio: float = 0.15,
) -> dict[str, Any]:
    """Compare direct edge-to-origin load vs regional shield-tier fan-in."""
    pops = max(1, int(edge_pops))
    shields = max(1, min(pops, int(shield_regions)))
    miss_rps = max(0.0, float(origin_rps_per_pop))
    hit_r = max(0.0, min(0.98, float(shield_hit_ratio)))
    collapse_r = max(0.0, min(0.6, float(collapse_savings_ratio)))

    direct_rps = pops * miss_rps
    after_hit_rps = direct_rps * (1.0 - hit_r)
    shielded_rps = after_hit_rps * (1.0 - collapse_r)
    reduction_pct = round((1.0 - (shielded_rps / direct_rps)) * 100.0, 2) if direct_rps > 0 else 0.0
    fan_in_ratio = round(pops / shields, 2)

    return {
        "edge_pops": pops,
        "shield_regions": shields,
        "fan_in_ratio": fan_in_ratio,
        "direct_origin_rps": round(direct_rps, 2),
        "shielded_origin_rps": round(shielded_rps, 2),
        "saved_origin_rps": round(direct_rps - shielded_rps, 2),
        "origin_reduction_pct": reduction_pct,
        "shield_hit_ratio": hit_r,
        "collapse_savings_ratio": collapse_r,
    }


def plan_batched_purge(
    keys: list[Any],
    keys_per_wave: int = 50,
    wave_interval_sec: int = 2,
) -> dict[str, Any]:
    """Group surrogate keys into rate-capped purge waves ordered by priority."""
    if not isinstance(keys, list):
        raise ValueError("keys must be a list")
    batch_sz = max(1, min(500, int(keys_per_wave)))
    interval = max(0, min(300, int(wave_interval_sec)))

    prio_rank = {"high": 0, "normal": 1, "low": 2}
    seen: set[str] = set()
    items: list[tuple[int, str]] = []
    deduped = 0

    for entry in keys:
        if isinstance(entry, dict):
            k = str(entry.get("key") or "").strip()
            p = str(entry.get("priority") or "normal").strip().lower()
        else:
            k = str(entry).strip()
            p = "normal"
        if not k:
            continue
        if k in seen:
            deduped += 1
            continue
        seen.add(k)
        items.append((prio_rank.get(p, 1), k))

    items.sort(key=lambda pair: (pair[0], pair[1]))
    ordered_keys = [k for _, k in items]
    waves: list[dict[str, Any]] = []
    for idx in range(0, len(ordered_keys), batch_sz):
        chunk = ordered_keys[idx : idx + batch_sz]
        wave_num = (idx // batch_sz) + 1
        waves.append(
            {
                "wave": wave_num,
                "offset_sec": (wave_num - 1) * interval,
                "key_count": len(chunk),
                "keys": chunk,
            }
        )

    total_sec = (len(waves) - 1) * interval if waves else 0
    return {
        "unique_key_count": len(ordered_keys),
        "deduped_count": deduped,
        "keys_per_wave": batch_sz,
        "wave_count": len(waves),
        "total_duration_sec": total_sec,
        "waves": waves,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "audit_cache_key_bloat":
        return audit_cache_key_bloat(
            included_params=args["included_params"],
            max_multiplier=args.get("max_multiplier", 20),
        )
    if name == "analyze_purge_blast_radius":
        return analyze_purge_blast_radius(
            objects=args["objects"],
            broad_pct_threshold=args.get("broad_pct_threshold", 40.0),
        )
    if name == "model_origin_shield":
        return model_origin_shield(
            edge_pops=args["edge_pops"],
            shield_regions=args["shield_regions"],
            origin_rps_per_pop=args["origin_rps_per_pop"],
            shield_hit_ratio=args.get("shield_hit_ratio", 0.65),
            collapse_savings_ratio=args.get("collapse_savings_ratio", 0.15),
        )
    if name == "plan_batched_purge":
        return plan_batched_purge(
            keys=args["keys"],
            keys_per_wave=args.get("keys_per_wave", 50),
            wave_interval_sec=args.get("wave_interval_sec", 2),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Origin Shield, Cache-Key & Purge Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
