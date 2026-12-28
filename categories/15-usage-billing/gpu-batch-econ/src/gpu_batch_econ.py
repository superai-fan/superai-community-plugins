"""Inference Concurrency vs Cost-Per-Token (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-gpu-batch-econ"


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_positive(value: Any, field: str) -> float:
    num = _require_non_negative(value, field)
    if num <= 0.0:
        raise ValueError(f"{field} must be > 0")
    return num


def _require_positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field} must be a positive integer")
    return value


def _estimate_point(
    batch_size: int,
    gpu_hourly_usd: float,
    gpu_count: int,
    base_tps_batch1: float,
    vram_gb: float,
    model_vram_gb: float,
    kv_mb_per_req: float,
    utilization_pct: float,
    base_ttft_ms: float,
    knee_batch: float,
) -> dict[str, Any]:
    total_vram = vram_gb * gpu_count
    kv_gb = (batch_size * kv_mb_per_req) / 1024.0
    vram_used = model_vram_gb + kv_gb
    fits_vram = vram_used <= total_vram * 0.92

    # Smooth memory-bandwidth-to-compute saturation curve
    scaling_factor = batch_size / (1.0 + (batch_size - 1.0) / max(1.0, knee_batch))
    peak_tps = base_tps_batch1 * scaling_factor
    effective_tps = peak_tps * (utilization_pct / 100.0)
    per_req_tps = peak_tps / batch_size
    tpot_ms = 1000.0 / max(1e-6, per_req_tps)
    ttft_ms = base_ttft_ms * (1.0 + 0.035 * (batch_size - 1))

    hourly_cost = gpu_hourly_usd * gpu_count
    tokens_per_hour = effective_tps * 3600.0
    cost_per_1m = (hourly_cost / tokens_per_hour * 1_000_000.0) if tokens_per_hour > 0.0 else 0.0
    return {
        "batch_size": batch_size,
        "fits_vram": fits_vram,
        "vram_used_gb": round(vram_used, 2),
        "vram_capacity_gb": round(total_vram, 2),
        "peak_tps": round(peak_tps, 1),
        "effective_tps": round(effective_tps, 1),
        "per_request_tps": round(per_req_tps, 2),
        "estimated_ttft_ms": round(ttft_ms, 1),
        "estimated_tpot_ms": round(tpot_ms, 2),
        "cost_per_1m_tokens_usd": round(cost_per_1m, 4),
    }


def sweep_batch_economics(
    gpu_hourly_usd: float,
    gpu_count: int = 1,
    base_tps_batch1: float = 48.0,
    vram_gb: float = 80.0,
    model_vram_gb: float = 18.0,
    kv_mb_per_req: float = 512.0,
    utilization_pct: float = 65.0,
    base_ttft_ms: float = 120.0,
    knee_batch: float = 32.0,
    max_tpot_ms: float = 60.0,
    max_ttft_ms: float = 800.0,
    batch_sizes: list[int] | None = None,
) -> dict[str, Any]:
    """Sweep batch sizes and pick lowest cost per 1M tokens meeting VRAM & latency SLAs."""
    hourly = _require_positive(gpu_hourly_usd, "gpu_hourly_usd")
    gpus = _require_positive_int(gpu_count, "gpu_count")
    base_tps = _require_positive(base_tps_batch1, "base_tps_batch1")
    vram = _require_positive(vram_gb, "vram_gb")
    m_vram = _require_non_negative(model_vram_gb, "model_vram_gb")
    kv_mb = _require_non_negative(kv_mb_per_req, "kv_mb_per_req")
    util = _require_positive(utilization_pct, "utilization_pct")
    if util > 100.0:
        raise ValueError("utilization_pct must be <= 100")
    ttft0 = _require_non_negative(base_ttft_ms, "base_ttft_ms")
    knee = _require_positive(knee_batch, "knee_batch")
    tpot_sla = _require_positive(max_tpot_ms, "max_tpot_ms")
    ttft_sla = _require_positive(max_ttft_ms, "max_ttft_ms")

    if batch_sizes is None:
        sizes = [1, 2, 4, 8, 16, 32, 64, 128]
    else:
        if not isinstance(batch_sizes, list) or not batch_sizes:
            raise ValueError("batch_sizes must be a non-empty list")
        sizes = [_require_positive_int(b, "batch_sizes[]") for b in batch_sizes]

    points: list[dict[str, Any]] = []
    for b in sorted(set(sizes)):
        pt = _estimate_point(b, hourly, gpus, base_tps, vram, m_vram, kv_mb, util, ttft0, knee)
        pt["meets_sla"] = bool(
            pt["fits_vram"]
            and pt["estimated_tpot_ms"] <= tpot_sla
            and pt["estimated_ttft_ms"] <= ttft_sla
        )
        points.append(pt)

    feasible = [p for p in points if p["meets_sla"]]
    recommended = min(feasible, key=lambda p: p["cost_per_1m_tokens_usd"]) if feasible else None
    return {
        "plugin_id": PLUGIN_ID,
        "sla_targets": {"max_tpot_ms": tpot_sla, "max_ttft_ms": ttft_sla},
        "recommended": recommended,
        "points": points,
    }


def utilization_cost_curve(
    gpu_hourly_usd: float,
    peak_tps: float,
    gpu_count: int = 1,
    utilizations_pct: list[float] | None = None,
) -> dict[str, Any]:
    """Compute effective cost per 1M tokens across cluster utilization percentages."""
    hourly = _require_positive(gpu_hourly_usd, "gpu_hourly_usd")
    gpus = _require_positive_int(gpu_count, "gpu_count")
    tps = _require_positive(peak_tps, "peak_tps")
    if utilizations_pct is None:
        utils = [15.0, 30.0, 50.0, 70.0, 90.0]
    else:
        if not isinstance(utilizations_pct, list) or not utilizations_pct:
            raise ValueError("utilizations_pct must be a non-empty list")
        utils = [_require_positive(u, "utilizations_pct[]") for u in utilizations_pct]
        if any(u > 100.0 for u in utils):
            raise ValueError("utilizations_pct entries must be <= 100")

    total_hourly = hourly * gpus
    rows: list[dict[str, Any]] = []
    for u in sorted(utils):
        eff_tps = tps * (u / 100.0)
        cost_1m = (total_hourly / (eff_tps * 3600.0)) * 1_000_000.0
        rows.append(
            {
                "utilization_pct": u,
                "effective_tps": round(eff_tps, 1),
                "cost_per_1m_tokens_usd": round(cost_1m, 4),
            }
        )
    return {
        "plugin_id": PLUGIN_ID,
        "hourly_fleet_cost_usd": round(total_hourly, 2),
        "curve": rows,
    }


def compare_selfhost_vs_api(
    monthly_tokens_millions: float,
    selfhost_cost_per_1m_usd: float,
    api_cost_per_1m_usd: float,
    monthly_ops_overhead_usd: float = 500.0,
) -> dict[str, Any]:
    """Compare self-hosted GPU inference cost vs commercial per-token API."""
    toks_m = _require_non_negative(monthly_tokens_millions, "monthly_tokens_millions")
    sh_rate = _require_non_negative(selfhost_cost_per_1m_usd, "selfhost_cost_per_1m_usd")
    api_rate = _require_non_negative(api_cost_per_1m_usd, "api_cost_per_1m_usd")
    ops = _require_non_negative(monthly_ops_overhead_usd, "monthly_ops_overhead_usd")

    selfhost_total = toks_m * sh_rate + ops
    api_total = toks_m * api_rate
    savings = api_total - selfhost_total
    breakeven_m = (ops / (api_rate - sh_rate)) if api_rate > sh_rate else None
    winner = "selfhost" if selfhost_total < api_total else "api"
    return {
        "plugin_id": PLUGIN_ID,
        "recommended": winner,
        "selfhost_monthly_usd": round(selfhost_total, 2),
        "api_monthly_usd": round(api_total, 2),
        "monthly_savings_usd": round(savings, 2),
        "breakeven_tokens_millions": round(breakeven_m, 2) if breakeven_m is not None else None,
    }


def size_gpu_fleet(
    target_peak_tps: float,
    single_replica_tps: float,
    gpu_hourly_usd: float,
    gpus_per_replica: int = 1,
    headroom_pct: float = 20.0,
    include_n_plus_1: bool = True,
) -> dict[str, Any]:
    """Calculate minimum GPU replicas and monthly cost for a peak throughput SLA."""
    target = _require_positive(target_peak_tps, "target_peak_tps")
    rep_tps = _require_positive(single_replica_tps, "single_replica_tps")
    hourly = _require_positive(gpu_hourly_usd, "gpu_hourly_usd")
    gpus_rep = _require_positive_int(gpus_per_replica, "gpus_per_replica")
    headroom = _require_non_negative(headroom_pct, "headroom_pct")

    buffered_tps = target * (1.0 + headroom / 100.0)
    base_replicas = math.ceil(buffered_tps / rep_tps)
    total_replicas = base_replicas + (1 if include_n_plus_1 else 0)
    total_gpus = total_replicas * gpus_rep
    monthly_cost = total_gpus * hourly * 730.0
    return {
        "plugin_id": PLUGIN_ID,
        "buffered_target_tps": round(buffered_tps, 1),
        "base_replicas": base_replicas,
        "total_replicas": total_replicas,
        "total_gpus": total_gpus,
        "fleet_peak_tps": round(total_replicas * rep_tps, 1),
        "monthly_cost_usd": round(monthly_cost, 2),
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sweep_batch_economics",
        "description": "Sweep dynamic batch sizes to minimize cost per 1M tokens within VRAM and latency SLAs.",
        "inputSchema": {
            "type": "object",
            "required": ["gpu_hourly_usd"],
            "properties": {
                "gpu_hourly_usd": {"type": "number", "exclusiveMinimum": 0},
                "gpu_count": {"type": "integer", "default": 1},
                "base_tps_batch1": {"type": "number", "default": 48.0},
                "vram_gb": {"type": "number", "default": 80.0},
                "model_vram_gb": {"type": "number", "default": 18.0},
                "batch_sizes": {"type": "array", "items": {"type": "integer"}},
            },
        },
    },
    {
        "name": "utilization_cost_curve",
        "description": "Compute effective cost per 1M tokens across cluster utilization percentages.",
        "inputSchema": {
            "type": "object",
            "required": ["gpu_hourly_usd", "peak_tps"],
            "properties": {
                "gpu_hourly_usd": {"type": "number", "exclusiveMinimum": 0},
                "peak_tps": {"type": "number", "exclusiveMinimum": 0},
                "gpu_count": {"type": "integer", "default": 1},
                "utilizations_pct": {"type": "array", "items": {"type": "number"}},
            },
        },
    },
    {
        "name": "compare_selfhost_vs_api",
        "description": "Compare monthly self-hosted GPU cost against commercial per-token API spend.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_tokens_millions", "selfhost_cost_per_1m_usd", "api_cost_per_1m_usd"],
            "properties": {
                "monthly_tokens_millions": {"type": "number", "minimum": 0},
                "selfhost_cost_per_1m_usd": {"type": "number", "minimum": 0},
                "api_cost_per_1m_usd": {"type": "number", "minimum": 0},
                "monthly_ops_overhead_usd": {"type": "number", "default": 500.0},
            },
        },
    },
    {
        "name": "size_gpu_fleet",
        "description": "Size minimum GPU replicas and monthly cost for a peak throughput SLA.",
        "inputSchema": {
            "type": "object",
            "required": ["target_peak_tps", "single_replica_tps", "gpu_hourly_usd"],
            "properties": {
                "target_peak_tps": {"type": "number", "exclusiveMinimum": 0},
                "single_replica_tps": {"type": "number", "exclusiveMinimum": 0},
                "gpu_hourly_usd": {"type": "number", "exclusiveMinimum": 0},
                "gpus_per_replica": {"type": "integer", "default": 1},
                "headroom_pct": {"type": "number", "default": 20.0},
                "include_n_plus_1": {"type": "boolean", "default": True},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the GPU batch economics modeler."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "sweep_batch_economics":
        return sweep_batch_economics(**args)
    if name == "utilization_cost_curve":
        return utilization_cost_curve(**args)
    if name == "compare_selfhost_vs_api":
        return compare_selfhost_vs_api(**args)
    if name == "size_gpu_fleet":
        return size_gpu_fleet(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Inference Concurrency vs Cost-Per-Token")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
