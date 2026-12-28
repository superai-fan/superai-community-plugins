"""LLM TTFT / TPS / p50/p95/p99 latency and reliability benchmarker.

Pure Python 3.12 stdlib implementation operating on timing samples or a
caller-provided runner callable.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from typing import Any, Callable

PLUGIN_ID = "superai-model-latency-bench"

_DEFAULT_WEIGHTS: dict[str, float] = {
    "ttft": 0.25,
    "latency": 0.25,
    "tps": 0.25,
    "reliability": 0.25,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "benchmark_samples",
        "description": "Compute TTFT, latency percentiles (p50/p95/p99), TPS, reliability, and ranking from timing samples.",
        "inputSchema": {
            "type": "object",
            "required": ["samples"],
            "properties": {
                "samples": {"type": "array", "items": {"type": "object"}},
                "weights": {"type": "object"},
            },
        },
    },
    {
        "name": "compare_models",
        "description": "Benchmark models from timing samples and emit winners plus a Markdown comparison table.",
        "inputSchema": {
            "type": "object",
            "required": ["samples"],
            "properties": {
                "samples": {"type": "array", "items": {"type": "object"}},
                "weights": {"type": "object"},
                "title": {"type": "string", "default": "LLM Latency Benchmark"},
            },
        },
    },
    {
        "name": "evaluate_sla",
        "description": "Check each benchmarked model against SLA latency, throughput, and reliability targets.",
        "inputSchema": {
            "type": "object",
            "required": ["samples", "sla"],
            "properties": {
                "samples": {"type": "array", "items": {"type": "object"}},
                "sla": {"type": "object"},
            },
        },
    },
]


def percentile(values: list[float], pct: float) -> float:
    """Linear-interpolated percentile (0 <= pct <= 100)."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    rank = (max(0.0, min(100.0, pct)) / 100.0) * (len(ordered) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return round(ordered[lo], 2)
    weight = rank - lo
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * weight, 2)


def _summarize_series(values: list[float]) -> dict[str, float]:
    if not values:
        return {"min": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0, "max": 0.0, "mean": 0.0, "stddev": 0.0}
    return {
        "min": round(min(values), 2),
        "p50": percentile(values, 50),
        "p95": percentile(values, 95),
        "p99": percentile(values, 99),
        "max": round(max(values), 2),
        "mean": round(statistics.fmean(values), 2),
        "stddev": round(statistics.pstdev(values), 2) if len(values) > 1 else 0.0,
    }


def _normalize_weights(weights: dict[str, Any] | None) -> dict[str, float]:
    raw = dict(_DEFAULT_WEIGHTS)
    if weights:
        for key in raw:
            if key in weights:
                val = float(weights[key])
                if val < 0:
                    raise ValueError(f"Weight {key!r} must be >= 0")
                raw[key] = val
    total = sum(raw.values())
    if total <= 0:
        raise ValueError("At least one weight must be > 0")
    return {k: v / total for k, v in raw.items()}


