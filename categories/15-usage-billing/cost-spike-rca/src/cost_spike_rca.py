"""Multi-Dimension Spend Variance Bridge (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from dataclasses import dataclass
from typing import Any

PLUGIN_ID = "superai-cost-spike-rca"

DIMENSIONS = ("tenant", "model", "region")


@dataclass(frozen=True)
class SpendLine:
    """Normalized billing line item for one period."""

    tenant: str
    model: str
    region: str
    units: float
    unit_price: float

    @property
    def cost_usd(self) -> float:
        return self.units * self.unit_price


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _parse_lines(raw: Any, label: str) -> list[SpendLine]:
    if not isinstance(raw, list):
        raise ValueError(f"{label} must be a list")
    parsed: list[SpendLine] = []
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"{label}[{idx}] must be an object")
        tenant = str(entry.get("tenant", "default")).strip() or "default"
        model = str(entry.get("model", "default")).strip() or "default"
        region = str(entry.get("region", "global")).strip() or "global"
        units = _require_non_negative(entry.get("units", 0.0), f"{label}[{idx}].units")
        unit_price = _require_non_negative(entry.get("unit_price", 0.0), f"{label}[{idx}].unit_price")
        parsed.append(
            SpendLine(tenant=tenant, model=model, region=region, units=units, unit_price=unit_price)
        )
    return parsed


def _group_by_key(lines: list[SpendLine], key_fn: Any) -> dict[Any, tuple[float, float]]:
    """Return mapping key -> (total_units, total_cost_usd)."""
    acc: dict[Any, list[float]] = {}
    for line in lines:
        key = key_fn(line)
        bucket = acc.setdefault(key, [0.0, 0.0])
        bucket[0] += line.units
        bucket[1] += line.cost_usd
    return {k: (v[0], v[1]) for k, v in acc.items()}


def decompose_spend_variance(
    baseline: list[dict[str, Any]],
    current: list[dict[str, Any]],
) -> dict[str, Any]:
    """Decompose bill delta into new/churned tenant, volume, price, and mix effects."""
    base_lines = _parse_lines(baseline, "baseline")
    curr_lines = _parse_lines(current, "current")
    if not base_lines and not curr_lines:
        raise ValueError("At least one of baseline or current must be non-empty")

    base_total = sum(line.cost_usd for line in base_lines)
    curr_total = sum(line.cost_usd for line in curr_lines)
    total_delta = curr_total - base_total

    base_tenants = _group_by_key(base_lines, lambda ln: ln.tenant)
    curr_tenants = _group_by_key(curr_lines, lambda ln: ln.tenant)
    all_tenants = sorted(set(base_tenants) | set(curr_tenants))

    base_tm = _group_by_key(base_lines, lambda ln: (ln.tenant, ln.model, ln.region))
    curr_tm = _group_by_key(curr_lines, lambda ln: (ln.tenant, ln.model, ln.region))

    new_tenant_effect = 0.0
    churned_tenant_effect = 0.0
    volume_effect = 0.0
    price_effect = 0.0
    mix_effect = 0.0

    for tenant in all_tenants:
        b_info = base_tenants.get(tenant)
        c_info = curr_tenants.get(tenant)
        if b_info is None and c_info is not None:
            new_tenant_effect += c_info[1]
            continue
        if c_info is None and b_info is not None:
            churned_tenant_effect -= b_info[1]
            continue
        assert b_info is not None and c_info is not None
        b_units, b_cost = b_info
        c_units, c_cost = c_info
        t_delta = c_cost - b_cost
        b_avg_price = (b_cost / b_units) if b_units > 0.0 else 0.0

        # Scale baseline tenant volume uniformly to isolate pure volume change
        t_volume = (c_units - b_units) * b_avg_price
        volume_effect += t_volume

        # Within returning tenant, compute exact price delta on overlapping line items
        t_keys = {k for k in (set(base_tm) | set(curr_tm)) if k[0] == tenant}
        t_price = 0.0
        for key in t_keys:
            bu, bc = base_tm.get(key, (0.0, 0.0))
            cu, cc = curr_tm.get(key, (0.0, 0.0))
            if bu > 0.0 and cu > 0.0:
                bp = bc / bu
                cp = cc / cu
                t_price += (cp - bp) * cu
        price_effect += t_price
        # Residual captures model/region mix shift (including newly adopted models)
        mix_effect += t_delta - t_volume - t_price

    reconciled = (
        base_total
        + new_tenant_effect
        + churned_tenant_effect
        + volume_effect
        + price_effect
        + mix_effect
    )
    bridge = [
        {"step": "baseline_total", "label": "Baseline", "amount_usd": round(base_total, 2), "kind": "total"},
        {"step": "new_tenants", "label": "New Tenants", "amount_usd": round(new_tenant_effect, 2), "kind": "delta"},
        {"step": "churned_tenants", "label": "Churned Tenants", "amount_usd": round(churned_tenant_effect, 2), "kind": "delta"},
        {"step": "volume_effect", "label": "Volume", "amount_usd": round(volume_effect, 2), "kind": "delta"},
        {"step": "price_effect", "label": "Rate/Price", "amount_usd": round(price_effect, 2), "kind": "delta"},
        {"step": "mix_effect", "label": "Model Mix", "amount_usd": round(mix_effect, 2), "kind": "delta"},
        {"step": "current_total", "label": "Current", "amount_usd": round(curr_total, 2), "kind": "total"},
    ]
    delta_pct = round((total_delta / base_total) * 100.0, 2) if base_total > 0.0 else (100.0 if curr_total > 0.0 else 0.0)

    return {
        "plugin_id": PLUGIN_ID,
        "baseline_total_usd": round(base_total, 2),
        "current_total_usd": round(curr_total, 2),
        "total_delta_usd": round(total_delta, 2),
        "total_delta_pct": delta_pct,
        "effects": {
            "new_tenants_usd": round(new_tenant_effect, 2),
            "churned_tenants_usd": round(churned_tenant_effect, 2),
            "volume_effect_usd": round(volume_effect, 2),
            "price_effect_usd": round(price_effect, 2),
            "mix_effect_usd": round(mix_effect, 2),
        },
        "reconciled_current_usd": round(reconciled, 2),
        "reconciliation_gap_usd": round(curr_total - reconciled, 6),
        "bridge": bridge,
    }


def rank_root_cause_drivers(
    baseline: list[dict[str, Any]],
    current: list[dict[str, Any]],
    top_n: int = 10,
) -> dict[str, Any]:
    """Rank (tenant, model, region) line items by impact on spend variance."""
    if isinstance(top_n, bool) or not isinstance(top_n, int) or top_n <= 0:
        raise ValueError("top_n must be a positive integer")
    base_lines = _parse_lines(baseline, "baseline")
    curr_lines = _parse_lines(current, "current")
    if not base_lines and not curr_lines:
        raise ValueError("At least one of baseline or current must be non-empty")

    base_map = _group_by_key(base_lines, lambda ln: (ln.tenant, ln.model, ln.region))
    curr_map = _group_by_key(curr_lines, lambda ln: (ln.tenant, ln.model, ln.region))
    all_keys = set(base_map) | set(curr_map)
    total_abs = sum(abs(curr_map.get(k, (0.0, 0.0))[1] - base_map.get(k, (0.0, 0.0))[1]) for k in all_keys)

    drivers: list[dict[str, Any]] = []
    for key in all_keys:
        tenant, model, region = key
        bu, bc = base_map.get(key, (0.0, 0.0))
        cu, cc = curr_map.get(key, (0.0, 0.0))
        delta = cc - bc
        bp = (bc / bu) if bu > 0.0 else 0.0
        cp = (cc / cu) if cu > 0.0 else 0.0
        if bu == 0.0 and cu > 0.0:
            primary = "new_usage"
        elif cu == 0.0 and bu > 0.0:
            primary = "churned_usage"
        elif abs((cp - bp) * cu) > abs((cu - bu) * bp):
            primary = "rate_change"
        else:
            primary = "volume_change"
        share_abs = round((abs(delta) / total_abs) * 100.0, 2) if total_abs > 0.0 else 0.0
        pct = round((delta / bc) * 100.0, 2) if bc > 0.0 else (100.0 if cc > 0.0 else 0.0)
        drivers.append(
            {
                "tenant": tenant,
                "model": model,
                "region": region,
                "baseline_usd": round(bc, 2),
                "current_usd": round(cc, 2),
                "delta_usd": round(delta, 2),
                "delta_pct": pct,
                "share_of_abs_variance_pct": share_abs,
                "primary_driver": primary,
            }
        )

    drivers.sort(key=lambda d: (-abs(d["delta_usd"]), d["tenant"], d["model"], d["region"]))
    return {
        "plugin_id": PLUGIN_ID,
        "driver_count": len(drivers),
        "top_n": top_n,
        "drivers": drivers[:top_n],
    }


def render_waterfall_svg(
    baseline: list[dict[str, Any]],
    current: list[dict[str, Any]],
    title: str = "Spend Variance Bridge (USD)",
    width: int = 760,
    height: int = 340,
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG waterfall chart from the variance bridge."""
    if isinstance(width, bool) or not isinstance(width, int) or width < 320:
        raise ValueError("width must be an integer >= 320")
    if isinstance(height, bool) or not isinstance(height, int) or height < 200:
        raise ValueError("height must be an integer >= 200")
    variance = decompose_spend_variance(baseline, current)
    bridge = variance["bridge"]

    running = 0.0
    segments: list[tuple[str, float, float, float, str]] = []
    for item in bridge:
        amt = float(item["amount_usd"])
        if item["kind"] == "total":
            lo, hi = 0.0, amt
            running = amt
            color = "#334155"
        else:
            start = running
            end = running + amt
            lo, hi = min(start, end), max(start, end)
            running = end
            color = "#dc2626" if amt > 0.0 else ("#059669" if amt < 0.0 else "#94a3b8")
        segments.append((item["label"], lo, hi, amt, color))

    max_val = max((seg[2] for seg in segments), default=1.0)
    min_val = min((seg[1] for seg in segments), default=0.0)
    span = max(max_val - min_val, 1.0)
    pad_left, pad_right, pad_top, pad_bottom = 64, 24, 52, 56
    plot_w = width - pad_left - pad_right
    plot_h = height - pad_top - pad_bottom
    slot_w = plot_w / len(segments)
    bar_w = max(20.0, slot_w * 0.62)

    def _y(val: float) -> float:
        return pad_top + plot_h - ((val - min_val) / span) * plot_h

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{html.escape(title)}">',
        f'<rect width="{width}" height="{height}" fill="#ffffff" rx="8"/>',
        f'<text x="{pad_left}" y="30" font-family="sans-serif" font-size="16" font-weight="600" fill="#0f172a">{html.escape(title)}</text>',
        f'<line x1="{pad_left}" y1="{_y(0.0):.1f}" x2="{width - pad_right}" y2="{_y(0.0):.1f}" stroke="#cbd5e1" stroke-width="1"/>',
    ]
    for idx, (label, lo, hi, amt, color) in enumerate(segments):
        x = pad_left + idx * slot_w + (slot_w - bar_w) / 2.0
        y_top = _y(hi)
        bar_h = max(2.0, _y(lo) - y_top)
        parts.append(
            f'<rect x="{x:.1f}" y="{y_top:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" fill="{color}" rx="3"/>'
        )
        prefix = "+" if amt > 0.0 and label not in ("Baseline", "Current") else ""
        val_txt = f"{prefix}{amt:,.0f}"
        parts.append(
            f'<text x="{x + bar_w / 2.0:.1f}" y="{max(pad_top - 4, y_top - 6):.1f}" text-anchor="middle" font-family="sans-serif" font-size="11" fill="#1e293b">{val_txt}</text>'
        )
        parts.append(
            f'<text x="{x + bar_w / 2.0:.1f}" y="{height - 26}" text-anchor="middle" font-family="sans-serif" font-size="11" fill="#475569">{html.escape(label)}</text>'
        )
    parts.append("</svg>")
    svg = "\n".join(parts)
    return {
        "plugin_id": PLUGIN_ID,
        "width": width,
        "height": height,
        "total_delta_usd": variance["total_delta_usd"],
        "svg": svg,
    }


