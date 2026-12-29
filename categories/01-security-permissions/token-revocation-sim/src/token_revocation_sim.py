"""Deterministic token revocation strategy simulator plugin."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-token-revocation-sim"

TOOL_SPEC = [
    {
        "name": "size_bloom_revocation",
        "description": "Compute optimal Bloom filter bit size, hash count, memory footprint, and empirical FPR.",
        "input_schema": {
            "type": "object",
            "properties": {
                "revoked_count": {"type": "integer"},
                "target_fpr": {"type": "number"},
            },
            "required": ["revoked_count"],
        },
    },
    {
        "name": "model_jti_denylist",
        "description": "Model exact JTI denylist memory footprint, lookup latency, and exposure window.",
        "input_schema": {
            "type": "object",
            "properties": {
                "revocations_per_hour": {"type": "number"},
                "access_ttl_sec": {"type": "integer"},
                "entry_bytes": {"type": "integer"},
                "propagation_sec": {"type": "number"},
                "store_latency_ms": {"type": "number"},
            },
            "required": ["revocations_per_hour"],
        },
    },
    {
        "name": "model_short_ttl_rotation",
        "description": "Model short-TTL access token with refresh-token rotation load and exposure window.",
        "input_schema": {
            "type": "object",
            "properties": {
                "active_tokens": {"type": "integer"},
                "access_ttl_sec": {"type": "integer"},
                "rotation_grace_sec": {"type": "integer"},
                "refresh_latency_ms": {"type": "number"},
            },
            "required": ["active_tokens"],
        },
    },
    {
        "name": "compare_strategies",
        "description": "Compare jti_denylist, bloom_filter, and short_ttl_rotation against target SLAs.",
        "input_schema": {
            "type": "object",
            "properties": {
                "rps": {"type": "number"},
                "active_tokens": {"type": "integer"},
                "revocations_per_hour": {"type": "number"},
                "access_ttl_sec": {"type": "integer"},
                "short_ttl_sec": {"type": "integer"},
                "target_fpr": {"type": "number"},
                "max_exposure_sec": {"type": "number"},
                "max_latency_ms": {"type": "number"},
                "weights": {"type": "object"},
            },
            "required": ["rps", "active_tokens", "revocations_per_hour"],
        },
    },
    {
        "name": "simulate_bloom_probe",
        "description": "Insert revoked JTIs into a pure-Python Bloom filter and evaluate probe hits and false positives.",
        "input_schema": {
            "type": "object",
            "properties": {
                "revoked_jtis": {"type": "array", "items": {"type": "string"}},
                "probe_jtis": {"type": "array", "items": {"type": "string"}},
                "bit_size": {"type": "integer"},
                "hash_count": {"type": "integer"},
            },
            "required": ["revoked_jtis", "probe_jtis"],
        },
    },
]


def _positive_int(val: Any, name: str, minimum: int = 1) -> int:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"'{name}' must be a number.")
    ival = int(val)
    if ival < minimum:
        raise ValueError(f"'{name}' must be >= {minimum}.")
    return ival


def _positive_float(val: Any, name: str, minimum: float = 0.0) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"'{name}' must be a number.")
    fval = float(val)
    if fval < minimum:
        raise ValueError(f"'{name}' must be >= {minimum}.")
    return fval


def size_bloom_revocation(args: dict[str, Any]) -> dict[str, Any]:
    n = _positive_int(args.get("revoked_count"), "revoked_count", 1)
    fpr = _positive_float(args.get("target_fpr", 0.001), "target_fpr", 1e-9)
    if fpr >= 1.0:
        raise ValueError("'target_fpr' must be strictly less than 1.0.")

    ln2 = math.log(2.0)
    m_bits = max(8, int(math.ceil(-(n * math.log(fpr)) / (ln2 * ln2))))
    k_hashes = max(1, int(round((m_bits / n) * ln2)))
    actual_fpr = (1.0 - math.exp(-k_hashes * n / m_bits)) ** k_hashes
    byte_size = (m_bits + 7) // 8
    return {
        "revoked_count": n,
        "target_fpr": fpr,
        "bit_size": m_bits,
        "hash_count": k_hashes,
        "bits_per_item": round(m_bits / n, 2),
        "memory_bytes": byte_size,
        "memory_kb": round(byte_size / 1024.0, 2),
        "memory_mb": round(byte_size / (1024.0 * 1024.0), 4),
        "estimated_fpr": round(actual_fpr, 6),
    }


def model_jti_denylist(args: dict[str, Any]) -> dict[str, Any]:
    rev_per_hr = _positive_float(args.get("revocations_per_hour"), "revocations_per_hour", 0.0)
    ttl_sec = _positive_int(args.get("access_ttl_sec", 900), "access_ttl_sec", 1)
    entry_bytes = _positive_int(args.get("entry_bytes", 96), "entry_bytes", 16)
    prop_sec = _positive_float(args.get("propagation_sec", 2.0), "propagation_sec", 0.0)
    store_latency_ms = _positive_float(args.get("store_latency_ms", 1.5), "store_latency_ms", 0.01)

    steady_entries = int(math.ceil(rev_per_hr * (ttl_sec / 3600.0)))
    # Hash-table overhead multiplier of 1.35 captures pointer/bucket framing.
    mem_bytes = int(math.ceil(steady_entries * entry_bytes * 1.35))
    return {
        "strategy": "jti_denylist",
        "steady_state_entries": steady_entries,
        "access_ttl_sec": ttl_sec,
        "memory_kb": round(mem_bytes / 1024.0, 2),
        "memory_mb": round(mem_bytes / (1024.0 * 1024.0), 4),
        "lookup_p95_ms": round(store_latency_ms * 1.8, 3),
        "exposure_window_sec": round(prop_sec, 2),
        "false_positive_rate": 0.0,
        "shared_state_required": True,
    }


def model_short_ttl_rotation(args: dict[str, Any]) -> dict[str, Any]:
    active_tokens = _positive_int(args.get("active_tokens"), "active_tokens", 1)
    access_ttl_sec = _positive_int(args.get("access_ttl_sec", 120), "access_ttl_sec", 5)
    grace_sec = _positive_int(args.get("rotation_grace_sec", 10), "rotation_grace_sec", 0)
    refresh_latency_ms = _positive_float(args.get("refresh_latency_ms", 8.0), "refresh_latency_ms", 0.1)

    refreshes_per_sec = active_tokens / access_ttl_sec
    # Refresh family records consume ~128 bytes per active session.
    mem_bytes = active_tokens * 128
    effective_p95_ms = 0.08 + (refresh_latency_ms / max(access_ttl_sec / 10.0, 1.0))
    return {
        "strategy": "short_ttl_rotation",
        "active_tokens": active_tokens,
        "access_ttl_sec": access_ttl_sec,
        "rotation_grace_sec": grace_sec,
        "refreshes_per_sec": round(refreshes_per_sec, 2),
        "memory_kb": round(mem_bytes / 1024.0, 2),
        "memory_mb": round(mem_bytes / (1024.0 * 1024.0), 4),
        "lookup_p95_ms": round(effective_p95_ms, 3),
        "exposure_window_sec": float(access_ttl_sec + grace_sec),
        "false_positive_rate": 0.0,
        "reuse_detection": True,
    }


def _score_candidate(
    metrics: dict[str, Any],
    max_exposure_sec: float,
    max_latency_ms: float,
    weights: dict[str, float],
) -> dict[str, Any]:
    exp_ratio = metrics["exposure_window_sec"] / max(max_exposure_sec, 1.0)
    lat_ratio = metrics["lookup_p95_ms"] / max(max_latency_ms, 0.1)
    mem_penalty = min(1.0, metrics["memory_mb"] / 256.0)
    fpr_penalty = min(1.0, metrics["false_positive_rate"] / 0.05)

    exp_score = max(0.0, 100.0 - max(0.0, exp_ratio) * 50.0)
    lat_score = max(0.0, 100.0 - max(0.0, lat_ratio) * 45.0)
    mem_score = max(0.0, 100.0 - mem_penalty * 100.0)
    fpr_score = max(0.0, 100.0 - fpr_penalty * 100.0)

    w_sum = sum(weights.values()) or 1.0
    total = (
        exp_score * weights["exposure"]
        + lat_score * weights["latency"]
        + mem_score * weights["memory"]
        + fpr_score * weights["accuracy"]
    ) / w_sum

    sla_ok = (
        metrics["exposure_window_sec"] <= max_exposure_sec
        and metrics["lookup_p95_ms"] <= max_latency_ms
    )
    return {
        "strategy": metrics["strategy"],
        "score": round(total, 2),
        "sla_compliant": sla_ok,
        "exposure_window_sec": metrics["exposure_window_sec"],
        "lookup_p95_ms": metrics["lookup_p95_ms"],
        "memory_kb": metrics["memory_kb"],
        "memory_mb": metrics["memory_mb"],
        "false_positive_rate": metrics["false_positive_rate"],
        "breakdown": {
            "exposure_score": round(exp_score, 2),
            "latency_score": round(lat_score, 2),
            "memory_score": round(mem_score, 2),
            "accuracy_score": round(fpr_score, 2),
        },
    }


def compare_strategies(args: dict[str, Any]) -> dict[str, Any]:
    rps = _positive_float(args.get("rps"), "rps", 1.0)
    active_tokens = _positive_int(args.get("active_tokens"), "active_tokens", 1)
    rev_per_hr = _positive_float(args.get("revocations_per_hour"), "revocations_per_hour", 0.0)
    access_ttl_sec = _positive_int(args.get("access_ttl_sec", 900), "access_ttl_sec", 5)
    short_ttl_sec = _positive_int(args.get("short_ttl_sec", 60), "short_ttl_sec", 5)
    target_fpr = _positive_float(args.get("target_fpr", 0.001), "target_fpr", 1e-6)
    max_exposure_sec = _positive_float(args.get("max_exposure_sec", 60.0), "max_exposure_sec", 1.0)
    max_latency_ms = _positive_float(args.get("max_latency_ms", 5.0), "max_latency_ms", 0.1)

    raw_w = args.get("weights") or {}
    weights = {
        "exposure": float(raw_w.get("exposure", 0.35)),
        "latency": float(raw_w.get("latency", 0.30)),
        "memory": float(raw_w.get("memory", 0.20)),
        "accuracy": float(raw_w.get("accuracy", 0.15)),
    }

    jti_m = model_jti_denylist({
        "revocations_per_hour": rev_per_hr,
        "access_ttl_sec": access_ttl_sec,
        "store_latency_ms": 1.2 + (rps / 10000.0) * 0.8,
        "propagation_sec": 2.0,
    })

    rev_count = max(1, jti_m["steady_state_entries"])
    bloom_sz = size_bloom_revocation({"revoked_count": rev_count, "target_fpr": target_fpr})
    bloom_m = {
        "strategy": "bloom_filter",
        "memory_kb": bloom_sz["memory_kb"],
        "memory_mb": bloom_sz["memory_mb"],
        "lookup_p95_ms": round(0.05 + bloom_sz["hash_count"] * 0.015, 3),
        "exposure_window_sec": 5.0,
        "false_positive_rate": bloom_sz["estimated_fpr"],
    }

    ttl_m = model_short_ttl_rotation({
        "active_tokens": active_tokens,
        "access_ttl_sec": short_ttl_sec,
        "rotation_grace_sec": 5,
    })

    ranked = [
        _score_candidate(jti_m, max_exposure_sec, max_latency_ms, weights),
        _score_candidate(bloom_m, max_exposure_sec, max_latency_ms, weights),
        _score_candidate(ttl_m, max_exposure_sec, max_latency_ms, weights),
    ]
    ranked.sort(key=lambda item: (1 if item["sla_compliant"] else 0, item["score"]), reverse=True)
    return {
        "workload": {"rps": rps, "active_tokens": active_tokens, "revocations_per_hour": rev_per_hr},
        "constraints": {"max_exposure_sec": max_exposure_sec, "max_latency_ms": max_latency_ms},
        "recommended": ranked[0]["strategy"],
        "ranking": ranked,
    }


def _bloom_positions(item: str, bit_size: int, hash_count: int) -> list[int]:
    raw = item.encode("utf-8")
    h1 = int.from_bytes(hashlib.sha256(raw).digest()[:8], "big")
    h2 = int.from_bytes(hashlib.sha256(b"salt:" + raw).digest()[:8], "big") or 1
    return [(h1 + i * h2) % bit_size for i in range(hash_count)]


def simulate_bloom_probe(args: dict[str, Any]) -> dict[str, Any]:
    revoked = args.get("revoked_jtis")
    probes = args.get("probe_jtis")
    if not isinstance(revoked, list) or not isinstance(probes, list):
        raise ValueError("'revoked_jtis' and 'probe_jtis' must be lists.")
    revoked_clean = [str(x) for x in revoked if str(x)]
    probes_clean = [str(x) for x in probes if str(x)]
    if not revoked_clean:
        raise ValueError("'revoked_jtis' must be non-empty.")

    sized = size_bloom_revocation({"revoked_count": len(revoked_clean), "target_fpr": 0.01})
    bit_size = _positive_int(args.get("bit_size", sized["bit_size"]), "bit_size", 8)
    hash_count = _positive_int(args.get("hash_count", sized["hash_count"]), "hash_count", 1)

    bits = bytearray((bit_size + 7) // 8)
    for jti in revoked_clean:
        for pos in _bloom_positions(jti, bit_size, hash_count):
            bits[pos // 8] |= 1 << (pos % 8)

    revoked_set = set(revoked_clean)
    tp = fp = tn = 0
    probe_results: list[dict[str, Any]] = []
    for jti in probes_clean:
        hit = all((bits[pos // 8] & (1 << (pos % 8))) != 0 for pos in _bloom_positions(jti, bit_size, hash_count))
        actual_revoked = jti in revoked_set
        if actual_revoked and hit:
            verdict = "true_positive"
            tp += 1
        elif (not actual_revoked) and hit:
            verdict = "false_positive"
            fp += 1
        else:
            verdict = "true_negative"
            tn += 1
        probe_results.append({"jti": jti, "bloom_hit": hit, "actually_revoked": actual_revoked, "verdict": verdict})

    negatives = fp + tn
    return {
        "bit_size": bit_size,
        "hash_count": hash_count,
        "inserted_count": len(revoked_clean),
        "probe_count": len(probes_clean),
        "true_positives": tp,
        "false_positives": fp,
        "true_negatives": tn,
        "false_negatives": 0,
        "observed_fpr": round(fp / negatives, 6) if negatives else 0.0,
        "probes": probe_results,
    }


_HANDLERS = {
    "size_bloom_revocation": size_bloom_revocation,
    "model_jti_denylist": model_jti_denylist,
    "model_short_ttl_rotation": model_short_ttl_rotation,
    "compare_strategies": compare_strategies,
    "simulate_bloom_probe": simulate_bloom_probe,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Token revocation strategy simulator CLI.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        tool_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, tool_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
