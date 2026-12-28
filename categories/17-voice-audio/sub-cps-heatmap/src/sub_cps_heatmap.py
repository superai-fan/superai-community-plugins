"""Pure-Python SRT/WebVTT CPS/WPM reading-speed auditor and zero-CDN SVG heatmap renderer."""

from __future__ import annotations

import argparse
from html import escape
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sub-cps-heatmap"

_CPS_PRESETS: dict[str, dict[str, Any]] = {
    "netflix_en": {"label": "Netflix English Adult", "max_cps": 20.0},
    "netflix_zh": {"label": "Netflix Simplified Chinese", "max_cps": 12.0},
    "youtube_standard": {"label": "Web Video General", "max_cps": 21.0},
    "kids_easy": {"label": "Kids / Accessibility Slow", "max_cps": 15.0},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_subtitle_cps",
        "description": "Compute per-cue CPS/WPM reading speeds, severity buckets, and percentile statistics across SRT/WebVTT subtitles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "max_cps": {"type": "number", "default": 20.0},
                "include_spaces": {"type": "boolean", "default": False},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "render_cps_heatmap_svg",
        "description": "Render a standalone zero-CDN SVG subtitle reading-speed timeline heatmap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "max_cps": {"type": "number", "default": 20.0},
                "title": {"type": "string", "default": "Subtitle Reading Speed (CPS)"},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
                "width": {"type": "integer", "default": 760},
                "height": {"type": "integer", "default": 240},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "find_fast_cues",
        "description": "List subtitle cues exceeding max_cps with recommended minimum extra duration in milliseconds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "max_cps": {"type": "number", "default": 20.0},
                "include_spaces": {"type": "boolean", "default": False},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "compare_cps_presets",
        "description": "Compare a subtitle track against built-in platform CPS reading-speed standards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "include_spaces": {"type": "boolean", "default": False},
            },
            "required": ["subtitle"],
        },
    },
]


def _parse_ts_ms(ts: str) -> int:
    m = re.match(r"^(\d{1,2}):(\d{2}):(\d{2})[.,](\d{1,3})$", ts.strip())
    if not m:
        raise ValueError(f"Invalid timestamp: {ts}")
    h, mn, sec, frac = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4).ljust(3, "0"))
    return ((h * 3600) + (mn * 60) + sec) * 1000 + frac


def _parse_cues(subtitle: str) -> tuple[bool, list[dict[str, Any]]]:
    if not isinstance(subtitle, str):
        raise ValueError("subtitle must be a string.")
    text = subtitle.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    is_vtt = text.startswith("WEBVTT")
    if not text:
        return is_vtt, []
    cues: list[dict[str, Any]] = []
    for block in re.split(r"\n\s*\n", text):
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not lines or lines[0].startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            continue
        t_idx = -1
        for i, ln in enumerate(lines[:2]):
            if "-->" in ln:
                t_idx = i
                break
        if t_idx < 0:
            continue
        left, right = lines[t_idx].split("-->", 1)
        start_ms = _parse_ts_ms(left.strip())
        end_ms = _parse_ts_ms(right.strip().split(" ", 1)[0])
        body = re.sub(r"<[^>]+>", "", " ".join(lines[t_idx + 1 :])).strip()
        cues.append({"index": len(cues) + 1, "start_ms": start_ms, "end_ms": end_ms, "text": body})
    return is_vtt, cues


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    lo = int(pos)
    hi = min(len(ordered) - 1, lo + 1)
    frac = pos - lo
    return round(ordered[lo] * (1.0 - frac) + ordered[hi] * frac, 2)


def _bucket_for_cps(cps: float, max_cps: float) -> str:
    if cps <= max_cps * 0.75:
        return "comfort"
    if cps <= max_cps:
        return "brisk"
    if cps <= max_cps * 1.25:
        return "warning"
    return "critical"


