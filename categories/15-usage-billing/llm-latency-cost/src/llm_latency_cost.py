"""Cost-vs-Latency Pareto Frontier Analyzer (superai-llm-latency-cost).

Pure Python 3.12 stdlib MCP plugin identifying non-dominated Pareto-optimal
LLM models across blended cost, TTFT, TPS, and quality benchmarks, plus
standalone SVG scatter rendering.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-llm-latency-cost"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_pareto_models",
        "description": (
            "Compute blended cost per 1M tokens, end-to-end latency, and the "
            "non-dominated Pareto-optimal model frontier."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "input_share": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.7},
                "expected_output_tokens": {"type": "integer", "minimum": 1, "default": 300},
                "include_quality": {"type": "boolean", "default": True},
            },
            "required": ["models"],
        },
    },
    {
        "name": "recommend_under_constraints",
        "description": (
            "Select the best model satisfying max cost, max latency, and min "
            "quality constraints ranked by configurable weights."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "max_blended_cost_per_1m": {"type": "number", "minimum": 0},
                "max_e2e_latency_ms": {"type": "number", "exclusiveMinimum": 0},
                "min_quality": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.0},
                "input_share": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.7},
                "expected_output_tokens": {"type": "integer", "minimum": 1, "default": 300},
            },
            "required": ["models"],
        },
    },
    {
        "name": "compare_e2e_latency",
        "description": (
            "Compare TTFT and decode latency across multiple output token lengths "
            "for candidate models."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "output_lengths": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["models"],
        },
    },
    {
        "name": "render_pareto_svg",
        "description": (
            "Render a standalone zero-CDN SVG scatter plot of cost vs end-to-end "
            "latency with Pareto frontier line and labels."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "input_share": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.7},
                "expected_output_tokens": {"type": "integer", "minimum": 1, "default": 300},
                "width": {"type": "integer", "minimum": 320, "default": 680},
                "height": {"type": "integer", "minimum": 240, "default": 420},
                "title": {"type": "string", "default": "LLM Cost vs Latency Pareto Frontier"},
            },
            "required": ["models"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, maximum: float | None = None, strict_pos: bool = False) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if strict_pos and out <= 0.0:
        raise ValueError(f"Field '{name}' must be > 0.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    if maximum is not None and out > maximum:
        raise ValueError(f"Field '{name}' must be <= {maximum}.")
    return out


def _evaluate_models(
    models: list[dict[str, Any]],
    input_share: float,
    expected_output_tokens: int,
) -> list[dict[str, Any]]:
    if not isinstance(models, list) or not models:
        raise ValueError("'models' must be a non-empty list.")
    in_s = _num(input_share, "input_share", minimum=0.0, maximum=1.0)
    out_s = 1.0 - in_s
    out_tok = int(_num(expected_output_tokens, "expected_output_tokens", minimum=1))

    evaluated: list[dict[str, Any]] = []
    for idx, m in enumerate(models):
        if not isinstance(m, dict) or "name" not in m:
            raise ValueError(f"models[{idx}] must include 'name'.")
        name = str(m["name"])
        in_p = _num(m.get("input_per_1m", 0.0), f"{name}.input_per_1m", minimum=0.0)
        out_p = _num(m.get("output_per_1m", 0.0), f"{name}.output_per_1m", minimum=0.0)
        ttft = _num(m.get("ttft_ms", 0.0), f"{name}.ttft_ms", minimum=0.0)
        tps = _num(m.get("tps", 50.0), f"{name}.tps", strict_pos=True)
        quality = _num(m.get("quality", 0.8), f"{name}.quality", minimum=0.0, maximum=1.0)

        blended_cost = in_p * in_s + out_p * out_s
        decode_ms = (out_tok / tps) * 1000.0
        e2e_ms = ttft + decode_ms
        evaluated.append(
            {
                "name": name,
                "blended_cost_per_1m": round(blended_cost, 4),
                "ttft_ms": round(ttft, 1),
                "tps": round(tps, 1),
                "decode_ms": round(decode_ms, 1),
                "e2e_latency_ms": round(e2e_ms, 1),
                "quality": round(quality, 4),
            }
        )
    return evaluated


def compute_pareto_models(
    models: list[dict[str, Any]],
    input_share: float = 0.7,
    expected_output_tokens: int = 300,
    include_quality: bool = True,
) -> dict[str, Any]:
    """Identify non-dominated Pareto-optimal models."""
    evaluated = _evaluate_models(models, input_share, expected_output_tokens)
    frontier: list[dict[str, Any]] = []
    dominated: list[str] = []

    for item in evaluated:
        is_dom = False
        for other in evaluated:
            if other["name"] == item["name"]:
                continue
            cost_ok = other["blended_cost_per_1m"] <= item["blended_cost_per_1m"]
            lat_ok = other["e2e_latency_ms"] <= item["e2e_latency_ms"]
            qual_ok = (other["quality"] >= item["quality"]) if include_quality else True
            strictly_better = (
                other["blended_cost_per_1m"] < item["blended_cost_per_1m"]
                or other["e2e_latency_ms"] < item["e2e_latency_ms"]
                or (include_quality and other["quality"] > item["quality"])
            )
            if cost_ok and lat_ok and qual_ok and strictly_better:
                is_dom = True
                break
        item["pareto_optimal"] = not is_dom
        if is_dom:
            dominated.append(item["name"])
        else:
            frontier.append(item)

    frontier.sort(key=lambda x: (x["blended_cost_per_1m"], x["e2e_latency_ms"]))
    return {
        "plugin_id": PLUGIN_ID,
        "include_quality": include_quality,
        "models_evaluated": len(evaluated),
        "pareto_count": len(frontier),
        "pareto_frontier": frontier,
        "dominated_models": dominated,
        "all_models": evaluated,
    }


def recommend_under_constraints(
    models: list[dict[str, Any]],
    max_blended_cost_per_1m: float | None = None,
    max_e2e_latency_ms: float | None = None,
    min_quality: float = 0.0,
    input_share: float = 0.7,
    expected_output_tokens: int = 300,
) -> dict[str, Any]:
    """Select the highest-utility model satisfying cost, latency, and quality caps."""
    evaluated = _evaluate_models(models, input_share, expected_output_tokens)
    q_min = _num(min_quality, "min_quality", minimum=0.0, maximum=1.0)
    cost_max = _num(max_blended_cost_per_1m, "max_blended_cost_per_1m", minimum=0.0) if max_blended_cost_per_1m is not None else None
    lat_max = _num(max_e2e_latency_ms, "max_e2e_latency_ms", strict_pos=True) if max_e2e_latency_ms is not None else None

    feasible = [
        m for m in evaluated
        if m["quality"] >= q_min
        and (cost_max is None or m["blended_cost_per_1m"] <= cost_max)
        and (lat_max is None or m["e2e_latency_ms"] <= lat_max)
    ]
    if not feasible:
        return {
            "plugin_id": PLUGIN_ID,
            "feasible": False,
            "recommended": None,
            "feasible_models": [],
        }

    max_c = max(m["blended_cost_per_1m"] for m in feasible) or 1.0
    max_l = max(m["e2e_latency_ms"] for m in feasible) or 1.0
    for m in feasible:
        c_score = 1.0 - (m["blended_cost_per_1m"] / max_c)
        l_score = 1.0 - (m["e2e_latency_ms"] / max_l)
        m["utility_score"] = round(0.45 * m["quality"] + 0.30 * c_score + 0.25 * l_score, 4)
    feasible.sort(key=lambda m: m["utility_score"], reverse=True)

    return {
        "plugin_id": PLUGIN_ID,
        "feasible": True,
        "recommended": feasible[0],
        "feasible_models": feasible,
    }


def compare_e2e_latency(
    models: list[dict[str, Any]],
    output_lengths: list[int] | None = None,
) -> dict[str, Any]:
    """Compare end-to-end latency across output token budgets."""
    lengths = output_lengths if output_lengths else [100, 300, 800, 1500]
    matrix: list[dict[str, Any]] = []
    for m in models:
        name = str(m["name"])
        ttft = _num(m.get("ttft_ms", 0.0), f"{name}.ttft_ms", minimum=0.0)
        tps = _num(m.get("tps", 50.0), f"{name}.tps", strict_pos=True)
        timings = {f"{int(n)}_tok": round(ttft + (int(n) / tps) * 1000.0, 1) for n in lengths}
        matrix.append({"model": name, "ttft_ms": round(ttft, 1), "tps": round(tps, 1), "e2e_ms_by_length": timings})
    return {"plugin_id": PLUGIN_ID, "output_lengths": [int(n) for n in lengths], "matrix": matrix}


def render_pareto_svg(
    models: list[dict[str, Any]],
    input_share: float = 0.7,
    expected_output_tokens: int = 300,
    width: int = 680,
    height: int = 420,
    title: str = "LLM Cost vs Latency Pareto Frontier",
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG scatter plot with Pareto frontier line."""
    res = compute_pareto_models(models, input_share, expected_output_tokens, include_quality=False)
    items = res["all_models"]
    frontier = res["pareto_frontier"]

    pad_l, pad_r, pad_t, pad_b = 70, 36, 48, 56
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    max_x = max(m["blended_cost_per_1m"] for m in items) * 1.15 or 1.0
    max_y = max(m["e2e_latency_ms"] for m in items) * 1.15 or 100.0

    def _px(cost: float) -> float:
        return pad_l + (cost / max_x) * plot_w

    def _py(lat: float) -> float:
        return pad_t + plot_h - (lat / max_y) * plot_h

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{html.escape(title)}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{width / 2:.1f}" y="28" text-anchor="middle" font-family="sans-serif" font-size="15" font-weight="600" fill="#1e293b">{html.escape(title)}</text>',
        f'<line x1="{pad_l}" y1="{pad_t + plot_h}" x2="{pad_l + plot_w}" y2="{pad_t + plot_h}" stroke="#64748b" stroke-width="1.5"/>',
        f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t + plot_h}" stroke="#64748b" stroke-width="1.5"/>',
        f'<text x="{pad_l + plot_w / 2:.1f}" y="{height - 16}" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#475569">Blended Cost (USD / 1M tokens)</text>',
        f'<text x="18" y="{pad_t + plot_h / 2:.1f}" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#475569" transform="rotate(-90 18 {pad_t + plot_h / 2:.1f})">End-to-End Latency (ms)</text>',
    ]
    if len(frontier) >= 2:
        pts = " ".join(f"{_px(m['blended_cost_per_1m']):.1f},{_py(m['e2e_latency_ms']):.1f}" for m in frontier)
        svg.append(f'<polyline points="{pts}" fill="none" stroke="#0f766e" stroke-width="2" stroke-dasharray="5,3"/>')

    for m in items:
        cx = _px(m["blended_cost_per_1m"])
        cy = _py(m["e2e_latency_ms"])
        fill = "#0f766e" if m["pareto_optimal"] else "#94a3b8"
        r = 6 if m["pareto_optimal"] else 4.5
        svg.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{fill}"/>')
        svg.append(
            f'<text x="{cx + 8:.1f}" y="{cy + 4:.1f}" font-family="sans-serif" font-size="11" fill="#0f172a">{html.escape(m["name"])}</text>'
        )
    svg.append("</svg>")
    return {"plugin_id": PLUGIN_ID, "pareto_count": len(frontier), "svg": "\n".join(svg)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "compute_pareto_models":
        return compute_pareto_models(
            models=args.get("models", []),
            input_share=float(args.get("input_share", 0.7)),
            expected_output_tokens=int(args.get("expected_output_tokens", 300)),
            include_quality=bool(args.get("include_quality", True)),
        )
    if name == "recommend_under_constraints":
        return recommend_under_constraints(
            models=args.get("models", []),
            max_blended_cost_per_1m=args.get("max_blended_cost_per_1m"),
            max_e2e_latency_ms=args.get("max_e2e_latency_ms"),
            min_quality=float(args.get("min_quality", 0.0)),
            input_share=float(args.get("input_share", 0.7)),
            expected_output_tokens=int(args.get("expected_output_tokens", 300)),
        )
    if name == "compare_e2e_latency":
        return compare_e2e_latency(models=args.get("models", []), output_lengths=args.get("output_lengths"))
    if name == "render_pareto_svg":
        return render_pareto_svg(
            models=args.get("models", []),
            input_share=float(args.get("input_share", 0.7)),
            expected_output_tokens=int(args.get("expected_output_tokens", 300)),
            width=int(args.get("width", 680)),
            height=int(args.get("height", 420)),
            title=str(args.get("title", "LLM Cost vs Latency Pareto Frontier")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Cost-vs-Latency Pareto Frontier Analyzer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