def aggregate_variance_by_dimension(
    baseline: list[dict[str, Any]],
    current: list[dict[str, Any]],
    dimension: str = "model",
) -> dict[str, Any]:
    """Aggregate spend variance grouped by tenant, model, or region."""
    if dimension not in DIMENSIONS:
        raise ValueError(f"dimension must be one of {DIMENSIONS}")
    base_lines = _parse_lines(baseline, "baseline")
    curr_lines = _parse_lines(current, "current")
    if not base_lines and not curr_lines:
        raise ValueError("At least one of baseline or current must be non-empty")

    key_fn = lambda ln: getattr(ln, dimension)
    b_map = _group_by_key(base_lines, key_fn)
    c_map = _group_by_key(curr_lines, key_fn)
    rows: list[dict[str, Any]] = []
    for key in sorted(set(b_map) | set(c_map)):
        bu, bc = b_map.get(key, (0.0, 0.0))
        cu, cc = c_map.get(key, (0.0, 0.0))
        delta = cc - bc
        pct = round((delta / bc) * 100.0, 2) if bc > 0.0 else (100.0 if cc > 0.0 else 0.0)
        rows.append(
            {
                "key": key,
                "baseline_units": round(bu, 2),
                "current_units": round(cu, 2),
                "baseline_usd": round(bc, 2),
                "current_usd": round(cc, 2),
                "delta_usd": round(delta, 2),
                "delta_pct": pct,
            }
        )
    rows.sort(key=lambda r: (-abs(r["delta_usd"]), r["key"]))
    return {
        "plugin_id": PLUGIN_ID,
        "dimension": dimension,
        "group_count": len(rows),
        "groups": rows,
    }