def _color_for_bucket(bucket: str, dark: bool) -> str:
    if bucket == "comfort":
        return "#34d399" if dark else "#10b981"
    if bucket == "brisk":
        return "#38bdf8" if dark else "#0284c7"
    if bucket == "warning":
        return "#f59e0b" if dark else "#d97706"
    return "#f87171" if dark else "#dc2626"


def analyze_subtitle_cps(
    subtitle: str,
    max_cps: float = 20.0,
    include_spaces: bool = False,
) -> dict[str, Any]:
    """Compute per-cue CPS/WPM reading speeds and percentile stats."""
    cap = float(max_cps)
    if cap <= 0.0:
        raise ValueError("max_cps must be positive.")
    is_vtt, cues = _parse_cues(subtitle)
    rows: list[dict[str, Any]] = []
    buckets = {"comfort": 0, "brisk": 0, "warning": 0, "critical": 0}
    cps_vals: list[float] = []

    for cue in cues:
        dur_ms = max(1, cue["end_ms"] - cue["start_ms"])
        dur_sec = dur_ms / 1000.0
        txt = cue["text"]
        char_count = len(txt) if include_spaces else len(re.sub(r"\s+", "", txt))
        word_count = len(re.findall(r"[A-Za-z0-9']+", txt)) + len(re.findall(r"[\u4e00-\u9fff]", txt))
        cps = round(char_count / dur_sec, 2)
        wpm = round(word_count / (dur_sec / 60.0), 1)
        bucket = _bucket_for_cps(cps, cap)
        buckets[bucket] += 1
        cps_vals.append(cps)
        rows.append(
            {
                "index": cue["index"],
                "start_sec": round(cue["start_ms"] / 1000.0, 2),
                "end_sec": round(cue["end_ms"] / 1000.0, 2),
                "duration_ms": dur_ms,
                "chars": char_count,
                "cps": cps,
                "wpm": wpm,
                "bucket": bucket,
                "text": txt,
            }
        )

    over_count = buckets["warning"] + buckets["critical"]
    return {
        "format": "vtt" if is_vtt else "srt",
        "cue_count": len(rows),
        "max_cps_limit": cap,
        "over_limit_count": over_count,
        "pass_rate": round((len(rows) - over_count) / len(rows), 4) if rows else 1.0,
        "p50_cps": _percentile(cps_vals, 0.50),
        "p90_cps": _percentile(cps_vals, 0.90),
        "p95_cps": _percentile(cps_vals, 0.95),
        "max_cps": round(max(cps_vals), 2) if cps_vals else 0.0,
        "buckets": buckets,
        "cues": rows,
    }


def find_fast_cues(
    subtitle: str,
    max_cps: float = 20.0,
    include_spaces: bool = False,
) -> dict[str, Any]:
    """Return cues exceeding max_cps with recommended extra duration (ms)."""
    analysis = analyze_subtitle_cps(subtitle, max_cps=max_cps, include_spaces=include_spaces)
    cap = float(max_cps)
    fast: list[dict[str, Any]] = []
    for row in analysis["cues"]:
        if row["cps"] > cap:
            needed_ms = int(round((row["chars"] / cap) * 1000.0))
            extra_ms = max(0, needed_ms - row["duration_ms"])
            fast.append(
                {
                    "index": row["index"],
                    "start_sec": row["start_sec"],
                    "cps": row["cps"],
                    "bucket": row["bucket"],
                    "current_ms": row["duration_ms"],
                    "recommended_min_ms": needed_ms,
                    "extra_ms_needed": extra_ms,
                    "text": row["text"],
                }
            )
    return {
        "max_cps_limit": cap,
        "cue_count": analysis["cue_count"],
        "fast_cue_count": len(fast),
        "items": fast,
    }


