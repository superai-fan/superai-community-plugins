"""Pure-stdlib omnichannel messaging cost and fallback-waterfall optimizer."""

from __future__ import annotations

import argparse
import itertools
import json
import sys
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

PLUGIN_ID = "superai-channel-cost-calc"

DEFAULT_CHANNELS: dict[str, dict[str, float]] = {
    "push": {"unit_cost": 0.0002, "delivery_rate": 0.72},
    "email": {"unit_cost": 0.0010, "delivery_rate": 0.90},
    "im": {"unit_cost": 0.0030, "delivery_rate": 0.85},
    "sms": {"unit_cost": 0.0450, "delivery_rate": 0.96},
    "voice": {"unit_cost": 0.0800, "delivery_rate": 0.92},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calculate_channel_costs",
        "description": "Simulate an ordered fallback waterfall and compute total cost, delivered count, and blended CPA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "volume": {"type": "integer", "minimum": 1},
                "waterfall": {"type": "array", "items": {"type": "string"}},
                "channels": {"type": "object"},
                "currency": {"type": "string"},
            },
            "required": ["volume", "waterfall"],
        },
    },
    {
        "name": "optimize_fallback_waterfall",
        "description": "Find the lowest-cost channel fallback ordering that meets a target delivery SLA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "volume": {"type": "integer", "minimum": 1},
                "available_channels": {"type": "array", "items": {"type": "string"}},
                "min_delivery_rate": {"type": "number"},
                "max_hops": {"type": "integer", "minimum": 1, "maximum": 5},
                "channels": {"type": "object"},
            },
            "required": ["volume"],
        },
    },
    {
        "name": "compare_channel_mixes",
        "description": "Compare named waterfall routing policies on total cost, delivery %, and undelivered count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "volume": {"type": "integer", "minimum": 1},
                "mixes": {"type": "object"},
                "channels": {"type": "object"},
            },
            "required": ["volume", "mixes"],
        },
    },
    {
        "name": "simulate_volume_budget",
        "description": "Project messaging spend across monthly volume tiers with optional discount tiers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "volumes": {"type": "array", "items": {"type": "integer"}},
                "waterfall": {"type": "array", "items": {"type": "string"}},
                "discount_tiers": {"type": "array", "items": {"type": "object"}},
                "channels": {"type": "object"},
            },
            "required": ["volumes", "waterfall"],
        },
    },
    {
        "name": "render_cost_report_markdown",
        "description": "Render a concise Markdown breakdown of waterfall steps, delivery rate, and spend.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "volume": {"type": "integer", "minimum": 1},
                "waterfall": {"type": "array", "items": {"type": "string"}},
                "channels": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["volume", "waterfall"],
        },
    },
]


