"""Pure-Python two-point affine subtitle drift calibrator and PAL/NTSC framerate converter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-srt-shift-stretch"

_STD_FPS = {
    "23.976": 24000.0 / 1001.0,
    "24": 24.0,
    "25": 25.0,
    "29.97": 30000.0 / 1001.0,
    "30": 30.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calibrate_by_two_points",
        "description": "Solve t' = a*t + b from two reference timestamp pairs and recalibrate an entire SRT or WebVTT track.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "src_t1": {"type": ["string", "number"]},
                "dst_t1": {"type": ["string", "number"]},
                "src_t2": {"type": ["string", "number"]},
                "dst_t2": {"type": ["string", "number"]},
            },
            "required": ["subtitle", "src_t1", "dst_t1", "src_t2", "dst_t2"],
        },
    },
    {
        "name": "convert_subtitle_framerate",
        "description": "Convert SRT or WebVTT timestamps between PAL/NTSC framerates (23.976, 24, 25, 29.97, 30 fps).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "src_fps": {"type": "number"},
                "dst_fps": {"type": "number"},
                "offset_ms": {"type": "number", "default": 0.0},
            },
            "required": ["subtitle", "src_fps", "dst_fps"],
        },
    },
    {
        "name": "solve_affine_transform",
        "description": "Compute affine scale (a), offset (b_ms), and closest standard framerate conversion ratio from two anchor pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "src_t1": {"type": ["string", "number"]},
                "dst_t1": {"type": ["string", "number"]},
                "src_t2": {"type": ["string", "number"]},
                "dst_t2": {"type": ["string", "number"]},
            },
            "required": ["src_t1", "dst_t1", "src_t2", "dst_t2"],
        },
    },
    {
        "name": "shift_subtitle_offset",
        "description": "Apply a constant millisecond shift to every cue in an SRT or WebVTT file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "offset_ms": {"type": "number"},
            },
            "required": ["subtitle", "offset_ms"],
        },
    },
]


def _parse_time_ms(val: str | int | float) -> float:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val) * 1000.0
    text = str(val).strip()
    m = re.match(r"^(-?)(\d{1,2}):(\d{2}):(\d{2})[.,](\d{1,3})$", text)
    if m:
        sign = -1.0 if m.group(1) == "-" else 1.0
        h, mn, sec, frac = int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5).ljust(3, "0"))
        return sign * (((h * 3600) + (mn * 60) + sec) * 1000.0 + frac)
    m_num = re.match(r"^-?\d+(?:\.\d+)?$", text)
    if m_num:
        return float(text) * 1000.0
    raise ValueError(f"Invalid timestamp value: {val}")


def _fmt_ts_ms(ms: float, is_vtt: bool) -> str:
    safe = max(0, int(round(ms)))
    h, rem = divmod(safe, 3_600_000)
    mn, rem = divmod(rem, 60_000)
    sec, millis = divmod(rem, 1000)
    sep = "." if is_vtt else ","
    return f"{h:02d}:{mn:02d}:{sec:02d}{sep}{millis:03d}"


def _parse_cues(subtitle: str) -> tuple[bool, list[dict[str, Any]]]:
    if not isinstance(subtitle, str):
        raise ValueError("subtitle must be a string.")
    text = subtitle.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    is_vtt = text.lstrip().startswith("WEBVTT")
    blocks = re.split(r"\n\s*\n", text.strip()) if text.strip() else []
    cues: list[dict[str, Any]] = []
    for block in blocks:
        lines = block.split("\n")
        if lines[0].strip().startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            continue
        t_idx = -1
        for i, ln in enumerate(lines[:2]):
            if "-->" in ln:
                t_idx = i
                break
        if t_idx < 0:
            continue
        cue_id = lines[0].strip() if t_idx == 1 else ""
        left, right = lines[t_idx].split("-->", 1)
        start_ms = _parse_time_ms(left.strip())
        end_parts = right.strip().split(" ", 1)
        end_ms = _parse_time_ms(end_parts[0])
        settings = end_parts[1] if len(end_parts) > 1 else ""
        body_lines = lines[t_idx + 1 :]
        cues.append(
            {
                "cue_id": cue_id,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "settings": settings,
                "body_lines": body_lines,
            }
        )
    return is_vtt, cues


def _apply_affine(cues: list[dict[str, Any]], a: float, b_ms: float, is_vtt: bool) -> str:
    blocks: list[str] = ["WEBVTT"] if is_vtt else []
    for idx, cue in enumerate(cues, start=1):
        new_s = max(0.0, a * cue["start_ms"] + b_ms)
        new_e = max(new_s + 100.0, a * cue["end_ms"] + b_ms)
        timing = f"{_fmt_ts_ms(new_s, is_vtt)} --> {_fmt_ts_ms(new_e, is_vtt)}"
        if cue["settings"]:
            timing += f" {cue['settings']}"
        lines: list[str] = []
        if is_vtt:
            if cue["cue_id"]:
                lines.append(cue["cue_id"])
        else:
            lines.append(str(idx))
        lines.append(timing)
        lines.extend(cue["body_lines"])
        blocks.append("\n".join(lines))
    return ("\n\n".join(blocks) + "\n") if blocks else ""


def _closest_fps_hint(scale_a: float) -> str:
    best_label = "1:1 (no drift)"
    best_err = abs(scale_a - 1.0)
    for k_src, v_src in _STD_FPS.items():
        for k_dst, v_dst in _STD_FPS.items():
            if k_src == k_dst:
                continue
            ratio = v_src / v_dst
            err = abs(scale_a - ratio)
            if err < best_err:
                best_err = err
                best_label = f"{k_src} -> {k_dst}"
    return best_label if best_err <= 0.005 else "custom_stretch"


def solve_affine_transform(
    src_t1: str | int | float,
    dst_t1: str | int | float,
    src_t2: str | int | float,
    dst_t2: str | int | float,
) -> dict[str, Any]:
    """Solve linear calibration parameters t' = a*t + b from two anchor pairs."""
    s1 = _parse_time_ms(src_t1)
    d1 = _parse_time_ms(dst_t1)
    s2 = _parse_time_ms(src_t2)
    d2 = _parse_time_ms(dst_t2)
    if abs(s2 - s1) < 1.0:
        raise ValueError("Anchor source timestamps must be distinct.")
    a = (d2 - d1) / (s2 - s1)
    if a <= 0.0:
        raise ValueError("Solved scale factor 'a' must be positive (target anchors appear reversed).")
    b_ms = d1 - a * s1
    drift_1h_ms = (a - 1.0) * 3_600_000.0
    return {
        "scale_a": round(a, 6),
        "offset_b_ms": round(b_ms, 2),
        "drift_per_hour_ms": round(drift_1h_ms, 1),
        "closest_fps_conversion": _closest_fps_hint(a),
    }