def benchmark_samples(samples: list[dict[str, Any]], weights: dict[str, Any] | None = None) -> dict[str, Any]:
    """Aggregate raw timing samples per model and compute ranked scores."""
    if not isinstance(samples, list) or not samples:
        raise ValueError("samples must be a non-empty list")
    norm_w = _normalize_weights(weights)

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in samples:
        if not isinstance(item, dict):
            raise ValueError("Each sample must be an object")
        model = str(item.get("model", "")).strip()
        if not model:
            raise ValueError("Each sample must include a non-empty 'model'")
        grouped[model].append(item)

    models_out: list[dict[str, Any]] = []
    for model_name, rows in sorted(grouped.items()):
        ok_rows = [r for r in rows if r.get("ok", True)]
        total_cnt = len(rows)
        ok_cnt = len(ok_rows)
        err_cnt = total_cnt - ok_cnt

        ttfts: list[float] = []
        totals: list[float] = []
        tps_list: list[float] = []
        decode_tps_list: list[float] = []
        errors: dict[str, int] = defaultdict(int)

        for r in rows:
            if not r.get("ok", True):
                err_key = str(r.get("error") or "error")
                errors[err_key] += 1
                continue
            total_ms = float(r.get("total_ms", 0.0))
            if total_ms <= 0:
                raise ValueError(f"Sample for model {model_name!r} has non-positive total_ms")
            ttft_ms = float(r.get("ttft_ms", total_ms))
            if ttft_ms < 0:
                raise ValueError(f"Sample for model {model_name!r} has negative ttft_ms")
            out_tokens = max(0, int(r.get("output_tokens", 0)))
            ttfts.append(ttft_ms)
            totals.append(total_ms)
            tps_list.append(out_tokens / (total_ms / 1000.0))
            decode_ms = total_ms - ttft_ms
            if decode_ms > 0 and out_tokens > 0:
                decode_tps_list.append(out_tokens / (decode_ms / 1000.0))

        success_rate = round(ok_cnt / total_cnt, 4) if total_cnt else 0.0
        models_out.append(
            {
                "model": model_name,
                "requests": total_cnt,
                "succeeded": ok_cnt,
                "failed": err_cnt,
                "success_rate": success_rate,
                "error_rate": round(1.0 - success_rate, 4),
                "errors": dict(errors),
                "ttft_ms": _summarize_series(ttfts),
                "latency_ms": _summarize_series(totals),
                "tps_mean": round(statistics.fmean(tps_list), 2) if tps_list else 0.0,
                "tps_p50": percentile(tps_list, 50),
                "decode_tps_mean": round(statistics.fmean(decode_tps_list), 2) if decode_tps_list else 0.0,
            }
        )

    # Normalize metrics across models into 0..100 composite score.
    min_ttft = min((m["ttft_ms"]["p50"] for m in models_out if m["succeeded"] > 0), default=0.0)
    min_lat = min((m["latency_ms"]["p95"] for m in models_out if m["succeeded"] > 0), default=0.0)
    max_tps = max((m["tps_mean"] for m in models_out if m["succeeded"] > 0), default=0.0)

    for m in models_out:
        if m["succeeded"] == 0:
            m["score"] = 0.0
            continue
        ttft_score = 100.0 if m["ttft_ms"]["p50"] <= 0 else (min_ttft / m["ttft_ms"]["p50"]) * 100.0
        lat_score = 100.0 if m["latency_ms"]["p95"] <= 0 else (min_lat / m["latency_ms"]["p95"]) * 100.0
        tps_score = 0.0 if max_tps <= 0 else (m["tps_mean"] / max_tps) * 100.0
        rel_score = m["success_rate"] * 100.0
        score = (
            norm_w["ttft"] * ttft_score
            + norm_w["latency"] * lat_score
            + norm_w["tps"] * tps_score
            + norm_w["reliability"] * rel_score
        )
        m["score"] = round(score, 2)

    ranking = sorted(models_out, key=lambda m: (-m["score"], -m["success_rate"], m["latency_ms"]["p95"], m["model"]))
    for idx, entry in enumerate(ranking, start=1):
        entry["rank"] = idx

    return {
        "total_samples": len(samples),
        "model_count": len(ranking),
        "weights": {k: round(v, 4) for k, v in norm_w.items()},
        "ranking": ranking,
    }