def _money(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _merge_channels(channels: dict[str, Any] | None) -> dict[str, dict[str, float]]:
    merged = {k: dict(v) for k, v in DEFAULT_CHANNELS.items()}
    if channels is not None:
        if not isinstance(channels, dict):
            raise ValueError("channels must be an object")
        for name, cfg in channels.items():
            if not isinstance(cfg, dict):
                raise ValueError(f"Channel '{name}' config must be an object")
            cost = float(cfg.get("unit_cost", 0.0))
            rate = float(cfg.get("delivery_rate", 0.0))
            if cost < 0 or not (0.0 < rate <= 1.0):
                raise ValueError(f"Channel '{name}' requires unit_cost >= 0 and 0 < delivery_rate <= 1")
            merged[str(name).strip().lower()] = {"unit_cost": cost, "delivery_rate": rate}
    return merged


def calculate_channel_costs(
    volume: int,
    waterfall: list[str],
    channels: dict[str, Any] | None = None,
    currency: str = "USD",
) -> dict[str, Any]:
    """Simulate a fallback waterfall and compute exact step-by-step cost and delivery."""
    vol = int(volume)
    if vol <= 0:
        raise ValueError("volume must be positive")
    if not isinstance(waterfall, list) or not waterfall:
        raise ValueError("waterfall must be a non-empty list")
    catalog = _merge_channels(channels)

    remaining = Decimal(str(vol))
    total_cost = Decimal("0")
    total_delivered = Decimal("0")
    steps: list[dict[str, Any]] = []
    seen: set[str] = set()

    for raw_ch in waterfall:
        ch = str(raw_ch).strip().lower()
        if ch in seen:
            raise ValueError(f"Duplicate channel '{ch}' in waterfall")
        if ch not in catalog:
            raise ValueError(f"Unknown channel: '{ch}'")
        seen.add(ch)

        cfg = catalog[ch]
        rate = Decimal(str(cfg["delivery_rate"]))
        unit_cost = Decimal(str(cfg["unit_cost"]))
        attempts = remaining
        delivered = attempts * rate
        cost = attempts * unit_cost
        remaining = attempts - delivered
        total_cost += cost
        total_delivered += delivered
        steps.append({
            "channel": ch,
            "attempts": round(float(attempts), 2),
            "delivered": round(float(delivered), 2),
            "failed_to_next": round(float(remaining), 2),
            "unit_cost": float(unit_cost),
            "delivery_rate": float(rate),
            "step_cost": float(_money(cost)),
        })

    deliv_pct = round(float((total_delivered / Decimal(str(vol))) * Decimal("100")), 2)
    cpa = round(float(total_cost / total_delivered), 5) if total_delivered > 0 else 0.0
    return {
        "currency": currency,
        "volume": vol,
        "waterfall": [s["channel"] for s in steps],
        "total_cost": float(_money(total_cost)),
        "delivered_total": round(float(total_delivered), 2),
        "undelivered_total": round(float(remaining), 2),
        "effective_delivery_pct": deliv_pct,
        "blended_cost_per_delivered": cpa,
        "steps": steps,
    }


def optimize_fallback_waterfall(
    volume: int,
    available_channels: list[str] | None = None,
    min_delivery_rate: float = 0.95,
    max_hops: int = 3,
    channels: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Enumerate fallback chains up to max_hops and pick the cheapest meeting the SLA."""
    if not (0.0 < float(min_delivery_rate) <= 1.0):
        raise ValueError("min_delivery_rate must be in (0, 1]")
    catalog = _merge_channels(channels)
    pool = [str(c).strip().lower() for c in (available_channels or sorted(catalog))]
    for c in pool:
        if c not in catalog:
            raise ValueError(f"Unknown channel in available_channels: '{c}'")
    hops_limit = max(1, min(int(max_hops), len(pool)))
    target_pct = float(min_delivery_rate) * 100.0

    best_qualifying: dict[str, Any] | None = None
    best_delivery: dict[str, Any] | None = None
    evaluated = 0

    for k in range(1, hops_limit + 1):
        for perm in itertools.permutations(pool, k):
            evaluated += 1
            sim = calculate_channel_costs(volume, list(perm), channels=catalog)
            if best_delivery is None or (sim["effective_delivery_pct"], -sim["total_cost"]) > (
                best_delivery["effective_delivery_pct"], -best_delivery["total_cost"]
            ):
                best_delivery = sim
            if sim["effective_delivery_pct"] >= target_pct:
                if best_qualifying is None or (sim["total_cost"], -sim["effective_delivery_pct"]) < (
                    best_qualifying["total_cost"], -best_qualifying["effective_delivery_pct"]
                ):
                    best_qualifying = sim

    return {
        "target_delivery_pct": round(target_pct, 2),
        "candidates_evaluated": evaluated,
        "meets_sla": best_qualifying is not None,
        "recommended": best_qualifying if best_qualifying is not None else best_delivery,
    }


def compare_channel_mixes(
    volume: int,
    mixes: dict[str, list[str]],
    channels: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare multiple named fallback waterfall strategies."""
    if not isinstance(mixes, dict) or not mixes:
        raise ValueError("mixes must be a non-empty object")
    rows: list[dict[str, Any]] = []
    for name, wf in mixes.items():
        sim = calculate_channel_costs(volume, wf, channels=channels)
        rows.append({
            "mix_name": str(name),
            "waterfall": sim["waterfall"],
            "total_cost": sim["total_cost"],
            "effective_delivery_pct": sim["effective_delivery_pct"],
            "blended_cost_per_delivered": sim["blended_cost_per_delivered"],
            "undelivered_total": sim["undelivered_total"],
        })
    rows.sort(key=lambda r: (r["total_cost"], -r["effective_delivery_pct"], r["mix_name"]))
    lowest = rows[0]["total_cost"]
    for row in rows:
        row["delta_from_cheapest"] = round(row["total_cost"] - lowest, 2)
    return {"volume": int(volume), "comparison": rows}


def simulate_volume_budget(
    volumes: list[int],
    waterfall: list[str],
    discount_tiers: list[dict[str, Any]] | None = None,
    channels: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Project spend across volume tiers applying optional percentage discounts."""
    if not isinstance(volumes, list) or not volumes:
        raise ValueError("volumes must be a non-empty list")
    tiers = sorted(discount_tiers or [], key=lambda t: int(t.get("min_volume", 0)), reverse=True)
    projections: list[dict[str, Any]] = []
    for v in volumes:
        base = calculate_channel_costs(int(v), waterfall, channels=channels)
        disc_pct = 0.0
        for tier in tiers:
            if int(v) >= int(tier.get("min_volume", 0)):
                disc_pct = float(tier.get("discount_pct", 0.0))
                break
        net_cost = float(_money(Decimal(str(base["total_cost"])) * (Decimal("1") - Decimal(str(disc_pct)) / Decimal("100"))))
        projections.append({
            "volume": int(v),
            "gross_cost": base["total_cost"],
            "discount_pct": disc_pct,
            "net_cost": net_cost,
            "effective_delivery_pct": base["effective_delivery_pct"],
        })
    return {"waterfall": waterfall, "projections": projections}


def render_cost_report_markdown(
    volume: int,
    waterfall: list[str],
    channels: dict[str, Any] | None = None,
    title: str = "Channel Cost Breakdown",
) -> dict[str, Any]:
    """Render a concise Markdown breakdown of waterfall steps and spend."""
    sim = calculate_channel_costs(volume, waterfall, channels=channels)
    lines = [
        f"# {title}",
        "",
        f"- Volume: {sim['volume']} | Chain: `{' -> '.join(sim['waterfall'])}` | Delivery: {sim['effective_delivery_pct']}% | Total: ${sim['total_cost']:.2f}",
        "",
        "| Channel | Attempts | Delivered | Unit Cost | Step Cost |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for s in sim["steps"]:
        lines.append(
            f"| {s['channel']} | {s['attempts']:.1f} | {s['delivered']:.1f} | ${s['unit_cost']:.4f} | ${s['step_cost']:.2f} |"
        )
    return {"format": "markdown", "content": "\n".join(lines), "total_cost": sim["total_cost"]}


_HANDLERS = {
    "calculate_channel_costs": calculate_channel_costs,
    "optimize_fallback_waterfall": optimize_fallback_waterfall,
    "compare_channel_mixes": compare_channel_mixes,
    "simulate_volume_budget": simulate_volume_budget,
    "render_cost_report_markdown": render_cost_report_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Omnichannel messaging cost and fallback optimizer")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
