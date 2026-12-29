"""Pure-stdlib streaming chat/LLM latency, throughput, stall, jitter, and SLA analyzer."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-turn-latency-stats"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_turn_metrics",
        "description": "Compute TTFT, TPOT/ITL, total latency, and tokens/sec from one turn's chunk timestamps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request_start_ms": {"type": "number"},
                "chunk_times_ms": {"type": "array", "items": {"type": "number"}},
                "output_tokens": {"type": "integer"},
            },
            "required": ["request_start_ms", "chunk_times_ms"],
        },
    },
    {
        "name": "summarize_latency_run",
        "description": "Aggregate p50/p90/p95/p99 percentiles, mean, std, and SLA breaches across multiple turn samples.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples": {"type": "array", "items": {"type": "object"}},
                "sla": {"type": "object"},
            },
            "required": ["samples"],
        },
    },
    {
        "name": "detect_stream_stalls",
        "description": "Detect mid-stream stall pauses and compute inter-token latency jitter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunk_times_ms": {"type": "array", "items": {"type": "number"}},
                "stall_threshold_ms": {"type": "number"},
            },
            "required": ["chunk_times_ms"],
        },
    },
    {
        "name": "compare_endpoint_runs",
        "description": "Compare baseline vs candidate endpoint latency runs with deltas and regression flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_samples": {"type": "array", "items": {"type": "object"}},
                "candidate_samples": {"type": "array", "items": {"type": "object"}},
                "baseline_name": {"type": "string"},
                "candidate_name": {"type": "string"},
            },
            "required": ["baseline_samples", "candidate_samples"],
        },
    },
    {
        "name": "render_latency_report",
        "description": "Render a latency run summary or endpoint comparison as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "summary": {"type": "object"},
                "comparison": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
        },
    },
]


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return round(sorted_vals[lo], 2)
    return round(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (rank - lo), 2)


def _dist_stats(values: list[float]) -> dict[str, float | int]:
    if not values:
        return {"count": 0, "min_ms": 0.0, "mean_ms": 0.0, "std_ms": 0.0, "p50_ms": 0.0, "p90_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0, "max_ms": 0.0}
    sv = sorted(float(v) for v in values)
    mean = sum(sv) / len(sv)
    var = sum((x - mean) ** 2 for x in sv) / len(sv) if len(sv) > 1 else 0.0
    return {
        "count": len(sv),
        "min_ms": round(sv[0], 2),
        "mean_ms": round(mean, 2),
        "std_ms": round(math.sqrt(var), 2),
        "p50_ms": _percentile(sv, 50),
        "p90_ms": _percentile(sv, 90),
        "p95_ms": _percentile(sv, 95),
        "p99_ms": _percentile(sv, 99),
        "max_ms": round(sv[-1], 2),
    }


def detect_stream_stalls(
    chunk_times_ms: list[float],
    stall_threshold_ms: float = 250.0,
) -> dict[str, Any]:
    """Identify mid-stream stalls and calculate inter-token latency jitter."""
    if not isinstance(chunk_times_ms, list) or len(chunk_times_ms) < 2:
        raise ValueError("chunk_times_ms must contain at least 2 timestamps")
    if stall_threshold_ms <= 0:
        raise ValueError("stall_threshold_ms must be positive")
    times = [float(t) for t in chunk_times_ms]
    gaps = [round(times[i] - times[i - 1], 2) for i in range(1, len(times))]
    if any(g < 0 for g in gaps):
        raise ValueError("chunk_times_ms must be monotonically non-decreasing")

    stalls = [
        {"chunk_index": idx + 1, "start_ms": times[idx], "end_ms": times[idx + 1], "gap_ms": gap}
        for idx, gap in enumerate(gaps)
        if gap > stall_threshold_ms
    ]
    mean_gap = sum(gaps) / len(gaps)
    var_gap = sum((g - mean_gap) ** 2 for g in gaps) / len(gaps) if len(gaps) > 1 else 0.0
    std_gap = math.sqrt(var_gap)
    jitter_cv = round(std_gap / mean_gap, 3) if mean_gap > 0 else 0.0
    return {
        "gap_count": len(gaps),
        "stall_threshold_ms": stall_threshold_ms,
        "stall_count": len(stalls),
        "max_gap_ms": round(max(gaps), 2),
        "mean_itl_ms": round(mean_gap, 2),
        "jitter_std_ms": round(std_gap, 2),
        "jitter_cv": jitter_cv,
        "stalls": stalls,
    }


def compute_turn_metrics(
    request_start_ms: float,
    chunk_times_ms: list[float],
    output_tokens: int | None = None,
) -> dict[str, Any]:
    """Compute TTFT, TPOT/ITL, total duration, and tokens/sec for a streaming turn."""
    if not isinstance(chunk_times_ms, list) or not chunk_times_ms:
        raise ValueError("chunk_times_ms must be a non-empty list of numbers")
    start = float(request_start_ms)
    times = [float(t) for t in chunk_times_ms]
    if times[0] < start:
        raise ValueError("first chunk timestamp cannot precede request_start_ms")
    for idx in range(1, len(times)):
        if times[idx] < times[idx - 1]:
            raise ValueError("chunk_times_ms must be non-decreasing")

    toks = int(output_tokens) if output_tokens is not None else len(times)
    if toks <= 0:
        raise ValueError("output_tokens must be positive")
    ttft_ms = round(times[0] - start, 2)
    total_ms = round(times[-1] - start, 2)
    decode_ms = round(times[-1] - times[0], 2)
    tpot_ms = round(decode_ms / max(1, toks - 1), 2) if toks > 1 else 0.0
    end_to_end_tps = round((toks / (total_ms / 1000.0)), 2) if total_ms > 0 else 0.0
    decode_tps = round(((toks - 1) / (decode_ms / 1000.0)), 2) if decode_ms > 0 and toks > 1 else end_to_end_tps
    itl_stats = _dist_stats([times[i] - times[i - 1] for i in range(1, len(times))]) if len(times) >= 2 else _dist_stats([])
    return {
        "output_tokens": toks,
        "ttft_ms": ttft_ms,
        "decode_ms": decode_ms,
        "total_ms": total_ms,
        "tpot_ms": tpot_ms,
        "tokens_per_sec": decode_tps,
        "end_to_end_tokens_per_sec": end_to_end_tps,
        "itl": itl_stats,
    }


def summarize_latency_run(
    samples: list[dict[str, Any]],
    sla: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Aggregate TTFT, TPOT, total latency, throughput, and SLA breaches over a run."""
    if not isinstance(samples, list) or not samples:
        raise ValueError("samples must be a non-empty list of objects")
    ttfts: list[float] = []
    tpots: list[float] = []
    totals: list[float] = []
    tps_vals: list[float] = []

    for s in samples:
        if not isinstance(s, dict):
            raise ValueError("each sample must be an object")
        if "ttft_ms" in s:
            ttfts.append(float(s["ttft_ms"]))
        if "tpot_ms" in s:
            tpots.append(float(s["tpot_ms"]))
        if "total_ms" in s:
            totals.append(float(s["total_ms"]))
        if "tokens_per_sec" in s:
            tps_vals.append(float(s["tokens_per_sec"]))

    cfg = sla or {}
    breaches: dict[str, int] = {}
    if "max_ttft_ms" in cfg:
        lim = float(cfg["max_ttft_ms"])
        breaches["ttft_over_sla"] = sum(1 for v in ttfts if v > lim)
    if "max_tpot_ms" in cfg:
        lim = float(cfg["max_tpot_ms"])
        breaches["tpot_over_sla"] = sum(1 for v in tpots if v > lim)
    if "max_total_ms" in cfg:
        lim = float(cfg["max_total_ms"])
        breaches["total_over_sla"] = sum(1 for v in totals if v > lim)
    if "min_tokens_per_sec" in cfg:
        lim = float(cfg["min_tokens_per_sec"])
        breaches["tps_below_sla"] = sum(1 for v in tps_vals if v < lim)

    tps_stats = _dist_stats(tps_vals)
    return {
        "sample_count": len(samples),
        "ttft": _dist_stats(ttfts),
        "tpot": _dist_stats(tpots),
        "total": _dist_stats(totals),
        "tokens_per_sec": {
            "mean": tps_stats["mean_ms"],
            "p50": tps_stats["p50_ms"],
            "p95": tps_stats["p95_ms"],
            "min": tps_stats["min_ms"],
            "max": tps_stats["max_ms"],
        },
        "sla_breaches": breaches,
        "sla_passed": sum(breaches.values()) == 0,
    }