def render_markdown_table(bench: dict[str, Any], title: str = "LLM Latency Benchmark") -> str:
    """Format benchmark ranking as a Markdown comparison table."""
    lines = [
        f"## {title}",
        "",
        "| Rank | Model | Score | Success | TTFT p50 (ms) | TTFT p95 (ms) | Latency p50 | Latency p95 | Latency p99 | TPS | Decode TPS |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for m in bench["ranking"]:
        lines.append(
            f"| {m['rank']} | `{m['model']}` | {m['score']:.2f} | {m['success_rate'] * 100:.1f}% "
            f"| {m['ttft_ms']['p50']:.1f} | {m['ttft_ms']['p95']:.1f} "
            f"| {m['latency_ms']['p50']:.1f} | {m['latency_ms']['p95']:.1f} | {m['latency_ms']['p99']:.1f} "
            f"| {m['tps_mean']:.2f} | {m['decode_tps_mean']:.2f} |"
        )
    return "\n".join(lines)


def compare_models(
    samples: list[dict[str, Any]],
    weights: dict[str, Any] | None = None,
    title: str = "LLM Latency Benchmark",
) -> dict[str, Any]:
    """Return benchmark results, category winners, and a Markdown comparison table."""
    bench = benchmark_samples(samples, weights=weights)
    viable = [m for m in bench["ranking"] if m["succeeded"] > 0]
    winners = {
        "overall": bench["ranking"][0]["model"] if bench["ranking"] else None,
        "fastest_ttft": min(viable, key=lambda m: m["ttft_ms"]["p50"])["model"] if viable else None,
        "lowest_p99": min(viable, key=lambda m: m["latency_ms"]["p99"])["model"] if viable else None,
        "highest_tps": max(viable, key=lambda m: m["tps_mean"])["model"] if viable else None,
        "most_reliable": max(bench["ranking"], key=lambda m: (m["success_rate"], m["score"]))["model"] if bench["ranking"] else None,
    }
    return {
        **bench,
        "winners": winners,
        "markdown": render_markdown_table(bench, title=title),
    }


def evaluate_sla(samples: list[dict[str, Any]], sla: dict[str, Any]) -> dict[str, Any]:
    """Evaluate benchmarked models against SLA compliance thresholds."""
    if not isinstance(sla, dict):
        raise ValueError("sla must be an object")
    bench = benchmark_samples(samples)
    checks: list[dict[str, Any]] = []
    for m in bench["ranking"]:
        breaches: list[str] = []
        if "max_ttft_p95_ms" in sla and (m["succeeded"] == 0 or m["ttft_ms"]["p95"] > float(sla["max_ttft_p95_ms"])):
            breaches.append(f"ttft_p95_ms {m['ttft_ms']['p95']} > {sla['max_ttft_p95_ms']}")
        if "max_latency_p99_ms" in sla and (m["succeeded"] == 0 or m["latency_ms"]["p99"] > float(sla["max_latency_p99_ms"])):
            breaches.append(f"latency_p99_ms {m['latency_ms']['p99']} > {sla['max_latency_p99_ms']}")
        if "min_tps" in sla and m["tps_mean"] < float(sla["min_tps"]):
            breaches.append(f"tps_mean {m['tps_mean']} < {sla['min_tps']}")
        if "min_success_rate" in sla and m["success_rate"] < float(sla["min_success_rate"]):
            breaches.append(f"success_rate {m['success_rate']} < {sla['min_success_rate']}")
        checks.append({"model": m["model"], "passed": len(breaches) == 0, "breaches": breaches})
    passing = [c["model"] for c in checks if c["passed"]]
    return {"sla": sla, "passing_models": passing, "all_passed": len(passing) == len(checks), "results": checks}


def benchmark_with_runner(
    models: list[str],
    prompts: list[str],
    runner: Callable[[str, str], dict[str, Any]],
    weights: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run a pluggable callable across (model, prompt) pairs and compare results."""
    collected: list[dict[str, Any]] = []
    for model in models:
        for prompt in prompts:
            outcome = runner(model, prompt)
            collected.append({"model": model, **outcome})
    return compare_models(collected, weights=weights)


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP/DSH/SuperAI tool calls."""
    args = arguments or {}
    try:
        if not isinstance(args, dict):
            return {"ok": False, "error": "arguments must be an object"}
        if tool_name == "benchmark_samples":
            return {"ok": True, "result": benchmark_samples(args["samples"], weights=args.get("weights"))}
        if tool_name == "compare_models":
            return {
                "ok": True,
                "result": compare_models(
                    args["samples"],
                    weights=args.get("weights"),
                    title=str(args.get("title", "LLM Latency Benchmark")),
                ),
            }
        if tool_name == "evaluate_sla":
            return {"ok": True, "result": evaluate_sla(args["samples"], args["sla"])}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Model Latency Bench")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 2
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 2
    response = handle_tool(parsed.tool, args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