def compare_cps_presets(subtitle: str, include_spaces: bool = False) -> dict[str, Any]:
    """Score a subtitle track against all built-in CPS reading-speed presets."""
    results: list[dict[str, Any]] = []
    for key, spec in _CPS_PRESETS.items():
        rep = analyze_subtitle_cps(subtitle, max_cps=spec["max_cps"], include_spaces=include_spaces)
        results.append(
            {
                "preset": key,
                "label": spec["label"],
                "max_cps": spec["max_cps"],
                "over_limit_count": rep["over_limit_count"],
                "pass_rate": rep["pass_rate"],
                "passed": rep["over_limit_count"] == 0,
            }
        )
    return {"cue_count": results[0]["over_limit_count"] if not results else analyze_subtitle_cps(subtitle)["cue_count"], "presets": results}


def render_cps_heatmap_svg(
    subtitle: str,
    max_cps: float = 20.0,
    title: str = "Subtitle Reading Speed (CPS)",
    theme: str = "light",
    width: int = 760,
    height: int = 240,
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG reading-speed heatmap."""
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'.")
    analysis = analyze_subtitle_cps(subtitle, max_cps=max_cps)
    dark = theme == "dark"
    bg = "#0f172a" if dark else "#ffffff"
    fg = "#f8fafc" if dark else "#0f172a"
    muted = "#94a3b8" if dark else "#64748b"
    grid = "#1e293b" if dark else "#e2e8f0"

    w = max(360, int(width))
    h = max(180, int(height))
    pad_l, pad_r, pad_t, pad_b = 44, 24, 48, 28
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    cues = analysis["cues"]
    n = max(1, len(cues))
    cap = float(max_cps)
    y_max = max(cap * 1.4, analysis["max_cps"] * 1.1, 10.0)
    bar_step = plot_w / float(n)
    bar_w = max(2.0, bar_step * 0.78)
    limit_y = pad_t + plot_h - (cap / y_max) * plot_h

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(title)}">',
        f'  <rect width="{w}" height="{h}" rx="12" fill="{bg}" />',
        f'  <text x="{pad_l}" y="26" fill="{fg}" font-family="system-ui, sans-serif" font-size="15" font-weight="600">{escape(title)}</text>',
        f'  <text x="{w - pad_r}" y="26" text-anchor="end" fill="{muted}" font-family="system-ui, sans-serif" font-size="11">P95 {analysis["p95_cps"]} CPS | Over {analysis["over_limit_count"]}/{analysis["cue_count"]}</text>',
        f'  <line x1="{pad_l}" y1="{pad_t + plot_h}" x2="{w - pad_r}" y2="{pad_t + plot_h}" stroke="{grid}" stroke-width="1" />',
        f'  <line x1="{pad_l}" y1="{limit_y:.1f}" x2="{w - pad_r}" y2="{limit_y:.1f}" stroke="{muted}" stroke-dasharray="4 4" stroke-width="1.2" />',
        f'  <text x="{pad_l - 6}" y="{limit_y + 4:.1f}" text-anchor="end" fill="{muted}" font-family="system-ui, sans-serif" font-size="10">{int(cap)}</text>',
    ]

    for i, row in enumerate(cues):
        x = pad_l + i * bar_step + (bar_step - bar_w) * 0.5
        bh = max(3.0, (row["cps"] / y_max) * plot_h)
        y = pad_t + plot_h - bh
        color = _color_for_bucket(row["bucket"], dark)
        parts.append(
            f'  <rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="2" fill="{color}">'
            f'<title>Cue #{row["index"]}: {row["cps"]} CPS ({row["bucket"]})</title></rect>'
        )
    parts.append("</svg>")
    return {
        "cue_count": analysis["cue_count"],
        "over_limit_count": analysis["over_limit_count"],
        "svg": "\n".join(parts) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "analyze_subtitle_cps":
        return analyze_subtitle_cps(**args)
    if name == "render_cps_heatmap_svg":
        return render_cps_heatmap_svg(**args)
    if name == "find_fast_cues":
        return find_fast_cues(**args)
    if name == "compare_cps_presets":
        return compare_cps_presets(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Subtitle Reading-Speed Heatmap & QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        arg_obj = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arg_obj)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
