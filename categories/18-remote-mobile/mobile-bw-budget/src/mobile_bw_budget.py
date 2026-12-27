"""Mobile Network Payload & Latency Budgeter - stdlib only.

Models 3G/4G/5G DNS/TCP/TLS handshakes, RTT penalties, and payload transfer
budgets; flags over-budget assets; and recommends compression and chunking
plans for constrained mobile networks.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-bw-budget"

NETWORK_PROFILES: dict[str, dict[str, Any]] = {
    "3g_slow": {
        "label": "Slow 3G",
        "down_kbps": 400.0,
        "up_kbps": 200.0,
        "rtt_ms": 400.0,
        "dns_rtts": 1.0,
        "tcp_rtts": 1.0,
        "tls_rtts": 1.5,
        "packet_loss_pct": 1.5,
        "overhead_pct": 14.0,
    },
    "3g_fast": {
        "label": "Fast 3G",
        "down_kbps": 1600.0,
        "up_kbps": 750.0,
        "rtt_ms": 150.0,
        "dns_rtts": 1.0,
        "tcp_rtts": 1.0,
        "tls_rtts": 1.0,
        "packet_loss_pct": 0.8,
        "overhead_pct": 11.0,
    },
    "4g_slow": {
        "label": "Slow 4G",
        "down_kbps": 4000.0,
        "up_kbps": 1500.0,
        "rtt_ms": 95.0,
        "dns_rtts": 1.0,
        "tcp_rtts": 1.0,
        "tls_rtts": 1.0,
        "packet_loss_pct": 0.4,
        "overhead_pct": 9.0,
    },
    "4g_fast": {
        "label": "Fast 4G / LTE",
        "down_kbps": 12000.0,
        "up_kbps": 4000.0,
        "rtt_ms": 50.0,
        "dns_rtts": 1.0,
        "tcp_rtts": 1.0,
        "tls_rtts": 1.0,
        "packet_loss_pct": 0.2,
        "overhead_pct": 7.0,
    },
    "5g_mid": {
        "label": "5G Mid-Band",
        "down_kbps": 65000.0,
        "up_kbps": 18000.0,
        "rtt_ms": 22.0,
        "dns_rtts": 1.0,
        "tcp_rtts": 1.0,
        "tls_rtts": 0.5,
        "packet_loss_pct": 0.1,
        "overhead_pct": 6.0,
    },
}

DEFAULT_TYPE_BUDGET_BYTES: dict[str, int] = {
    "html": 50_000,
    "css": 60_000,
    "js": 200_000,
    "image": 250_000,
    "font": 120_000,
    "json": 80_000,
    "other": 150_000,
}

_COMPRESSIBLE_RATIOS: dict[str, float] = {
    "html": 0.28,
    "css": 0.24,
    "js": 0.30,
    "json": 0.22,
    "font": 0.78,
    "image": 0.62,
    "other": 0.85,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_asset_budget",
        "description": "Evaluate mobile assets against per-type byte limits and a target total load-time budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assets": {"type": "array", "description": "List of {name, type, bytes, compressed, critical, origin} asset dicts."},
                "network": {"type": "string", "enum": list(NETWORK_PROFILES.keys()), "description": "Network profile (default 4g_slow)."},
                "budget_ms": {"type": "integer", "description": "Target load-time budget in ms (default 2500)."},
                "type_budgets": {"type": "object", "description": "Optional per-type byte limit overrides."},
                "max_parallel": {"type": "integer", "description": "Concurrent request cap (default 6)."},
            },
            "required": ["assets"],
        },
    },
    {
        "name": "estimate_network_waterfall",
        "description": "Simulate handshake, RTT, and transfer time across 3G/4G/5G network profiles for a given payload and request count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_bytes": {"type": "integer", "description": "Total payload bytes."},
                "request_count": {"type": "integer", "description": "Number of HTTP asset fetches (default 12)."},
                "unique_origins": {"type": "integer", "description": "Number of distinct origins requiring handshakes (default 2)."},
                "tls_resumed": {"type": "boolean", "description": "Assume TLS 0-RTT/1-RTT session resumption (default false)."},
                "direction": {"type": "string", "enum": ["download", "upload"], "description": "Transfer direction (default download)."},
            },
            "required": ["total_bytes"],
        },
    },
    {
        "name": "recommend_optimizations",
        "description": "Generate prioritized compression, image transcoding, and chunking recommendations for mobile assets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assets": {"type": "array", "description": "List of asset dicts."},
                "network": {"type": "string", "enum": list(NETWORK_PROFILES.keys()), "description": "Target network profile (default 4g_slow)."},
            },
            "required": ["assets"],
        },
    },
    {
        "name": "plan_payload_chunks",
        "description": "Calculate recommended chunk size, chunk count, and wave transfer time for constrained mobile links.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_bytes": {"type": "integer", "description": "Payload size in bytes."},
                "network": {"type": "string", "enum": list(NETWORK_PROFILES.keys()), "description": "Target network profile (default 4g_slow)."},
                "max_chunk_ms": {"type": "integer", "description": "Target upper bound transfer time per chunk in ms (default 1500)."},
                "concurrency": {"type": "integer", "description": "Parallel chunks in flight (default 3)."},
                "direction": {"type": "string", "enum": ["download", "upload"], "description": "Transfer direction (default upload)."},
            },
            "required": ["total_bytes"],
        },
    },
]


def _normalize_assets(raw_assets: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_assets, list):
        raise ValueError("assets must be a list")
    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_assets):
        if not isinstance(item, dict):
            raise ValueError(f"assets[{idx}] must be an object")
        name = str(item.get("name") or f"asset-{idx + 1}").strip()
        atype = str(item.get("type") or "other").strip().lower()
        if atype not in DEFAULT_TYPE_BUDGET_BYTES:
            atype = "other"
        raw_bytes = item.get("bytes", 0)
        if isinstance(raw_bytes, bool) or not isinstance(raw_bytes, int) or raw_bytes < 0:
            raise ValueError(f"asset '{name}': bytes must be a non-negative integer")
        normalized.append(
            {
                "name": name,
                "type": atype,
                "bytes": raw_bytes,
                "compressed": bool(item.get("compressed", False)),
                "critical": bool(item.get("critical", atype in ("html", "css", "js"))),
                "origin": str(item.get("origin") or "app.example.com").strip().lower(),
            }
        )
    return normalized


def _simulate_profile(
    cfg: dict[str, Any],
    total_bytes: int,
    request_count: int,
    unique_origins: int,
    tls_resumed: bool,
    direction: str = "download",
    max_parallel: int = 6,
) -> dict[str, Any]:
    bw_kbps = float(cfg["down_kbps"] if direction == "download" else cfg["up_kbps"])
    rtt = float(cfg["rtt_ms"])
    loss_penalty = 1.0 + (float(cfg["packet_loss_pct"]) / 100.0) * 2.5
    effective_bytes = total_bytes * (1.0 + float(cfg["overhead_pct"]) / 100.0) * loss_penalty
    transfer_ms = (effective_bytes * 8.0) / bw_kbps if bw_kbps > 0 else 0.0

    tls_rtts = max(0.0, float(cfg["tls_rtts"]) - (0.5 if tls_resumed else 0.0))
    per_origin_handshake_ms = (float(cfg["dns_rtts"]) + float(cfg["tcp_rtts"]) + tls_rtts) * rtt
    handshake_ms = per_origin_handshake_ms * (1.0 if unique_origins <= 1 else 1.0 + 0.35 * (unique_origins - 1))

    waves = max(0, math.ceil(request_count / max(1, max_parallel)))
    req_rtt_ms = waves * rtt * 0.65
    total_ms = handshake_ms + req_rtt_ms + transfer_ms
    return {
        "label": cfg["label"],
        "bandwidth_kbps": bw_kbps,
        "rtt_ms": rtt,
        "handshake_ms": round(handshake_ms, 1),
        "request_rtt_ms": round(req_rtt_ms, 1),
        "transfer_ms": round(transfer_ms, 1),
        "total_ms": round(total_ms, 1),
        "effective_bytes": int(math.ceil(effective_bytes)),
    }


def estimate_network_waterfall(
    total_bytes: int,
    request_count: int = 12,
    unique_origins: int = 2,
    tls_resumed: bool = False,
    direction: str = "download",
) -> dict[str, Any]:
    """Compare simulated load waterfalls across all mobile network profiles."""
    if isinstance(total_bytes, bool) or not isinstance(total_bytes, int) or total_bytes < 0:
        raise ValueError("total_bytes must be a non-negative integer")
    req_n = max(1, min(500, int(request_count)))
    orig_n = max(1, min(32, int(unique_origins)))
    dir_norm = str(direction or "download").lower()
    if dir_norm not in ("download", "upload"):
        raise ValueError("direction must be download or upload")

    profiles: dict[str, dict[str, Any]] = {}
    for key, cfg in NETWORK_PROFILES.items():
        profiles[key] = _simulate_profile(
            cfg=cfg,
            total_bytes=total_bytes,
            request_count=req_n,
            unique_origins=orig_n,
            tls_resumed=bool(tls_resumed),
            direction=dir_norm,
        )
    return {
        "total_bytes": total_bytes,
        "request_count": req_n,
        "unique_origins": orig_n,
        "direction": dir_norm,
        "profiles": profiles,
    }


def evaluate_asset_budget(
    assets: list[dict[str, Any]],
    network: str = "4g_slow",
    budget_ms: int = 2500,
    type_budgets: dict[str, int] | None = None,
    max_parallel: int = 6,
) -> dict[str, Any]:
    """Audit mobile assets against per-type byte limits and target load-time budget."""
    net_key = str(network or "4g_slow").strip().lower()
    if net_key not in NETWORK_PROFILES:
        raise ValueError(f"Unsupported network profile '{net_key}'")
    norm = _normalize_assets(assets)
    limits = dict(DEFAULT_TYPE_BUDGET_BYTES)
    if isinstance(type_budgets, dict):
        for k, v in type_budgets.items():
            if k in limits and isinstance(v, int) and v > 0:
                limits[k] = v

    total_bytes = sum(a["bytes"] for a in norm)
    critical_bytes = sum(a["bytes"] for a in norm if a["critical"])
    by_type: dict[str, int] = {}
    origins: set[str] = set()
    over_budget_assets: list[dict[str, Any]] = []

    for asset in norm:
        atype = asset["type"]
        by_type[atype] = by_type.get(atype, 0) + asset["bytes"]
        origins.add(asset["origin"])
        if asset["bytes"] > limits[atype]:
            over_budget_assets.append(
                {
                    "name": asset["name"],
                    "type": atype,
                    "bytes": asset["bytes"],
                    "limit_bytes": limits[atype],
                    "excess_bytes": asset["bytes"] - limits[atype],
                }
            )

    over_budget_types = [
        {"type": t, "bytes": b, "limit_bytes": limits[t], "excess_bytes": b - limits[t]}
        for t, b in sorted(by_type.items())
        if b > limits[t]
    ]

    wf = _simulate_profile(
        cfg=NETWORK_PROFILES[net_key],
        total_bytes=total_bytes,
        request_count=max(1, len(norm)),
        unique_origins=max(1, len(origins)),
        tls_resumed=False,
        direction="download",
        max_parallel=max(1, min(16, int(max_parallel))),
    )
    time_passed = wf["total_ms"] <= float(budget_ms)
    passed = time_passed and not over_budget_types

    return {
        "passed": passed,
        "network": net_key,
        "budget_ms": int(budget_ms),
        "estimated_total_ms": wf["total_ms"],
        "time_margin_ms": round(float(budget_ms) - wf["total_ms"], 1),
        "total_bytes": total_bytes,
        "critical_bytes": critical_bytes,
        "asset_count": len(norm),
        "unique_origins": len(origins),
        "by_type_bytes": by_type,
        "over_budget_types": over_budget_types,
        "over_budget_assets": over_budget_assets,
        "waterfall": wf,
    }


def recommend_optimizations(
    assets: list[dict[str, Any]],
    network: str = "4g_slow",
) -> dict[str, Any]:
    """Produce prioritized compression, image conversion, and splitting actions."""
    net_key = str(network or "4g_slow").strip().lower()
    if net_key not in NETWORK_PROFILES:
        raise ValueError(f"Unsupported network profile '{net_key}'")
    norm = _normalize_assets(assets)
    bw_kbps = float(NETWORK_PROFILES[net_key]["down_kbps"])

    recommendations: list[dict[str, Any]] = []
    total_current = sum(a["bytes"] for a in norm)
    total_savings = 0

    for asset in norm:
        atype = asset["type"]
        size = asset["bytes"]
        if size == 0:
            continue

        if atype in ("html", "css", "js", "json") and not asset["compressed"] and size >= 4096:
            target = int(size * _COMPRESSIBLE_RATIOS[atype])
            saved = size - target
            total_savings += saved
            recommendations.append(
                {
                    "asset": asset["name"],
                    "action": "enable_brotli_gzip",
                    "priority": "HIGH" if saved >= 50_000 else "MEDIUM",
                    "current_bytes": size,
                    "projected_bytes": target,
                    "savings_bytes": saved,
                    "est_time_saved_ms": round((saved * 8.0) / bw_kbps, 1),
                    "detail": f"Enable Brotli/gzip for {atype} payload to shrink by ~{round((1 - _COMPRESSIBLE_RATIOS[atype]) * 100)}%.",
                }
            )
        elif atype == "image" and size >= 100_000:
            target = int(size * _COMPRESSIBLE_RATIOS["image"])
            saved = size - target
            total_savings += saved
            recommendations.append(
                {
                    "asset": asset["name"],
                    "action": "transcode_webp_avif",
                    "priority": "HIGH" if size >= 250_000 else "MEDIUM",
                    "current_bytes": size,
                    "projected_bytes": target,
                    "savings_bytes": saved,
                    "est_time_saved_ms": round((saved * 8.0) / bw_kbps, 1),
                    "detail": "Convert large raster image to WebP/AVIF and serve responsive srcset widths.",
                }
            )
        if atype == "js" and size > 180_000:
            chunk_count = max(2, math.ceil(size / 120_000))
            recommendations.append(
                {
                    "asset": asset["name"],
                    "action": "code_split_chunks",
                    "priority": "MEDIUM",
                    "current_bytes": size,
                    "projected_bytes": size,
                    "savings_bytes": 0,
                    "est_time_saved_ms": 0.0,
                    "detail": f"Split monolithic JS bundle into ~{chunk_count} route-level chunks to improve TTI.",
                }
            )

    recommendations.sort(key=lambda r: (r["savings_bytes"], r["priority"] == "HIGH"), reverse=True)
    return {
        "network": net_key,
        "total_current_bytes": total_current,
        "total_projected_bytes": max(0, total_current - total_savings),
        "total_savings_bytes": total_savings,
        "savings_pct": round((total_savings / total_current) * 100.0, 2) if total_current else 0.0,
        "recommendation_count": len(recommendations),
        "recommendations": recommendations,
    }


def plan_payload_chunks(
    total_bytes: int,
    network: str = "4g_slow",
    max_chunk_ms: int = 1500,
    concurrency: int = 3,
    direction: str = "upload",
) -> dict[str, Any]:
    """Plan optimal chunk size and wave schedule for constrained mobile transfers."""
    if isinstance(total_bytes, bool) or not isinstance(total_bytes, int) or total_bytes < 0:
        raise ValueError("total_bytes must be a non-negative integer")
    net_key = str(network or "4g_slow").strip().lower()
    if net_key not in NETWORK_PROFILES:
        raise ValueError(f"Unsupported network profile '{net_key}'")
    dir_norm = str(direction or "upload").lower()
    if dir_norm not in ("download", "upload"):
        raise ValueError("direction must be download or upload")

    cfg = NETWORK_PROFILES[net_key]
    bw_kbps = float(cfg["down_kbps"] if dir_norm == "download" else cfg["up_kbps"])
    target_ms = max(250, min(15000, int(max_chunk_ms)))
    conc = max(1, min(8, int(concurrency)))

    usable_ms = max(100.0, target_ms - float(cfg["rtt_ms"]))
    raw_chunk_bytes = int((bw_kbps * usable_ms) / 8.0 / (1.0 + float(cfg["overhead_pct"]) / 100.0))
    # Snap to clean 16 KiB boundary within [16 KiB, 4 MiB]
    chunk_bytes = max(16384, min(4_194_304, (raw_chunk_bytes // 16384) * 16384 or 16384))
    chunk_count = int(math.ceil(total_bytes / chunk_bytes)) if total_bytes > 0 else 0
    waves = int(math.ceil(chunk_count / conc)) if chunk_count > 0 else 0
    wf = _simulate_profile(cfg, total_bytes, max(1, chunk_count), 1, True, dir_norm, conc)

    return {
        "network": net_key,
        "direction": dir_norm,
        "total_bytes": total_bytes,
        "recommended_chunk_bytes": chunk_bytes,
        "chunk_count": chunk_count,
        "concurrency": conc,
        "wave_count": waves,
        "estimated_total_ms": wf["total_ms"],
        "estimated_total_seconds": round(wf["total_ms"] / 1000.0, 2),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "evaluate_asset_budget":
        return evaluate_asset_budget(
            assets=args["assets"],
            network=args.get("network", "4g_slow"),
            budget_ms=args.get("budget_ms", 2500),
            type_budgets=args.get("type_budgets"),
            max_parallel=args.get("max_parallel", 6),
        )
    if name == "estimate_network_waterfall":
        return estimate_network_waterfall(
            total_bytes=args["total_bytes"],
            request_count=args.get("request_count", 12),
            unique_origins=args.get("unique_origins", 2),
            tls_resumed=args.get("tls_resumed", False),
            direction=args.get("direction", "download"),
        )
    if name == "recommend_optimizations":
        return recommend_optimizations(
            assets=args["assets"],
            network=args.get("network", "4g_slow"),
        )
    if name == "plan_payload_chunks":
        return plan_payload_chunks(
            total_bytes=args["total_bytes"],
            network=args.get("network", "4g_slow"),
            max_chunk_ms=args.get("max_chunk_ms", 1500),
            concurrency=args.get("concurrency", 3),
            direction=args.get("direction", "upload"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mobile Network Payload & Latency Budgeter CLI")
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
