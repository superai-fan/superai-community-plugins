"""Podcast Edit Decision List (EDL) & Cut Planner using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-audio-trim-plan"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_edit_plan",
        "description": "Generate frame-accurate EDL segments from keep or remove time ranges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_duration_sec": {"type": "number"},
                "remove_ranges": {"type": "array", "items": {"type": "object"}},
                "keep_ranges": {"type": "array", "items": {"type": "object"}},
                "fps": {"type": "number", "default": 30.0},
                "title": {"type": "string", "default": "PODCAST_EDIT"},
                "source_reel": {"type": "string", "default": "MAIN"},
            },
            "required": ["total_duration_sec"],
        },
    },
    {
        "name": "ripple_shift_chapters",
        "description": "Ripple-shift chapter markers onto an edited output timeline defined by EDL segments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chapters": {"type": "array", "items": {"type": "object"}},
                "segments": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["chapters", "segments"],
        },
    },
    {
        "name": "ripple_shift_subtitles",
        "description": "Clip and ripple-shift SRT subtitle cues onto an edited output timeline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "srt_content": {"type": "string"},
                "segments": {"type": "array", "items": {"type": "object"}},
                "min_cue_ms": {"type": "integer", "default": 250},
            },
            "required": ["srt_content", "segments"],
        },
    },
    {
        "name": "audit_edl_timeline",
        "description": "Audit an EDL segment list for bounds errors, overlaps, gaps, and zero-length clips.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "segments": {"type": "array", "items": {"type": "object"}},
                "total_duration_sec": {"type": "number"},
            },
            "required": ["segments"],
        },
    },
]


def _to_ms(item: dict[str, Any], prefix: str) -> int:
    ms_key = f"{prefix}_ms"
    sec_key = f"{prefix}_sec"
    if ms_key in item:
        return int(round(float(item[ms_key])))
    if sec_key in item:
        return int(round(float(item[sec_key]) * 1000.0))
    raise ValueError(f"Range missing '{ms_key}' or '{sec_key}': {item}")


def _snap_ms(ms: int, fps: float) -> int:
    if fps <= 0:
        return max(0, ms)
    frame_ms = 1000.0 / fps
    return max(0, int(round(round(ms / frame_ms) * frame_ms)))


def _ms_to_tc(ms: int, fps: float) -> str:
    safe = max(0, int(round(ms)))
    fps_int = max(1, int(round(fps)))
    total_frames = int(round(safe * fps_int / 1000.0))
    frames = total_frames % fps_int
    total_sec = total_frames // fps_int
    hours, rem = divmod(total_sec, 3600)
    mins, secs = divmod(rem, 60)
    return f"{hours:02d}:{mins:02d}:{secs:02d}:{frames:02d}"


def _ms_to_srt(ms: int) -> str:
    safe = max(0, int(round(ms)))
    hours, rem = divmod(safe, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def _srt_to_ms(raw: str) -> int:
    h, m, s = raw.strip().replace(",", ".").split(":")
    return int(round((int(h) * 3600.0 + int(m) * 60.0 + float(s)) * 1000.0))


def _ms_to_mmss(ms: int) -> str:
    safe = max(0, int(round(ms / 1000.0)))
    h, rem = divmod(safe, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


def _merge_ranges(ranges: list[tuple[int, int]], total_ms: int) -> list[tuple[int, int]]:
    clamped: list[tuple[int, int]] = []
    for s, e in ranges:
        cs = max(0, min(total_ms, s))
        ce = max(0, min(total_ms, e))
        if ce > cs:
            clamped.append((cs, ce))
    clamped.sort()
    merged: list[tuple[int, int]] = []
    for s, e in clamped:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    return merged


def build_edit_plan(
    total_duration_sec: float,
    remove_ranges: list[dict[str, Any]] | None = None,
    keep_ranges: list[dict[str, Any]] | None = None,
    fps: float = 30.0,
    title: str = "PODCAST_EDIT",
    source_reel: str = "MAIN",
) -> dict[str, Any]:
    """Compile frame-accurate EDL segments from keep or remove time ranges."""
    if total_duration_sec <= 0.0:
        raise ValueError("total_duration_sec must be positive.")
    if remove_ranges and keep_ranges:
        raise ValueError("Provide either remove_ranges or keep_ranges, not both.")
    total_ms = int(round(total_duration_sec * 1000.0))

    if keep_ranges is not None:
        raw_keep = [(_snap_ms(_to_ms(r, "start"), fps), _snap_ms(_to_ms(r, "end"), fps)) for r in keep_ranges]
        kept = _merge_ranges(raw_keep, total_ms)
    else:
        raw_rem = [(_snap_ms(_to_ms(r, "start"), fps), _snap_ms(_to_ms(r, "end"), fps)) for r in (remove_ranges or [])]
        merged_rem = _merge_ranges(raw_rem, total_ms)
        kept = []
        cursor = 0
        for rs, re_end in merged_rem:
            if rs > cursor:
                kept.append((cursor, rs))
            cursor = max(cursor, re_end)
        if cursor < total_ms:
            kept.append((cursor, total_ms))

    segments: list[dict[str, Any]] = []
    edl_lines = [f"TITLE: {title}", "FCM: NON-DROP FRAME", ""]
    dest_cursor = 0
    for idx, (src_s, src_e) in enumerate(kept, start=1):
        dur = src_e - src_s
        dest_s = dest_cursor
        dest_e = dest_cursor + dur
        dest_cursor = dest_e
        segments.append(
            {
                "index": idx,
                "source_start_ms": src_s,
                "source_end_ms": src_e,
                "dest_start_ms": dest_s,
                "dest_end_ms": dest_e,
                "duration_ms": dur,
            }
        )
        edl_lines.append(
            f"{idx:03d}  {source_reel:<8s} A     C        "
            f"{_ms_to_tc(src_s, fps)} {_ms_to_tc(src_e, fps)} "
            f"{_ms_to_tc(dest_s, fps)} {_ms_to_tc(dest_e, fps)}"
        )

    removed_ms = total_ms - dest_cursor
    return {
        "title": title,
        "fps": float(fps),
        "source_duration_sec": round(total_ms / 1000.0, 3),
        "output_duration_sec": round(dest_cursor / 1000.0, 3),
        "removed_duration_sec": round(removed_ms / 1000.0, 3),
        "cut_ratio_pct": round(removed_ms / total_ms * 100.0, 2),
        "segment_count": len(segments),
        "segments": segments,
        "edl_text": "\n".join(edl_lines) + "\n",
    }


def _map_source_to_dest(src_ms: int, segments: list[dict[str, Any]]) -> tuple[int, bool]:
    for seg in segments:
        if seg["source_start_ms"] <= src_ms < seg["source_end_ms"]:
            return seg["dest_start_ms"] + (src_ms - seg["source_start_ms"]), True
    # If inside a cut region, snap forward to the next kept segment start.
    for seg in segments:
        if seg["source_start_ms"] > src_ms:
            return seg["dest_start_ms"], False
    if segments:
        return segments[-1]["dest_end_ms"], False
    return 0, False


def ripple_shift_chapters(
    chapters: list[dict[str, Any]],
    segments: list[dict[str, Any]],
) -> dict[str, Any]:
    """Remap source chapter timestamps onto the ripple-shifted output timeline."""
    if not segments:
        raise ValueError("segments must be a non-empty list.")
    ordered = sorted(segments, key=lambda s: s["source_start_ms"])
    remapped: list[dict[str, Any]] = []
    snapped_count = 0

    for ch in chapters:
        src_ms = _to_ms(ch, "start")
        dest_ms, inside_keep = _map_source_to_dest(src_ms, ordered)
        if not inside_keep:
            snapped_count += 1
        remapped.append(
            {
                "title": str(ch.get("title", "Chapter")).strip(),
                "source_start_ms": src_ms,
                "dest_start_ms": dest_ms,
                "timestamp": _ms_to_mmss(dest_ms),
                "snapped_from_cut": not inside_keep,
            }
        )
    remapped.sort(key=lambda c: c["dest_start_ms"])
    return {
        "chapter_count": len(remapped),
        "snapped_count": snapped_count,
        "chapters": remapped,
    }


def ripple_shift_subtitles(
    srt_content: str,
    segments: list[dict[str, Any]],
    min_cue_ms: int = 250,
) -> dict[str, Any]:
    """Clip and ripple-shift SRT subtitle cues onto an edited output timeline."""
    if not srt_content.strip():
        raise ValueError("srt_content must be non-empty.")
    if not segments:
        raise ValueError("segments must be a non-empty list.")
    blocks = re.split(r"\n\s*\n+", srt_content.lstrip("\ufeff").replace("\r\n", "\n").strip())
    ts_pat = r"^(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})$"
    ordered = sorted(segments, key=lambda s: s["source_start_ms"])
    out_cues: list[dict[str, Any]] = []
    dropped = 0

    for block in blocks:
        lines = block.splitlines()
        if len(lines) < 3:
            continue
        hit = re.match(ts_pat, lines[1].strip())
        if not hit:
            continue
        c_start = _srt_to_ms(hit.group(1))
        c_end = _srt_to_ms(hit.group(2))
        text = "\n".join(lines[2:]).strip()
        placed = False
        for seg in ordered:
            ov_s = max(c_start, seg["source_start_ms"])
            ov_e = min(c_end, seg["source_end_ms"])
            if ov_e - ov_s >= min_cue_ms:
                dest_s = seg["dest_start_ms"] + (ov_s - seg["source_start_ms"])
                dest_e = seg["dest_start_ms"] + (ov_e - seg["source_start_ms"])
                out_cues.append({"start_ms": dest_s, "end_ms": dest_e, "text": text})
                placed = True
        if not placed:
            dropped += 1

    out_cues.sort(key=lambda c: c["start_ms"])
    rendered = "\n\n".join(
        f"{idx}\n{_ms_to_srt(c['start_ms'])} --> {_ms_to_srt(c['end_ms'])}\n{c['text']}"
        for idx, c in enumerate(out_cues, start=1)
    )
    return {
        "cue_count": len(out_cues),
        "dropped_count": dropped,
        "srt": (rendered + "\n") if rendered else "",
    }


def audit_edl_timeline(
    segments: list[dict[str, Any]],
    total_duration_sec: float | None = None,
) -> dict[str, Any]:
    """Validate EDL segment durations, source bounds, and gapless destination continuity."""
    issues: list[dict[str, Any]] = []
    if not segments:
        issues.append({"segment": 0, "severity": "error", "code": "empty_edl", "detail": "No segments present."})
    limit_ms = int(round(total_duration_sec * 1000.0)) if total_duration_sec is not None else None

    expected_dest = 0
    for idx, seg in enumerate(segments, start=1):
        ss, se = int(seg["source_start_ms"]), int(seg["source_end_ms"])
        ds, de = int(seg["dest_start_ms"]), int(seg["dest_end_ms"])
        if se <= ss or de <= ds:
            issues.append({"segment": idx, "severity": "error", "code": "non_positive_duration", "detail": f"{ss}->{se}"})
        if (se - ss) != (de - ds):
            issues.append({"segment": idx, "severity": "warning", "code": "speed_mismatch", "detail": f"src={se - ss} dst={de - ds}"})
        if ss < 0 or (limit_ms is not None and se > limit_ms):
            issues.append({"segment": idx, "severity": "error", "code": "out_of_bounds", "detail": f"{ss}..{se}"})
        if ds > expected_dest:
            issues.append({"segment": idx, "severity": "warning", "code": "dest_gap", "detail": f"gap={ds - expected_dest}ms"})
        elif ds < expected_dest:
            issues.append({"segment": idx, "severity": "error", "code": "dest_overlap", "detail": f"overlap={expected_dest - ds}ms"})
        expected_dest = max(expected_dest, de)

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "segment_count": len(segments),
        "error_count": err_count,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "passed": err_count == 0,
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for audio-trim-plan."""
    args = arguments or {}
    if name == "build_edit_plan":
        return build_edit_plan(**args)
    if name == "ripple_shift_chapters":
        return ripple_shift_chapters(**args)
    if name == "ripple_shift_subtitles":
        return ripple_shift_subtitles(**args)
    if name == "audit_edl_timeline":
        return audit_edl_timeline(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Podcast Edit Decision List & Cut Planner CLI")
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
