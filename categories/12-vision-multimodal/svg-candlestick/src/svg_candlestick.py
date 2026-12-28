"""Pure-stdlib OHLC candlestick + volume + moving-average SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-svg-candlestick"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "axis": "#64748b",
        "text": "#0f172a",
        "muted": "#64748b",
        "ma": ["#7c3aed", "#0891b2", "#475569"],
        "palettes": {
            "colorblind": {"up": "#2563eb", "down": "#ea580c", "hollow_up": True},
            "classic": {"up": "#059669", "down": "#dc2626", "hollow_up": False},
        },
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "axis": "#94a3b8",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "ma": ["#c084fc", "#22d3ee", "#cbd5e1"],
        "palettes": {
            "colorblind": {"up": "#60a5fa", "down": "#fb923c", "hollow_up": True},
            "classic": {"up": "#34d399", "down": "#f87171", "hollow_up": False},
        },
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_ohlc_bars",
        "description": "Validate OHLCV bar dicts or arrays and flag geometry/volume anomalies.",
        "inputSchema": {
            "type": "object",
            "properties": {"bars": {"type": "array"}},
            "required": ["bars"],
        },
    },
    {
        "name": "compute_moving_averages",
        "description": "Compute SMA and EMA close-price overlays for specified window lengths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bars": {"type": "array"},
                "sma_windows": {"type": "array"},
                "ema_windows": {"type": "array"},
            },
            "required": ["bars"],
        },
    },
    {
        "name": "compute_ohlc_stats",
        "description": "Compute period return %, volatility, bullish/bearish counts, bounds, and doji/engulfing patterns.",
        "inputSchema": {
            "type": "object",
            "properties": {"bars": {"type": "array"}},
            "required": ["bars"],
        },
    },
    {
        "name": "render_candlestick_svg",
        "description": "Render an accessible dark/light OHLC candlestick + volume + MA overlay SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bars": {"type": "array"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "palette": {"type": "string", "enum": ["colorblind", "classic"]},
                "sma_windows": {"type": "array"},
                "ema_windows": {"type": "array"},
                "show_volume": {"type": "boolean"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["bars"],
        },
    },
    {
        "name": "export_ohlc_summary",
        "description": "Export OHLCV bars and detected candle signals as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {"bars": {"type": "array"}, "limit": {"type": "integer"}},
            "required": ["bars"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 1000:
        return f"{val:.1f}"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _parse_bars(bars: list[Any], strict: bool = True) -> tuple[list[dict[str, Any]], list[str]]:
    if not isinstance(bars, list) or not bars:
        raise ValueError("bars must be a non-empty list")
    parsed: list[dict[str, Any]] = []
    issues: list[str] = []
    for idx, raw in enumerate(bars):
        if isinstance(raw, dict):
            dt = str(raw.get("date") or raw.get("label") or raw.get("t") or f"B{idx + 1}")
            o = float(raw["open"])
            h = float(raw["high"])
            l = float(raw["low"])
            c = float(raw["close"])
            v = float(raw.get("volume", 0.0))
        elif isinstance(raw, (list, tuple)) and len(raw) >= 5:
            dt = str(raw[0])
            o, h, l, c = float(raw[1]), float(raw[2]), float(raw[3]), float(raw[4])
            v = float(raw[5]) if len(raw) >= 6 else 0.0
        else:
            raise ValueError(f"bars[{idx}] must be OHLC object or [date, open, high, low, close, volume?]")
        if not all(math.isfinite(x) for x in (o, h, l, c, v)):
            raise ValueError(f"bars[{idx}] contains non-finite numbers")
        if h < max(o, c):
            issues.append(f"bars[{idx}] ({dt}): high {h} < max(open, close) {max(o, c)}")
        if l > min(o, c):
            issues.append(f"bars[{idx}] ({dt}): low {l} > min(open, close) {min(o, c)}")
        if v < 0:
            issues.append(f"bars[{idx}] ({dt}): negative volume {v}")
        parsed.append({"index": idx, "date": dt, "open": o, "high": h, "low": l, "close": c, "volume": v})
    if strict and issues:
        raise ValueError("; ".join(issues[:3]))
    return parsed, issues


def validate_ohlc_bars(bars: list[Any]) -> dict[str, Any]:
    """Validate OHLCV bars and return any geometry/volume anomalies."""
    parsed, issues = _parse_bars(bars, strict=False)
    return {
        "valid": len(issues) == 0,
        "bar_count": len(parsed),
        "issue_count": len(issues),
        "issues": issues,
        "has_volume": any(b["volume"] > 0 for b in parsed),
    }


def _sma(closes: list[float], window: int) -> list[float | None]:
    w = max(1, int(window))
    out: list[float | None] = []
    for i in range(len(closes)):
        if i + 1 < w:
            out.append(None)
        else:
            out.append(round(sum(closes[i + 1 - w : i + 1]) / w, 4))
    return out


def _ema(closes: list[float], window: int) -> list[float | None]:
    w = max(1, int(window))
    k = 2.0 / (w + 1.0)
    out: list[float | None] = []
    prev: float | None = None
    for i, c in enumerate(closes):
        if i + 1 < w:
            out.append(None)
        elif prev is None:
            prev = sum(closes[:w]) / w
            out.append(round(prev, 4))
        else:
            prev = c * k + prev * (1.0 - k)
            out.append(round(prev, 4))
    return out


def compute_moving_averages(
    bars: list[Any],
    sma_windows: list[int] | None = None,
    ema_windows: list[int] | None = None,
) -> dict[str, Any]:
    """Compute SMA and EMA overlays over close prices."""
    parsed, _ = _parse_bars(bars, strict=True)
    closes = [b["close"] for b in parsed]
    sma_w = [int(w) for w in (sma_windows or []) if int(w) >= 1]
    ema_w = [int(w) for w in (ema_windows or []) if int(w) >= 1]
    return {
        "bar_count": len(parsed),
        "sma": {f"SMA{w}": _sma(closes, w) for w in sma_w},
        "ema": {f"EMA{w}": _ema(closes, w) for w in ema_w},
    }


def _detect_signals(parsed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    signals: list[dict[str, Any]] = []
    for i, b in enumerate(parsed):
        body = abs(b["close"] - b["open"])
        rng = b["high"] - b["low"]
        if rng > 0 and body / rng <= 0.12:
            signals.append({"index": i, "date": b["date"], "pattern": "doji"})
        if i > 0:
            p = parsed[i - 1]
            p_bear = p["close"] < p["open"]
            p_bull = p["close"] > p["open"]
            if p_bear and b["close"] > b["open"] and b["open"] <= p["close"] and b["close"] >= p["open"]:
                signals.append({"index": i, "date": b["date"], "pattern": "bullish_engulfing"})
            elif p_bull and b["close"] < b["open"] and b["open"] >= p["close"] and b["close"] <= p["open"]:
                signals.append({"index": i, "date": b["date"], "pattern": "bearish_engulfing"})
    return signals


def compute_ohlc_stats(bars: list[Any]) -> dict[str, Any]:
    """Compute period return, volatility, bullish/bearish counts, and candle patterns."""
    parsed, _ = _parse_bars(bars, strict=True)
    first_o = parsed[0]["open"]
    last_c = parsed[-1]["close"]
    ret_pct = ((last_c - first_o) / first_o * 100.0) if first_o else 0.0
    rets = [
        ((parsed[i]["close"] - parsed[i - 1]["close"]) / parsed[i - 1]["close"])
        for i in range(1, len(parsed))
        if parsed[i - 1]["close"] != 0
    ]
    vol = statistics.pstdev(rets) * 100.0 if len(rets) >= 2 else 0.0
    bull = sum(1 for b in parsed if b["close"] >= b["open"])
    return {
        "bar_count": len(parsed),
        "first_open": first_o,
        "last_close": last_c,
        "period_return_pct": round(ret_pct, 2),
        "volatility_pct": round(vol, 2),
        "max_high": max(b["high"] for b in parsed),
        "min_low": min(b["low"] for b in parsed),
        "total_volume": round(sum(b["volume"] for b in parsed), 2),
        "bullish_bars": bull,
        "bearish_bars": len(parsed) - bull,
        "signals": _detect_signals(parsed),
    }


def export_ohlc_summary(bars: list[Any], limit: int = 10) -> dict[str, Any]:
    """Export recent OHLC bars and detected signals as Markdown."""
    parsed, _ = _parse_bars(bars, strict=True)
    sig_map: dict[int, list[str]] = {}
    for s in _detect_signals(parsed):
        sig_map.setdefault(s["index"], []).append(s["pattern"])
    lim = max(1, int(limit))
    subset = parsed[-lim:]
    md = ["| Date | Open | High | Low | Close | Volume | Signal |", "| --- | ---: | ---: | ---: | ---: | ---: | --- |"]
    for b in subset:
        sig = ", ".join(sig_map.get(b["index"], [])) or "-"
        md.append(f"| {b['date']} | {_fmt_num(b['open'])} | {_fmt_num(b['high'])} | {_fmt_num(b['low'])} | {_fmt_num(b['close'])} | {_fmt_num(b['volume'])} | {sig} |")
    return {"bar_count": len(subset), "markdown": "\n".join(md)}


def render_candlestick_svg(
    bars: list[Any],
    title: str = "OHLC Candlestick Chart",
    theme: str = "light",
    palette: str = "colorblind",
    sma_windows: list[int] | None = None,
    ema_windows: list[int] | None = None,
    show_volume: bool = True,
    width: int = 760,
    height: int = 440,
) -> dict[str, Any]:
    """Render an accessible dark/light OHLC candlestick + volume + MA overlay SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    p_key = (palette or "colorblind").strip().lower()
    if p_key not in {"colorblind", "classic"}:
        raise ValueError("palette must be 'colorblind' or 'classic'")
    th = _THEMES[t_key]
    pal = th["palettes"][p_key]
    parsed, _ = _parse_bars(bars, strict=True)
    stats = compute_ohlc_stats(bars)
    has_vol = bool(show_volume and any(b["volume"] > 0 for b in parsed))
    ma_data = compute_moving_averages(bars, sma_windows=sma_windows, ema_windows=ema_windows)

    w, h = max(440, int(width)), max(300, int(height))
    left, right, top, bottom = 58.0, 24.0, 60.0, 42.0
    plot_w = w - left - right
    avail_h = h - top - bottom
    price_h = avail_h * (0.74 if has_vol else 1.0)
    vol_top = top + price_h + 16.0
    vol_h = max(0.0, avail_h - price_h - 16.0) if has_vol else 0.0

    min_p = min(b["low"] for b in parsed)
    max_p = max(b["high"] for b in parsed)
    span_p = max(1e-6, max_p - min_p)
    pad_p = span_p * 0.06
    lo_p, hi_p = min_p - pad_p, max_p + pad_p

    def py(val: float) -> float:
        return top + (hi_p - val) / (hi_p - lo_p) * price_h

    n = len(parsed)
    slot_w = plot_w / n
    body_w = max(3.0, min(18.0, slot_w * 0.62))

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="cs-title cs-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="cs-title">{_esc(title)}</title>',
        f'<desc id="cs-desc">OHLC chart with {n} bars, return {stats["period_return_pct"]}%, palette {p_key}.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="44" fill="{th["muted"]}" font-size="10.5">{n} bars | return: {stats["period_return_pct"]:+.2f}% | range: {_fmt_num(min_p)}–{_fmt_num(max_p)} | palette: {p_key}</text>',
    ]

    # Price grid
    for ti in range(5):
        frac = ti / 4.0
        pv = lo_p + frac * (hi_p - lo_p)
        gy = py(pv)
        parts.append(f'<line x1="{left:.1f}" y1="{gy:.1f}" x2="{left + plot_w:.1f}" y2="{gy:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
        parts.append(f'<text x="{left - 7:.1f}" y="{gy + 3.5:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9.5">{_fmt_num(pv)}</text>')

    max_v = max((b["volume"] for b in parsed), default=1.0) or 1.0
    label_step = max(1, n // 7)
    for i, b in enumerate(parsed):
        cx = left + (i + 0.5) * slot_w
        is_up = b["close"] >= b["open"]
        col = pal["up"] if is_up else pal["down"]
        fill = th["bg"] if (is_up and pal["hollow_up"]) else col
        parts.append(f'<line x1="{cx:.1f}" y1="{py(b["high"]):.1f}" x2="{cx:.1f}" y2="{py(b["low"]):.1f}" stroke="{col}" stroke-width="1.4"/>')
        y_o, y_c = py(b["open"]), py(b["close"])
        by = min(y_o, y_c)
        bh = max(1.5, abs(y_c - y_o))
        tip = f"{b['date']}: O={_fmt_num(b['open'])} H={_fmt_num(b['high'])} L={_fmt_num(b['low'])} C={_fmt_num(b['close'])} V={_fmt_num(b['volume'])}"
        parts.append(f'<rect x="{cx - body_w * 0.5:.1f}" y="{by:.1f}" width="{body_w:.1f}" height="{bh:.1f}" fill="{fill}" stroke="{col}" stroke-width="1.4"><title>{_esc(tip)}</title></rect>')
        if has_vol and b["volume"] > 0:
            vh = (b["volume"] / max_v) * vol_h
            parts.append(f'<rect x="{cx - body_w * 0.5:.1f}" y="{vol_top + vol_h - vh:.1f}" width="{body_w:.1f}" height="{vh:.1f}" fill="{col}" fill-opacity="0.48"/>')
        if i % label_step == 0 or i == n - 1:
            parts.append(f'<text x="{cx:.1f}" y="{h - 14:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9">{_esc(b["date"])}</text>')

    # Moving average overlays
    overlays = list(ma_data["sma"].items()) + list(ma_data["ema"].items())
    for oi, (ma_name, series) in enumerate(overlays):
        col = th["ma"][oi % len(th["ma"])]
        pts = [f"{left + (i + 0.5) * slot_w:.1f},{py(val):.1f}" for i, val in enumerate(series) if val is not None]
        if len(pts) >= 2:
            parts.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{col}" stroke-width="1.8" stroke-linejoin="round"><title>{_esc(ma_name)}</title></polyline>')

    if has_vol:
        parts.append(f'<text x="{left - 7:.1f}" y="{vol_top + 10:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="8.5">Vol</text>')
    parts.append("</svg>")
    return {
        "bar_count": n,
        "period_return_pct": stats["period_return_pct"],
        "palette": p_key,
        "has_volume": has_vol,
        "overlay_count": len(overlays),
        "width": w,
        "height": h,
        "theme": t_key,
        "accessible": True,
        "svg": "\n".join(parts),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "validate_ohlc_bars":
            res = validate_ohlc_bars(payload["bars"])
        elif name == "compute_moving_averages":
            res = compute_moving_averages(
                payload["bars"],
                sma_windows=payload.get("sma_windows"),
                ema_windows=payload.get("ema_windows"),
            )
        elif name == "compute_ohlc_stats":
            res = compute_ohlc_stats(payload["bars"])
        elif name == "render_candlestick_svg":
            res = render_candlestick_svg(
                payload["bars"],
                title=str(payload.get("title", "OHLC Candlestick Chart")),
                theme=str(payload.get("theme", "light")),
                palette=str(payload.get("palette", "colorblind")),
                sma_windows=payload.get("sma_windows"),
                ema_windows=payload.get("ema_windows"),
                show_volume=bool(payload.get("show_volume", True)),
                width=int(payload.get("width", 760)), height=int(payload.get("height", 440)),
            )
        elif name == "export_ohlc_summary":
            res = export_ohlc_summary(payload["bars"], limit=int(payload.get("limit", 10)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="OHLC candlestick SVG generator")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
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
