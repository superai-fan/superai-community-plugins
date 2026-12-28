"""Multi-Part Subtitle Splitter & Offset Joiner using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-srt-merge-split"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "split_subtitles_by_duration",
        "description": "Split SRT/VTT subtitles into parts not exceeding max_part_sec with optional timestamp rebase.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "max_part_sec": {"type": "number", "default": 300.0},
                "rebase_to_zero": {"type": "boolean", "default": True},
                "output_format": {"type": "string", "enum": ["srt", "vtt"], "default": "srt"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "split_subtitles_at_markers",
        "description": "Split SRT/VTT subtitles at explicit boundary timestamps (seconds).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "markers_sec": {"type": "array", "items": {"type": "number"}},
                "rebase_to_zero": {"type": "boolean", "default": True},
                "output_format": {"type": "string", "enum": ["srt", "vtt"], "default": "srt"},
            },
            "required": ["content", "markers_sec"],
        },
    },
    {
        "name": "merge_subtitle_parts",
        "description": "Merge multiple SRT/VTT parts with cumulative duration offsets and sequential re-indexing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "parts": {
                    "type": "array",
                    "description": "List of {content, duration_sec?} dicts.",
                    "items": {"type": "object"},
                },
                "gap_ms": {"type": "integer", "default": 0},
                "output_format": {"type": "string", "enum": ["srt", "vtt"], "default": "srt"},
            },
            "required": ["parts"],
        },
    },
    {
        "name": "shift_subtitle_timestamps",
        "description": "Shift every cue in an SRT/VTT subtitle file by offset_ms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "offset_ms": {"type": "integer"},
                "drop_negative": {"type": "boolean", "default": False},
                "output_format": {"type": "string", "enum": ["srt", "vtt"], "default": "srt"},
            },
            "required": ["content", "offset_ms"],
        },
    },
]


def _ts_to_ms(raw: str) -> int:
    parts = raw.strip().replace(",", ".").split(":")
    if len(parts) == 3:
        h, m, s = int(parts[0]), int(parts[1]), float(parts[2])
    elif len(parts) == 2:
        h, m, s = 0, int(parts[0]), float(parts[1])
    else:
        raise ValueError(f"Invalid subtitle timestamp: {raw}")
    return int(round((h * 3600.0 + m * 60.0 + s) * 1000.0))


def _ms_to_srt(ms: int) -> str:
    safe = max(0, int(round(ms)))
    h, rem = divmod(safe, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, millis = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{millis:03d}"


def _ms_to_vtt(ms: int) -> str:
    return _ms_to_srt(ms).replace(",", ".")


def _parse_cues(content: str) -> list[dict[str, Any]]:
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Subtitle content must be a non-empty string.")
    normalized = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n\s*\n+", normalized.strip())
    ts_pat = r"^(?P<s>\d{1,2}:\d{2}(?::\d{2})?[.,]\d{1,3})\s*-->\s*(?P<e>\d{1,2}:\d{2}(?::\d{2})?[.,]\d{1,3})(?:\s+.*)?$"
    cues: list[dict[str, Any]] = []
    for block in blocks:
        lines = [ln.rstrip() for ln in block.splitlines()]
        if not lines or lines[0].strip().startswith(("WEBVTT", "NOTE", "STYLE")):
            continue
        hit = None
        ts_idx = -1
        for i, ln in enumerate(lines[:3]):
            m = re.match(ts_pat, ln.strip())
            if m:
                hit = m
                ts_idx = i
                break
        if hit is None:
            continue
        text = "\n".join(ln.strip() for ln in lines[ts_idx + 1 :] if ln.strip()).strip()
        if not text:
            continue
        cues.append({"start_ms": _ts_to_ms(hit.group("s")), "end_ms": _ts_to_ms(hit.group("e")), "text": text})
    if not cues:
        raise ValueError("No valid SRT/VTT cues found.")
    return cues


def _format_cues(cues: list[dict[str, Any]], output_format: str) -> str:
    if output_format == "srt":
        if not cues:
            return ""
        return "\n\n".join(
            f"{idx}\n{_ms_to_srt(c['start_ms'])} --> {_ms_to_srt(c['end_ms'])}\n{c['text']}"
            for idx, c in enumerate(cues, start=1)
        ) + "\n"
    if output_format == "vtt":
        rows = ["WEBVTT"]
        rows.extend(f"{_ms_to_vtt(c['start_ms'])} --> {_ms_to_vtt(c['end_ms'])}\n{c['text']}" for c in cues)
        return "\n\n".join(rows) + "\n"
    raise ValueError(f"Unsupported output_format: {output_format}")


def _package_part(
    part_index: int,
    cues: list[dict[str, Any]],
    origin_ms: int,
    rebase_to_zero: bool,
    output_format: str,
) -> dict[str, Any]:
    shift = origin_ms if rebase_to_zero else 0
    rebased = [
        {
            "start_ms": max(0, c["start_ms"] - shift),
            "end_ms": max(1, c["end_ms"] - shift),
            "text": c["text"],
        }
        for c in cues
    ]
    return {
        "part": part_index,
        "cue_count": len(rebased),
        "origin_ms": origin_ms,
        "start_ms": rebased[0]["start_ms"] if rebased else 0,
        "end_ms": rebased[-1]["end_ms"] if rebased else 0,
        "content": _format_cues(rebased, output_format),
    }


def split_subtitles_by_duration(
    content: str,
    max_part_sec: float = 300.0,
    rebase_to_zero: bool = True,
    output_format: str = "srt",
) -> dict[str, Any]:
    """Split SRT/VTT cues into sequential chunks each fitting within max_part_sec."""
    if max_part_sec <= 0.0:
        raise ValueError("max_part_sec must be positive.")
    cues = _parse_cues(content)
    max_ms = int(round(max_part_sec * 1000.0))

    parts: list[dict[str, Any]] = []
    bucket: list[dict[str, Any]] = []
    part_origin = cues[0]["start_ms"]

    for cue in cues:
        if bucket and (cue["end_ms"] - part_origin) > max_ms:
            parts.append(_package_part(len(parts) + 1, bucket, part_origin, rebase_to_zero, output_format))
            bucket = [cue]
            part_origin = cue["start_ms"]
        else:
            bucket.append(cue)
    if bucket:
        parts.append(_package_part(len(parts) + 1, bucket, part_origin, rebase_to_zero, output_format))

    return {
        "part_count": len(parts),
        "total_cues": len(cues),
        "output_format": output_format,
        "parts": parts,
    }


def split_subtitles_at_markers(
    content: str,
    markers_sec: list[float],
    rebase_to_zero: bool = True,
    output_format: str = "srt",
) -> dict[str, Any]:
    """Split SRT/VTT subtitles at explicit timestamp boundaries (seconds)."""
    cues = _parse_cues(content)
    cuts_ms = sorted({int(round(float(m) * 1000.0)) for m in markers_sec if float(m) > 0.0})
    bounds = [0] + cuts_ms + [max(c["end_ms"] for c in cues) + 1]

    parts: list[dict[str, Any]] = []
    for idx in range(len(bounds) - 1):
        lo, hi = bounds[idx], bounds[idx + 1]
        bucket = [c for c in cues if lo <= c["start_ms"] < hi]
        if not bucket:
            continue
        parts.append(_package_part(len(parts) + 1, bucket, lo, rebase_to_zero, output_format))

    return {
        "part_count": len(parts),
        "total_cues": sum(p["cue_count"] for p in parts),
        "output_format": output_format,
        "parts": parts,
    }


def merge_subtitle_parts(
    parts: list[dict[str, Any]],
    gap_ms: int = 0,
    output_format: str = "srt",
) -> dict[str, Any]:
    """Merge multiple SRT/VTT subtitle reels with cumulative time offsets."""
    if not parts:
        raise ValueError("parts must be a non-empty list.")
    merged: list[dict[str, Any]] = []
    cursor_ms = 0
    offsets: list[int] = []

    for part in parts:
        cues = _parse_cues(str(part["content"]))
        offsets.append(cursor_ms)
        for c in cues:
            merged.append(
                {
                    "start_ms": c["start_ms"] + cursor_ms,
                    "end_ms": c["end_ms"] + cursor_ms,
                    "text": c["text"],
                }
            )
        if part.get("duration_sec") is not None:
            part_dur_ms = int(round(float(part["duration_sec"]) * 1000.0))
        else:
            part_dur_ms = max(c["end_ms"] for c in cues)
        cursor_ms += max(0, part_dur_ms) + max(0, int(gap_ms))

    return {
        "part_count": len(parts),
        "cue_count": len(merged),
        "applied_offsets_ms": offsets,
        "total_duration_ms": merged[-1]["end_ms"] if merged else 0,
        "output_format": output_format,
        "content": _format_cues(merged, output_format),
    }


def shift_subtitle_timestamps(
    content: str,
    offset_ms: int,
    drop_negative: bool = False,
    output_format: str = "srt",
) -> dict[str, Any]:
    """Shift all cues in an SRT/VTT track by offset_ms milliseconds."""
    cues = _parse_cues(content)
    shifted: list[dict[str, Any]] = []
    dropped = 0
    for c in cues:
        ns = c["start_ms"] + int(offset_ms)
        ne = c["end_ms"] + int(offset_ms)
        if ne <= 0 and drop_negative:
            dropped += 1
            continue
        ns = max(0, ns)
        ne = max(ns + 100, ne)
        shifted.append({"start_ms": ns, "end_ms": ne, "text": c["text"]})

    return {
        "cue_count": len(shifted),
        "dropped_count": dropped,
        "offset_ms": int(offset_ms),
        "output_format": output_format,
        "content": _format_cues(shifted, output_format),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for srt-merge-split."""
    args = arguments or {}
    if name == "split_subtitles_by_duration":
        return split_subtitles_by_duration(**args)
    if name == "split_subtitles_at_markers":
        return split_subtitles_at_markers(**args)
    if name == "merge_subtitle_parts":
        return merge_subtitle_parts(**args)
    if name == "shift_subtitle_timestamps":
        return shift_subtitle_timestamps(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Part Subtitle Splitter & Offset Joiner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