def calibrate_by_two_points(
    subtitle: str,
    src_t1: str | int | float,
    dst_t1: str | int | float,
    src_t2: str | int | float,
    dst_t2: str | int | float,
) -> dict[str, Any]:
    """Calibrate an entire SRT or WebVTT track using two reference anchor points."""
    model = solve_affine_transform(src_t1, dst_t1, src_t2, dst_t2)
    is_vtt, cues = _parse_cues(subtitle)
    s1, d1 = _parse_time_ms(src_t1), _parse_time_ms(dst_t1)
    s2, d2 = _parse_time_ms(src_t2), _parse_time_ms(dst_t2)
    a = (d2 - d1) / (s2 - s1)
    b_ms = d1 - a * s1
    return {
        "format": "vtt" if is_vtt else "srt",
        "cue_count": len(cues),
        **model,
        "content": _apply_affine(cues, a, b_ms, is_vtt),
    }


def convert_subtitle_framerate(
    subtitle: str,
    src_fps: float,
    dst_fps: float,
    offset_ms: float = 0.0,
) -> dict[str, Any]:
    """Convert subtitle timing between source and destination framerates."""
    sf = float(src_fps)
    df = float(dst_fps)
    if sf <= 0.0 or df <= 0.0:
        raise ValueError("src_fps and dst_fps must be positive.")
    scale_a = sf / df
    is_vtt, cues = _parse_cues(subtitle)
    return {
        "format": "vtt" if is_vtt else "srt",
        "cue_count": len(cues),
        "src_fps": sf,
        "dst_fps": df,
        "scale_a": round(scale_a, 6),
        "offset_b_ms": round(float(offset_ms), 2),
        "content": _apply_affine(cues, scale_a, float(offset_ms), is_vtt),
    }


def shift_subtitle_offset(subtitle: str, offset_ms: float) -> dict[str, Any]:
    """Shift all SRT/WebVTT cue timestamps by a constant millisecond offset."""
    is_vtt, cues = _parse_cues(subtitle)
    off = float(offset_ms)
    return {
        "format": "vtt" if is_vtt else "srt",
        "cue_count": len(cues),
        "offset_ms": round(off, 2),
        "content": _apply_affine(cues, 1.0, off, is_vtt),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "calibrate_by_two_points":
        return calibrate_by_two_points(**args)
    if name == "convert_subtitle_framerate":
        return convert_subtitle_framerate(**args)
    if name == "solve_affine_transform":
        return solve_affine_transform(**args)
    if name == "shift_subtitle_offset":
        return shift_subtitle_offset(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Two-Point Subtitle Drift Linear Calib CLI")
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