_LINES_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "tenant": {"type": "string"},
            "model": {"type": "string"},
            "region": {"type": "string"},
            "units": {"type": "number", "minimum": 0},
            "unit_price": {"type": "number", "minimum": 0},
        },
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "decompose_spend_variance",
        "description": "Decompose period-over-period bill delta into new/churned, volume, price, and mix effects.",
        "inputSchema": {
            "type": "object",
            "required": ["baseline", "current"],
            "properties": {
                "baseline": _LINES_SCHEMA,
                "current": _LINES_SCHEMA,
            },
        },
    },
    {
        "name": "rank_root_cause_drivers",
        "description": "Rank (tenant, model, region) line items by variance impact and driver type.",
        "inputSchema": {
            "type": "object",
            "required": ["baseline", "current"],
            "properties": {
                "baseline": _LINES_SCHEMA,
                "current": _LINES_SCHEMA,
                "top_n": {"type": "integer", "default": 10},
            },
        },
    },
    {
        "name": "render_waterfall_svg",
        "description": "Render a standalone zero-CDN SVG waterfall bridge chart.",
        "inputSchema": {
            "type": "object",
            "required": ["baseline", "current"],
            "properties": {
                "baseline": _LINES_SCHEMA,
                "current": _LINES_SCHEMA,
                "title": {"type": "string", "default": "Spend Variance Bridge (USD)"},
                "width": {"type": "integer", "default": 760},
                "height": {"type": "integer", "default": 340},
            },
        },
    },
    {
        "name": "aggregate_variance_by_dimension",
        "description": "Aggregate baseline, current, and variance deltas by tenant, model, or region.",
        "inputSchema": {
            "type": "object",
            "required": ["baseline", "current"],
            "properties": {
                "baseline": _LINES_SCHEMA,
                "current": _LINES_SCHEMA,
                "dimension": {"type": "string", "enum": list(DIMENSIONS), "default": "model"},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the spend variance bridge functions."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "decompose_spend_variance":
        return decompose_spend_variance(**args)
    if name == "rank_root_cause_drivers":
        return rank_root_cause_drivers(**args)
    if name == "render_waterfall_svg":
        return render_waterfall_svg(**args)
    if name == "aggregate_variance_by_dimension":
        return aggregate_variance_by_dimension(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Multi-Dimension Spend Variance Bridge")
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