def _pct_delta(base: float, cand: float) -> float:
    if base == 0:
        return 0.0
    return round(((cand - base) / base) * 100.0, 2)


def compare_endpoint_runs(
    baseline_samples: list[dict[str, Any]],
    candidate_samples: list[dict[str, Any]],
    baseline_name: str = "baseline",
    candidate_name: str = "candidate",
) -> dict[str, Any]:
    """Compare two endpoint telemetry runs with percentage deltas and regression flags."""
    base = summarize_latency_run(baseline_samples)
    cand = summarize_latency_run(candidate_samples)

    ttft_p95_delta = _pct_delta(float(base["ttft"]["p95_ms"]), float(cand["ttft"]["p95_ms"]))
    tpot_p95_delta = _pct_delta(float(base["tpot"]["p95_ms"]), float(cand["tpot"]["p95_ms"]))
    tps_mean_delta = _pct_delta(float(base["tokens_per_sec"]["mean"]), float(cand["tokens_per_sec"]["mean"]))

    regressions: list[str] = []
    if ttft_p95_delta > 10.0:
        regressions.append(f"ttft_p95_regressed:{ttft_p95_delta}%")
    if tpot_p95_delta > 10.0:
        regressions.append(f"tpot_p95_regressed:{tpot_p95_delta}%")
    if tps_mean_delta < -10.0:
        regressions.append(f"throughput_regressed:{tps_mean_delta}%")

    verdict = "regress" if regressions else ("improve" if (ttft_p95_delta < -5.0 or tps_mean_delta > 5.0) else "neutral")
    return {
        "baseline_name": baseline_name,
        "candidate_name": candidate_name,
        "baseline": base,
        "candidate": cand,
        "deltas_pct": {
            "ttft_p95_pct": ttft_p95_delta,
            "tpot_p95_pct": tpot_p95_delta,
            "tokens_per_sec_mean_pct": tps_mean_delta,
        },
        "regressions": regressions,
        "verdict": verdict,
    }


