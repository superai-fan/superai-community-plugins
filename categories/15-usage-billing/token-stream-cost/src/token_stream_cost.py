"""Streaming Chunk Overhead & Output Modeler (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-token-stream-cost"

# Standard normal quantiles for p50, p90, p95, p99
_Z_SCORES = {"p50": 0.0, "p90": 1.2816, "p95": 1.6449, "p99": 2.3263}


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


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return sorted_vals[lo]
    w = rank - lo
    return sorted_vals[lo] * (1.0 - w) + sorted_vals[hi] * w


def model_lognormal_output_cost(
    monthly_requests: float,
    median_output_tokens: float,
    sigma: float = 0.7,
    output_price_per_1m: float = 15.0,
    tokens_per_second: float = 55.0,
    ttft_ms: float = 450.0,
    chunk_bytes_overhead: int = 160,
    tokens_per_chunk: float = 1.5,
) -> dict[str, Any]:
    """Model lognormal output token distribution, tail costs, latency, and SSE overhead."""
    reqs = _require_non_negative(monthly_requests, "monthly_requests")
    med = _require_positive(median_output_tokens, "median_output_tokens")
    sig = _require_non_negative(sigma, "sigma")
    if sig > 2.5:
        raise ValueError("sigma must be <= 2.5")
    price = _require_non_negative(output_price_per_1m, "output_price_per_1m")
    tps = _require_positive(tokens_per_second, "tokens_per_second")
    ttft = _require_non_negative(ttft_ms, "ttft_ms")
    if isinstance(chunk_bytes_overhead, bool) or not isinstance(chunk_bytes_overhead, int) or chunk_bytes_overhead < 0:
        raise ValueError("chunk_bytes_overhead must be a non-negative integer")
    tpc = _require_positive(tokens_per_chunk, "tokens_per_chunk")

    mu = math.log(med)
    mean_tokens = math.exp(mu + 0.5 * sig * sig)
    quantiles: dict[str, dict[str, float]] = {}
    for label, z in _Z_SCORES.items():
        toks = math.exp(mu + z * sig)
        cost_1k = (toks * 1000.0 / 1_000_000.0) * price
        e2e_sec = ttft / 1000.0 + toks / tps
        quantiles[label] = {
            "output_tokens": round(toks, 1),
            "cost_per_1k_requests_usd": round(cost_1k, 4),
            "e2e_latency_sec": round(e2e_sec, 2),
        }

    mean_cost_monthly = (reqs * mean_tokens / 1_000_000.0) * price
    median_cost_monthly = (reqs * med / 1_000_000.0) * price
    tail_multiplier = mean_tokens / med
    chunks_per_req = mean_tokens / tpc
    payload_bytes_per_req = mean_tokens * 4.0
    sse_overhead_bytes_per_req = chunks_per_req * chunk_bytes_overhead
    monthly_wire_gb = reqs * (payload_bytes_per_req + sse_overhead_bytes_per_req) / (1024.0 ** 3)
    overhead_ratio_pct = (sse_overhead_bytes_per_req / max(1.0, payload_bytes_per_req + sse_overhead_bytes_per_req)) * 100.0

    return {
        "plugin_id": PLUGIN_ID,
        "distribution": {
            "median_output_tokens": round(med, 1),
            "mean_output_tokens": round(mean_tokens, 1),
            "sigma": sig,
            "mean_to_median_multiplier": round(tail_multiplier, 3),
        },
        "quantiles": quantiles,
        "monthly_projection": {
            "requests": round(reqs),
            "median_assumed_cost_usd": round(median_cost_monthly, 2),
            "expected_mean_cost_usd": round(mean_cost_monthly, 2),
            "tail_underestimation_usd": round(mean_cost_monthly - median_cost_monthly, 2),
            "monthly_wire_gb": round(monthly_wire_gb, 3),
            "sse_framing_overhead_pct": round(overhead_ratio_pct, 2),
        },
    }


def analyze_empirical_stream_logs(
    output_token_counts: list[int | float],
    output_price_per_1m: float = 15.0,
    chunk_bytes_overhead: int = 160,
    tokens_per_chunk: float = 1.5,
) -> dict[str, Any]:
    """Summarize empirical streaming output counts, skew, and SSE framing bytes."""
    if not isinstance(output_token_counts, list) or not output_token_counts:
        raise ValueError("output_token_counts must be a non-empty list")
    vals = sorted(_require_non_negative(v, "output_token_counts[]") for v in output_token_counts)
    price = _require_non_negative(output_price_per_1m, "output_price_per_1m")
    if isinstance(chunk_bytes_overhead, bool) or not isinstance(chunk_bytes_overhead, int) or chunk_bytes_overhead < 0:
        raise ValueError("chunk_bytes_overhead must be a non-negative integer")
    tpc = _require_positive(tokens_per_chunk, "tokens_per_chunk")

    total_tokens = sum(vals)
    mean_t = total_tokens / len(vals)
    p50 = _percentile(vals, 50.0)
    p90 = _percentile(vals, 90.0)
    p95 = _percentile(vals, 95.0)
    p99 = _percentile(vals, 99.0)
    top_10_cutoff = p90
    top_10_tokens = sum(v for v in vals if v >= top_10_cutoff)
    top_10_share = (top_10_tokens / total_tokens * 100.0) if total_tokens > 0.0 else 0.0

    total_cost = (total_tokens / 1_000_000.0) * price
    total_chunks = total_tokens / tpc
    payload_bytes = total_tokens * 4.0
    framing_bytes = total_chunks * chunk_bytes_overhead
    wire_mb = (payload_bytes + framing_bytes) / (1024.0 * 1024.0)

    return {
        "plugin_id": PLUGIN_ID,
        "sample_count": len(vals),
        "total_output_tokens": round(total_tokens),
        "total_output_cost_usd": round(total_cost, 4),
        "mean_output_tokens": round(mean_t, 2),
        "quantiles": {
            "p50": round(p50, 2),
            "p90": round(p90, 2),
            "p95": round(p95, 2),
            "p99": round(p99, 2),
            "max": round(vals[-1], 2),
        },
        "skew_mean_to_p50": round(mean_t / p50, 3) if p50 > 0.0 else 0.0,
        "top_10pct_token_share_pct": round(top_10_share, 2),
        "sse_overhead": {
            "estimated_chunks": round(total_chunks),
            "wire_mb": round(wire_mb, 3),
            "framing_share_pct": round((framing_bytes / max(1.0, payload_bytes + framing_bytes)) * 100.0, 2),
        },
    }


def estimate_abort_refund_savings(
    monthly_requests: float,
    avg_full_output_tokens: float,
    abort_rate_pct: float = 15.0,
    avg_abort_progress_pct: float = 35.0,
    inflight_lag_tokens: float = 20.0,
    output_price_per_1m: float = 15.0,
) -> dict[str, Any]:
    """Estimate tokens and dollars saved when clients abort streaming responses early."""
    reqs = _require_non_negative(monthly_requests, "monthly_requests")
    full_t = _require_non_negative(avg_full_output_tokens, "avg_full_output_tokens")
    abort_rate = _require_non_negative(abort_rate_pct, "abort_rate_pct")
    if abort_rate > 100.0:
        raise ValueError("abort_rate_pct must be <= 100")
    prog = _require_non_negative(avg_abort_progress_pct, "avg_abort_progress_pct")
    if prog > 100.0:
        raise ValueError("avg_abort_progress_pct must be <= 100")
    lag = _require_non_negative(inflight_lag_tokens, "inflight_lag_tokens")
    price = _require_non_negative(output_price_per_1m, "output_price_per_1m")

    aborted_reqs = reqs * (abort_rate / 100.0)
    generated_on_abort = min(full_t, full_t * (prog / 100.0) + lag)
    tokens_saved_per_abort = max(0.0, full_t - generated_on_abort)
    baseline_tokens = reqs * full_t
    saved_tokens = aborted_reqs * tokens_saved_per_abort
    baseline_cost = (baseline_tokens / 1_000_000.0) * price
    saved_cost = (saved_tokens / 1_000_000.0) * price

    return {
        "plugin_id": PLUGIN_ID,
        "aborted_requests": round(aborted_reqs),
        "tokens_billed_per_abort": round(generated_on_abort, 1),
        "tokens_saved_per_abort": round(tokens_saved_per_abort, 1),
        "baseline_monthly_cost_usd": round(baseline_cost, 2),
        "optimized_monthly_cost_usd": round(baseline_cost - saved_cost, 2),
        "monthly_savings_usd": round(saved_cost, 2),
        "savings_pct": round((saved_cost / baseline_cost) * 100.0, 2) if baseline_cost > 0.0 else 0.0,
    }


def simulate_max_token_cap(
    output_token_counts: list[int | float],
    candidate_caps: list[int] | None = None,
    output_price_per_1m: float = 15.0,
) -> dict[str, Any]:
    """Evaluate max_tokens caps showing savings vs truncation rate over real outputs."""
    if not isinstance(output_token_counts, list) or not output_token_counts:
        raise ValueError("output_token_counts must be a non-empty list")
    vals = [_require_non_negative(v, "output_token_counts[]") for v in output_token_counts]
    price = _require_non_negative(output_price_per_1m, "output_price_per_1m")
    if candidate_caps is None:
        caps = [256, 512, 1024, 2048]
    else:
        if not isinstance(candidate_caps, list) or not candidate_caps:
            raise ValueError("candidate_caps must be a non-empty list")
        caps = []
        for c in candidate_caps:
            if isinstance(c, bool) or not isinstance(c, int) or c <= 0:
                raise ValueError("candidate_caps entries must be positive integers")
            caps.append(c)

    base_total = sum(vals)
    base_cost = (base_total / 1_000_000.0) * price
    rows: list[dict[str, Any]] = []
    for cap in sorted(caps):
        capped_vals = [min(v, float(cap)) for v in vals]
        truncated = sum(1 for v in vals if v > cap)
        capped_cost = (sum(capped_vals) / 1_000_000.0) * price
        sav = base_cost - capped_cost
        rows.append(
            {
                "max_tokens_cap": cap,
                "truncated_count": truncated,
                "truncation_rate_pct": round((truncated / len(vals)) * 100.0, 2),
                "cost_usd": round(capped_cost, 4),
                "savings_usd": round(sav, 4),
                "savings_pct": round((sav / base_cost) * 100.0, 2) if base_cost > 0.0 else 0.0,
            }
        )
    return {
        "plugin_id": PLUGIN_ID,
        "sample_count": len(vals),
        "baseline_cost_usd": round(base_cost, 4),
        "caps": rows,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "model_lognormal_output_cost",
        "description": "Model lognormal output length distribution, tail costs, latency, and SSE overhead.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_requests", "median_output_tokens"],
            "properties": {
                "monthly_requests": {"type": "number", "minimum": 0},
                "median_output_tokens": {"type": "number", "exclusiveMinimum": 0},
                "sigma": {"type": "number", "default": 0.7},
                "output_price_per_1m": {"type": "number", "default": 15.0},
            },
        },
    },
    {
        "name": "analyze_empirical_stream_logs",
        "description": "Analyze observed streaming output lengths for quantiles, skew, and wire overhead.",
        "inputSchema": {
            "type": "object",
            "required": ["output_token_counts"],
            "properties": {
                "output_token_counts": {"type": "array", "minItems": 1},
                "output_price_per_1m": {"type": "number", "default": 15.0},
            },
        },
    },
    {
        "name": "estimate_abort_refund_savings",
        "description": "Estimate monthly token and dollar savings from early client stream aborts.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_requests", "avg_full_output_tokens"],
            "properties": {
                "monthly_requests": {"type": "number", "minimum": 0},
                "avg_full_output_tokens": {"type": "number", "minimum": 0},
                "abort_rate_pct": {"type": "number", "default": 15.0},
                "avg_abort_progress_pct": {"type": "number", "default": 35.0},
                "inflight_lag_tokens": {"type": "number", "default": 20.0},
            },
        },
    },
    {
        "name": "simulate_max_token_cap",
        "description": "Evaluate max_tokens caps comparing dollar savings vs truncation rate.",
        "inputSchema": {
            "type": "object",
            "required": ["output_token_counts"],
            "properties": {
                "output_token_counts": {"type": "array", "minItems": 1},
                "candidate_caps": {"type": "array", "items": {"type": "integer"}},
                "output_price_per_1m": {"type": "number", "default": 15.0},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the streaming output cost modeler."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "model_lognormal_output_cost":
        return model_lognormal_output_cost(**args)
    if name == "analyze_empirical_stream_logs":
        return analyze_empirical_stream_logs(**args)
    if name == "estimate_abort_refund_savings":
        return estimate_abort_refund_savings(**args)
    if name == "simulate_max_token_cap":
        return simulate_max_token_cap(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Streaming Chunk Overhead & Output Modeler")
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
