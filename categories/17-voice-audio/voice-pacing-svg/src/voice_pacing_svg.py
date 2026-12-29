"""Pure-Python speech cadence WPM/CPM analyzer and standalone zero-CDN SVG heatmap generator."""

from __future__ import annotations

import argparse
from html import escape
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-voice-pacing-svg"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_speech_cadence",
        "description": "Compute per-window WPM/CPM speaking rate and pause density from SRT/WebVTT text or timed JSON segments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "segments": {"type": "array", "items": {"type": "object"}},
                "window_sec": {"type": "number", "default": 15.0},
                "language": {"type": "string", "enum": ["en", "zh", "auto"], "default": "auto"},
                "target_rate": {"type": "number"},
            },
        },
    },
    {
        "name": "render_pacing_heatmap_svg",
        "description": "Render a standalone zero-CDN SVG speech cadence and pause-density heatmap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "segments": {"type": "array", "items": {"type": "object"}},
                "window_sec": {"type": "number", "default": 15.0},
                "language": {"type": "string", "enum": ["en", "zh", "auto"], "default": "auto"},
                "title": {"type": "string", "default": "Speech Cadence & Pause Heatmap"},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
                "width": {"type": "integer", "default": 760},
                "height": {"type": "integer", "default": 280},
            },
        },
    },
    {
        "name": "find_pacing_outliers",
        "description": "Identify rushed (too fast) and dragging (too slow) cadence windows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "segments": {"type": "array", "items": {"type": "object"}},
                "window_sec": {"type": "number", "default": 15.0},
                "language": {"type": "string", "enum": ["en", "zh", "auto"], "default": "auto"},
                "tolerance_ratio": {"type": "number", "default": 0.25},
            },
        },
    },
    {
        "name": "summarize_cadence_profile",
        "description": "Classify overall delivery tempo (calm, balanced, brisk, rushed) with rate quantiles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "segments": {"type": "array", "items": {"type": "object"}},
                "window_sec": {"type": "number", "default": 15.0},
                "language": {"type": "string", "enum": ["en", "zh", "auto"], "default": "auto"},
            },
        },
    },
]


def _parse_ts_sec(ts: str) -> float:
    m = re.match(r"^(\d{1,2}):(\d{2}):(\d{2})[.,](\d{1,3})$", ts.strip())
    if not m:
        raise ValueError(f"Invalid timestamp: {ts}")
    h, mn, sec, frac = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4).ljust(3, "0"))
    return h * 3600.0 + mn * 60.0 + sec + frac / 1000.0