def render_latency_report(
    summary: dict[str, Any] | None = None,
    comparison: dict[str, Any] | None = None,
    fmt: str = "markdown",
    title: str = "Turn Latency Telemetry Report",
) -> dict[str, Any]:
    """Render a latency summary or endpoint comparison as Markdown or JSON."""
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if summary is None and comparison is None:
        raise ValueError("Provide either summary or comparison")
    payload = comparison if comparison is not None else summary
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, "data": payload}, ensure_ascii=False, indent=2)}

    lines = [f"# {title}", ""]
    if comparison is not None:
        d = comparison.get("deltas_pct", {})
        lines.extend([
            f"- **Comparison**: `{comparison.get('baseline_name')}` vs `{comparison.get('candidate_name')}` — Verdict: **{comparison.get('verdict')}**",
            f"- **TTFT p95 delta**: {d.get('ttft_p95_pct', 0)}% | **TPOT p95 delta**: {d.get('tpot_p95_pct', 0)}% | **TPS mean delta**: {d.get('tokens_per_sec_mean_pct', 0)}%",
        ])
        if comparison.get("regressions"):
            lines.append(f"- **Regressions**: {', '.join(comparison['regressions'])}")
    else:
        ttft = summary.get("ttft", {})
        tpot = summary.get("tpot", {})
        tps = summary.get("tokens_per_sec", {})
        lines.extend([
            f"- **Samples**: {summary.get('sample_count', 0)} | **SLA Passed**: {summary.get('sla_passed', True)}",
            "",
            "| Metric | p50 | p90 | p95 | p99 | Mean |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
            f"| TTFT (ms) | {ttft.get('p50_ms', 0)} | {ttft.get('p90_ms', 0)} | {ttft.get('p95_ms', 0)} | {ttft.get('p99_ms', 0)} | {ttft.get('mean_ms', 0)} |",
            f"| TPOT (ms) | {tpot.get('p50_ms', 0)} | {tpot.get('p90_ms', 0)} | {tpot.get('p95_ms', 0)} | {tpot.get('p99_ms', 0)} | {tpot.get('mean_ms', 0)} |",
            f"| Throughput (tok/s) | {tps.get('p50', 0)} | — | {tps.get('p95', 0)} | — | {tps.get('mean', 0)} |",
        ])
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "compute_turn_metrics":
            result = compute_turn_metrics(
                float(payload["request_start_ms"]),
                payload["chunk_times_ms"],
                int(payload["output_tokens"]) if payload.get("output_tokens") is not None else None,
            )
        elif name == "summarize_latency_run":
            result = summarize_latency_run(payload["samples"], payload.get("sla"))
        elif name == "detect_stream_stalls":
            result = detect_stream_stalls(
                payload["chunk_times_ms"],
                float(payload.get("stall_threshold_ms", 250.0)),
            )
        elif name == "compare_endpoint_runs":
            result = compare_endpoint_runs(
                payload["baseline_samples"],
                payload["candidate_samples"],
                str(payload.get("baseline_name", "baseline")),
                str(payload.get("candidate_name", "candidate")),
            )
        elif name == "render_latency_report":
            result = render_latency_report(
                summary=payload.get("summary"),
                comparison=payload.get("comparison"),
                fmt=str(payload.get("fmt", "markdown")),
                title=str(payload.get("title", "Turn Latency Telemetry Report")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Streaming chat turn latency and throughput analyzer")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
