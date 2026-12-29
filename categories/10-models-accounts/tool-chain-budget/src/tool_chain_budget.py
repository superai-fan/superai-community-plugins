"""Pure-stdlib multi-step agent tool-call budget and compounding forecaster."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-tool-chain-budget"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "forecast_chain",
        "description": "Forecast compounding tokens, cost, latency, and ceiling status across N agent hops.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "integer"},
                "system_tokens": {"type": "integer"},
                "output_tokens_per_step": {"type": "integer"},
                "tool_tokens_per_step": {"type": "integer"},
                "retry_rate": {"type": "number"},
                "cache_read_multiplier": {"type": "number"},
                "input_cost_per_1m": {"type": "number"},
                "output_cost_per_1m": {"type": "number"},
                "llm_latency_ms": {"type": "number"},
                "tool_latency_ms": {"type": "number"},
                "max_cost_usd": {"type": "number"},
                "max_latency_ms": {"type": "number"},
                "max_context_tokens": {"type": "integer"},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "compute_max_steps",
        "description": "Compute maximum safe step count within cost, latency, and context ceilings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "system_tokens": {"type": "integer"},
                "output_tokens_per_step": {"type": "integer"},
                "tool_tokens_per_step": {"type": "integer"},
                "retry_rate": {"type": "number"},
                "cache_read_multiplier": {"type": "number"},
                "input_cost_per_1m": {"type": "number"},
                "output_cost_per_1m": {"type": "number"},
                "llm_latency_ms": {"type": "number"},
                "tool_latency_ms": {"type": "number"},
                "max_cost_usd": {"type": "number"},
                "max_latency_ms": {"type": "number"},
                "max_context_tokens": {"type": "integer"},
                "hard_cap_steps": {"type": "integer"},
            },
        },
    },
    {
        "name": "audit_step_plan",
        "description": "Audit an explicit multi-step tool-call plan for cost/latency totals and hotspots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan": {"type": "array", "items": {"type": "object"}},
                "system_tokens": {"type": "integer"},
                "input_cost_per_1m": {"type": "number"},
                "output_cost_per_1m": {"type": "number"},
                "max_cost_usd": {"type": "number"},
                "max_latency_ms": {"type": "number"},
            },
            "required": ["plan"],
        },
    },
    {
        "name": "compare_scenarios",
        "description": "Compare named agent chain configurations against shared ceilings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenarios": {"type": "array", "items": {"type": "object"}},
                "max_cost_usd": {"type": "number"},
                "max_latency_ms": {"type": "number"},
                "max_context_tokens": {"type": "integer"},
            },
            "required": ["scenarios"],
        },
    },
]


def forecast_chain(
    steps: int,
    system_tokens: int = 1000,
    output_tokens_per_step: int = 250,
    tool_tokens_per_step: int = 500,
    retry_rate: float = 0.1,
    cache_read_multiplier: float = 1.0,
    input_cost_per_1m: float = 3.0,
    output_cost_per_1m: float = 15.0,
    llm_latency_ms: float = 1200.0,
    tool_latency_ms: float = 350.0,
    max_cost_usd: float | None = None,
    max_latency_ms: float | None = None,
    max_context_tokens: int | None = None,
) -> dict[str, Any]:
    """Model compounding token, cost, and latency growth across N agent steps."""
    if steps < 1:
        raise ValueError("steps must be >= 1")
    if system_tokens < 0 or output_tokens_per_step < 0 or tool_tokens_per_step < 0:
        raise ValueError("token counts must be >= 0")
    if not (0.0 <= retry_rate <= 2.0):
        raise ValueError("retry_rate must be in [0.0, 2.0]")
    if cache_read_multiplier < 0:
        raise ValueError("cache_read_multiplier must be >= 0")

    retry_mult = 1.0 + retry_rate
    carried_context = system_tokens
    total_input_tokens = 0
    total_output_tokens = 0
    total_eff_input = 0.0
    total_cost = 0.0
    total_latency = 0.0
    peak_context = system_tokens
    per_step: list[dict[str, Any]] = []

    for s_idx in range(1, steps + 1):
        fresh_tokens = tool_tokens_per_step if s_idx > 1 else 0
        cached_prefix = carried_context if s_idx > 1 else 0
        step_in = carried_context + fresh_tokens
        step_out = output_tokens_per_step
        peak_context = max(peak_context, step_in + step_out)

        eff_in = (cached_prefix * cache_read_multiplier + (step_in - cached_prefix)) * retry_mult
        eff_out = step_out * retry_mult
        step_cost = (eff_in * input_cost_per_1m + eff_out * output_cost_per_1m) / 1_000_000.0
        step_lat = (llm_latency_ms + (tool_latency_ms if s_idx < steps else 0.0)) * retry_mult

        total_input_tokens += int(step_in * retry_mult)
        total_output_tokens += int(eff_out)
        total_eff_input += eff_in
        total_cost += step_cost
        total_latency += step_lat

        per_step.append({
            "step": s_idx,
            "context_in_tokens": step_in,
            "output_tokens": step_out,
            "step_cost_usd": round(step_cost, 6),
            "cumulative_cost_usd": round(total_cost, 6),
            "cumulative_latency_ms": round(total_latency, 1),
        })
        carried_context = step_in + step_out

    breaches: list[str] = []
    if max_cost_usd is not None and total_cost > float(max_cost_usd):
        breaches.append(f"cost {total_cost:.4f} > max_cost_usd {float(max_cost_usd):.4f}")
    if max_latency_ms is not None and total_latency > float(max_latency_ms):
        breaches.append(f"latency {total_latency:.1f}ms > max_latency_ms {float(max_latency_ms):.1f}ms")
    if max_context_tokens is not None and peak_context > int(max_context_tokens):
        breaches.append(f"peak_context {peak_context} > max_context_tokens {int(max_context_tokens)}")

    return {
        "steps": steps,
        "retry_multiplier": round(retry_mult, 3),
        "total_input_tokens": total_input_tokens,
        "effective_input_tokens": round(total_eff_input, 1),
        "total_output_tokens": total_output_tokens,
        "peak_context_tokens": peak_context,
        "total_cost_usd": round(total_cost, 6),
        "total_latency_ms": round(total_latency, 1),
        "within_ceilings": len(breaches) == 0,
        "breaches": breaches,
        "per_step": per_step,
    }


def compute_max_steps(
    system_tokens: int = 1000,
    output_tokens_per_step: int = 250,
    tool_tokens_per_step: int = 500,
    retry_rate: float = 0.1,
    cache_read_multiplier: float = 1.0,
    input_cost_per_1m: float = 3.0,
    output_cost_per_1m: float = 15.0,
    llm_latency_ms: float = 1200.0,
    tool_latency_ms: float = 350.0,
    max_cost_usd: float | None = 0.25,
    max_latency_ms: float | None = 30000.0,
    max_context_tokens: int | None = 32000,
    hard_cap_steps: int = 50,
) -> dict[str, Any]:
    """Find maximum safe step count satisfying all specified ceilings."""
    if hard_cap_steps < 1:
        raise ValueError("hard_cap_steps must be >= 1")
    best_steps = 0
    binding_constraint = "hard_cap_steps"
    last_good: dict[str, Any] | None = None

    for n in range(1, hard_cap_steps + 1):
        fc = forecast_chain(
            steps=n,
            system_tokens=system_tokens,
            output_tokens_per_step=output_tokens_per_step,
            tool_tokens_per_step=tool_tokens_per_step,
            retry_rate=retry_rate,
            cache_read_multiplier=cache_read_multiplier,
            input_cost_per_1m=input_cost_per_1m,
            output_cost_per_1m=output_cost_per_1m,
            llm_latency_ms=llm_latency_ms,
            tool_latency_ms=tool_latency_ms,
            max_cost_usd=max_cost_usd,
            max_latency_ms=max_latency_ms,
            max_context_tokens=max_context_tokens,
        )
        if fc["within_ceilings"]:
            best_steps = n
            last_good = fc
        else:
            binding_constraint = fc["breaches"][0].split(" ", 1)[0]
            break

    return {
        "max_safe_steps": best_steps,
        "binding_constraint": binding_constraint,
        "projected_cost_usd": last_good["total_cost_usd"] if last_good else 0.0,
        "projected_latency_ms": last_good["total_latency_ms"] if last_good else 0.0,
        "peak_context_tokens": last_good["peak_context_tokens"] if last_good else 0,
    }


def audit_step_plan(
    plan: list[dict[str, Any]],
    system_tokens: int = 1000,
    input_cost_per_1m: float = 3.0,
    output_cost_per_1m: float = 15.0,
    max_cost_usd: float | None = None,
    max_latency_ms: float | None = None,
) -> dict[str, Any]:
    """Audit an explicit multi-step tool-call plan for totals and hotspots."""
    if not isinstance(plan, list) or not plan:
        raise ValueError("plan must be a non-empty list of step objects")
    carried = max(0, int(system_tokens))
    total_cost = 0.0
    total_latency = 0.0
    steps_out: list[dict[str, Any]] = []

    for idx, step in enumerate(plan):
        if not isinstance(step, dict):
            raise ValueError(f"plan[{idx}] must be an object")
        name = str(step.get("name", f"step-{idx + 1}"))
        tool_toks = max(0, int(step.get("tool_tokens", 0)))
        out_toks = max(0, int(step.get("output_tokens", 200)))
        retry_prob = max(0.0, float(step.get("retry_rate", 0.0)))
        lat_ms = max(0.0, float(step.get("latency_ms", 800.0)))
        mult = 1.0 + retry_prob
        step_in = carried + tool_toks
        step_cost = ((step_in * input_cost_per_1m + out_toks * output_cost_per_1m) / 1_000_000.0) * mult
        step_lat = lat_ms * mult
        total_cost += step_cost
        total_latency += step_lat
        steps_out.append({
            "step": idx + 1,
            "name": name,
            "context_in_tokens": step_in,
            "step_cost_usd": round(step_cost, 6),
            "step_latency_ms": round(step_lat, 1),
        })
        carried = step_in + out_toks

    cost_hotspot = max(steps_out, key=lambda x: x["step_cost_usd"])["name"]
    lat_hotspot = max(steps_out, key=lambda x: x["step_latency_ms"])["name"]
    breaches: list[str] = []
    if max_cost_usd is not None and total_cost > float(max_cost_usd):
        breaches.append(f"cost {total_cost:.4f} > {float(max_cost_usd):.4f}")
    if max_latency_ms is not None and total_latency > float(max_latency_ms):
        breaches.append(f"latency {total_latency:.1f}ms > {float(max_latency_ms):.1f}ms")

    return {
        "step_count": len(steps_out),
        "total_cost_usd": round(total_cost, 6),
        "total_latency_ms": round(total_latency, 1),
        "peak_context_tokens": carried,
        "cost_hotspot": cost_hotspot,
        "latency_hotspot": lat_hotspot,
        "within_ceilings": len(breaches) == 0,
        "breaches": breaches,
        "steps": steps_out,
    }


def compare_scenarios(
    scenarios: list[dict[str, Any]],
    max_cost_usd: float | None = None,
    max_latency_ms: float | None = None,
    max_context_tokens: int | None = None,
) -> dict[str, Any]:
    """Compare named chain budget scenarios under shared ceilings."""
    if not isinstance(scenarios, list) or not scenarios:
        raise ValueError("scenarios must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for idx, sc in enumerate(scenarios):
        if not isinstance(sc, dict):
            raise ValueError(f"scenario[{idx}] must be an object")
        name = str(sc.get("name", f"scenario-{idx + 1}"))
        fc = forecast_chain(
            steps=int(sc.get("steps", 5)),
            system_tokens=int(sc.get("system_tokens", 1000)),
            output_tokens_per_step=int(sc.get("output_tokens_per_step", 250)),
            tool_tokens_per_step=int(sc.get("tool_tokens_per_step", 500)),
            retry_rate=float(sc.get("retry_rate", 0.1)),
            cache_read_multiplier=float(sc.get("cache_read_multiplier", 1.0)),
            input_cost_per_1m=float(sc.get("input_cost_per_1m", 3.0)),
            output_cost_per_1m=float(sc.get("output_cost_per_1m", 15.0)),
            llm_latency_ms=float(sc.get("llm_latency_ms", 1200.0)),
            tool_latency_ms=float(sc.get("tool_latency_ms", 350.0)),
            max_cost_usd=max_cost_usd,
            max_latency_ms=max_latency_ms,
            max_context_tokens=max_context_tokens,
        )
        rows.append({
            "name": name,
            "total_cost_usd": fc["total_cost_usd"],
            "total_latency_ms": fc["total_latency_ms"],
            "peak_context_tokens": fc["peak_context_tokens"],
            "within_ceilings": fc["within_ceilings"],
        })
    rows.sort(key=lambda r: (not r["within_ceilings"], r["total_cost_usd"], r["total_latency_ms"]))
    return {"scenario_count": len(rows), "recommended": rows[0]["name"], "scenarios": rows}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "forecast_chain":
            result = forecast_chain(**args)
        elif tool_name == "compute_max_steps":
            result = compute_max_steps(**args)
        elif tool_name == "audit_step_plan":
            result = audit_step_plan(
                plan=args["plan"],
                system_tokens=int(args.get("system_tokens", 1000)),
                input_cost_per_1m=float(args.get("input_cost_per_1m", 3.0)),
                output_cost_per_1m=float(args.get("output_cost_per_1m", 15.0)),
                max_cost_usd=args.get("max_cost_usd"),
                max_latency_ms=args.get("max_latency_ms"),
            )
        elif tool_name == "compare_scenarios":
            result = compare_scenarios(
                scenarios=args["scenarios"],
                max_cost_usd=args.get("max_cost_usd"),
                max_latency_ms=args.get("max_latency_ms"),
                max_context_tokens=args.get("max_context_tokens"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Agent tool-chain budget forecaster")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