def _load_segments(subtitle: str | None, segments: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    if segments is not None:
        if not isinstance(segments, list) or not segments:
            raise ValueError("segments must be a non-empty list.")
        out: list[dict[str, Any]] = []
        for idx, item in enumerate(segments):
            if not isinstance(item, dict):
                raise ValueError(f"segments[{idx}] must be an object.")
            s = float(item.get("start", item.get("start_sec", 0.0)))
            e = float(item.get("end", item.get("end_sec", 0.0)))
            if e <= s:
                raise ValueError(f"segments[{idx}] end must be greater than start.")
            txt = str(item.get("text", "")).strip()
            out.append({"start": max(0.0, s), "end": max(0.0, e), "text": txt})
        out.sort(key=lambda x: x["start"])
        return out

    if not subtitle or not isinstance(subtitle, str) or not subtitle.strip():
        raise ValueError("Provide either subtitle text or non-empty segments list.")
    text = subtitle.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    blocks = re.split(r"\n\s*\n", text)
    parsed: list[dict[str, Any]] = []
    for block in blocks:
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
        s = _parse_ts_sec(left.strip())
        e = _parse_ts_sec(right.strip().split(" ", 1)[0])
        body = " ".join(lines[t_idx + 1 :]).strip()
        if e > s:
            parsed.append({"start": s, "end": e, "text": body})
    if not parsed:
        raise ValueError("No valid timed cues found in subtitle input.")
    parsed.sort(key=lambda x: x["start"])
    return parsed


def _detect_language(segs: list[dict[str, Any]], language: str) -> str:
    if language in {"en", "zh"}:
        return language
    joined = " ".join(s["text"] for s in segs)
    cjk_count = len(re.findall(r"[\u4e00-\u9fff]", joined))
    latin_words = len(re.findall(r"[A-Za-z]+", joined))
    return "zh" if cjk_count >= max(1, latin_words) else "en"


def _count_units(text: str, lang: str) -> float:
    if lang == "zh":
        cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
        latin = len(re.findall(r"[A-Za-z0-9]+", text))
        return float(cjk + latin)
    return float(len(re.findall(r"[A-Za-z0-9']+", text)) + len(re.findall(r"[\u4e00-\u9fff]", text)))


def _default_target(lang: str) -> float:
    return 210.0 if lang == "zh" else 145.0


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    lo = int(pos)
    hi = min(len(ordered) - 1, lo + 1)
    frac = pos - lo
    return round(ordered[lo] * (1.0 - frac) + ordered[hi] * frac, 2)


def _color_for_rate(rate: float, target: float, dark: bool) -> str:
    if target <= 0:
        return "#475569" if dark else "#94a3b8"
    ratio = rate / target
    if ratio < 0.72:
        return "#38bdf8" if dark else "#0284c7"
    if ratio < 0.90:
        return "#34d399" if dark else "#059669"
    if ratio <= 1.15:
        return "#22c55e" if dark else "#16a34a"
    if ratio <= 1.35:
        return "#f59e0b" if dark else "#d97706"
    return "#f87171" if dark else "#dc2626"


def analyze_speech_cadence(
    subtitle: str | None = None,
    segments: list[dict[str, Any]] | None = None,
    window_sec: float = 15.0,
    language: str = "auto",
    target_rate: float | None = None,
) -> dict[str, Any]:
    """Compute per-window WPM/CPM speaking rates and pause density."""
    win_len = float(window_sec)
    if win_len < 1.0:
        raise ValueError("window_sec must be >= 1.0.")
    segs = _load_segments(subtitle, segments)
    lang = _detect_language(segs, language)
    unit_name = "CPM" if lang == "zh" else "WPM"
    target = float(target_rate) if target_rate is not None else _default_target(lang)

    total_end = max(s["end"] for s in segs)
    num_windows = max(1, int(math.ceil(total_end / win_len)))
    windows: list[dict[str, Any]] = []

    for w_idx in range(num_windows):
        w_start = w_idx * win_len
        w_end = min(total_end, w_start + win_len)
        w_dur = max(0.001, w_end - w_start)
        active_dur = 0.0
        units = 0.0
        for s in segs:
            ov_s = max(w_start, s["start"])
            ov_e = min(w_end, s["end"])
            if ov_e > ov_s:
                seg_dur = max(0.001, s["end"] - s["start"])
                frac = (ov_e - ov_s) / seg_dur
                active_dur += ov_e - ov_s
                units += _count_units(s["text"], lang) * frac
        active_clamped = min(w_dur, active_dur)
        pause_ratio = max(0.0, min(1.0, (w_dur - active_clamped) / w_dur))
        rate = (units / (w_dur / 60.0)) if w_dur > 0 else 0.0
        windows.append(
            {
                "window_index": w_idx + 1,
                "start_sec": round(w_start, 2),
                "end_sec": round(w_end, 2),
                "units": round(units, 2),
                "rate": round(rate, 2),
                "pause_density": round(pause_ratio, 4),
            }
        )

    rates = [w["rate"] for w in windows]
    mean_rate = sum(rates) / len(rates)
    variance = sum((r - mean_rate) ** 2 for r in rates) / len(rates)
    mean_pause = sum(w["pause_density"] for w in windows) / len(windows)
    return {
        "language": lang,
        "unit": unit_name,
        "target_rate": target,
        "window_sec": win_len,
        "total_duration_sec": round(total_end, 2),
        "window_count": len(windows),
        "mean_rate": round(mean_rate, 2),
        "median_rate": _percentile(rates, 0.5),
        "std_rate": round(math.sqrt(variance), 2),
        "mean_pause_density": round(mean_pause, 4),
        "windows": windows,
    }


def render_pacing_heatmap_svg(
    subtitle: str | None = None,
    segments: list[dict[str, Any]] | None = None,
    window_sec: float = 15.0,
    language: str = "auto",
    title: str = "Speech Cadence & Pause Heatmap",
    theme: str = "light",
    width: int = 760,
    height: int = 280,
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG speech cadence and pause heatmap."""
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'.")
    analysis = analyze_speech_cadence(subtitle=subtitle, segments=segments, window_sec=window_sec, language=language)
    dark = theme == "dark"
    bg = "#0f172a" if dark else "#ffffff"
    fg = "#f1f5f9" if dark else "#0f172a"
    muted = "#94a3b8" if dark else "#64748b"
    grid = "#1e293b" if dark else "#e2e8f0"
    line_col = "#38bdf8" if dark else "#0284c7"

    w = max(360, int(width))
    h = max(200, int(height))
    pad_l, pad_r, pad_t = 52, 24, 52
    plot_w = w - pad_l - pad_r
    heat_y, heat_h = pad_t + 8, 28
    curve_y, curve_h = heat_y + heat_h + 24, h - (heat_y + heat_h + 72)
    pause_y, pause_h = curve_y + curve_h + 14, 18

    windows = analysis["windows"]
    n = len(windows)
    cell_w = plot_w / float(n)
    target = analysis["target_rate"]
    max_rate = max(target * 1.45, max(win["rate"] for win in windows) * 1.1, 10.0)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(title)}">',
        f'  <rect width="{w}" height="{h}" rx="12" fill="{bg}" />',
        f'  <text x="{pad_l}" y="28" fill="{fg}" font-family="system-ui, sans-serif" font-size="16" font-weight="600">{escape(title)}</text>',
        f'  <text x="{w - pad_r}" y="28" text-anchor="end" fill="{muted}" font-family="system-ui, sans-serif" font-size="12">Mean {analysis["mean_rate"]} {analysis["unit"]} | Target {int(target)} {analysis["unit"]}</text>',
    ]

    for i, win in enumerate(windows):
        x = pad_l + i * cell_w
        fill = _color_for_rate(win["rate"], target, dark)
        parts.append(
            f'  <rect x="{x:.1f}" y="{heat_y}" width="{max(1.0, cell_w - 2):.1f}" height="{heat_h}" rx="3" fill="{fill}">'
            f'<title>Win {win["window_index"]} ({win["start_sec"]}s): {win["rate"]} {analysis["unit"]}, pause {round(win["pause_density"] * 100)}%</title></rect>'
        )

    tgt_y = curve_y + curve_h - (target / max_rate) * curve_h
    parts.append(f'  <line x1="{pad_l}" y1="{curve_y + curve_h}" x2="{w - pad_r}" y2="{curve_y + curve_h}" stroke="{grid}" stroke-width="1" />')
    parts.append(f'  <line x1="{pad_l}" y1="{tgt_y:.1f}" x2="{w - pad_r}" y2="{tgt_y:.1f}" stroke="{muted}" stroke-dasharray="4 4" stroke-width="1" />')
    parts.append(f'  <text x="{pad_l - 6}" y="{tgt_y + 4:.1f}" text-anchor="end" fill="{muted}" font-family="system-ui, sans-serif" font-size="10">{int(target)}</text>')

    pts = []
    for i, win in enumerate(windows):
        cx = pad_l + (i + 0.5) * cell_w
        cy = curve_y + curve_h - (win["rate"] / max_rate) * curve_h
        pts.append(f"{cx:.1f},{cy:.1f}")
    if len(pts) == 1:
        x0, y0 = pts[0].split(",")
        parts.append(f'  <circle cx="{x0}" cy="{y0}" r="4" fill="{line_col}" />')
    else:
        parts.append(f'  <polyline fill="none" stroke="{line_col}" stroke-width="2.5" stroke-linejoin="round" points="{" ".join(pts)}" />')

    for i, win in enumerate(windows):
        x = pad_l + i * cell_w
        bar_h = max(2.0, win["pause_density"] * pause_h)
        parts.append(
            f'  <rect x="{x:.1f}" y="{pause_y + pause_h - bar_h:.1f}" width="{max(1.0, cell_w - 2):.1f}" height="{bar_h:.1f}" rx="2" fill="{muted}" opacity="0.65" />'
        )
    parts.append(f'  <text x="{pad_l - 6}" y="{pause_y + 13}" text-anchor="end" fill="{muted}" font-family="system-ui, sans-serif" font-size="10">Pause</text>')
    parts.append("</svg>")
    svg_text = "\n".join(parts) + "\n"
    return {
        "unit": analysis["unit"],
        "window_count": analysis["window_count"],
        "mean_rate": analysis["mean_rate"],
        "svg": svg_text,
    }


def find_pacing_outliers(
    subtitle: str | None = None,
    segments: list[dict[str, Any]] | None = None,
    window_sec: float = 15.0,
    language: str = "auto",
    tolerance_ratio: float = 0.25,
) -> dict[str, Any]:
    """Flag windows significantly faster or slower than the target rate."""
    tol = max(0.05, float(tolerance_ratio))
    analysis = analyze_speech_cadence(subtitle=subtitle, segments=segments, window_sec=window_sec, language=language)
    target = analysis["target_rate"]
    low_lim = target * (1.0 - tol)
    high_lim = target * (1.0 + tol)
    rushed: list[dict[str, Any]] = []
    dragging: list[dict[str, Any]] = []
    for win in analysis["windows"]:
        if win["rate"] > high_lim:
            rushed.append(win)
        elif win["rate"] < low_lim:
            dragging.append(win)
    return {
        "unit": analysis["unit"],
        "target_rate": target,
        "bounds": [round(low_lim, 2), round(high_lim, 2)],
        "rushed_count": len(rushed),
        "dragging_count": len(dragging),
        "rushed_windows": rushed,
        "dragging_windows": dragging,
    }


def summarize_cadence_profile(
    subtitle: str | None = None,
    segments: list[dict[str, Any]] | None = None,
    window_sec: float = 15.0,
    language: str = "auto",
) -> dict[str, Any]:
    """Classify overall speaking tempo and report key distribution quantiles."""
    analysis = analyze_speech_cadence(subtitle=subtitle, segments=segments, window_sec=window_sec, language=language)
    rates = [w["rate"] for w in analysis["windows"]]
    ratio = analysis["mean_rate"] / max(1.0, analysis["target_rate"])
    if ratio < 0.78:
        tempo = "calm"
    elif ratio <= 1.12:
        tempo = "balanced"
    elif ratio <= 1.32:
        tempo = "brisk"
    else:
        tempo = "rushed"
    return {
        "language": analysis["language"],
        "unit": analysis["unit"],
        "tempo_class": tempo,
        "mean_rate": analysis["mean_rate"],
        "p10_rate": _percentile(rates, 0.1),
        "median_rate": _percentile(rates, 0.5),
        "p90_rate": _percentile(rates, 0.9),
        "std_rate": analysis["std_rate"],
        "mean_pause_density": analysis["mean_pause_density"],
        "window_count": analysis["window_count"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "analyze_speech_cadence":
        return analyze_speech_cadence(**args)
    if name == "render_pacing_heatmap_svg":
        return render_pacing_heatmap_svg(**args)
    if name == "find_pacing_outliers":
        return find_pacing_outliers(**args)
    if name == "summarize_cadence_profile":
        return summarize_cadence_profile(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Speech Cadence & Pause Heatmap SVG Lab CLI")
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
