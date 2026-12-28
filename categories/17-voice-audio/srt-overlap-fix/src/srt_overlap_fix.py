"""Pure-Python SRT/WebVTT subtitle overlap repair, micro-gap snapping, and diff auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-srt-overlap-fix"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "fix_subtitle_timings",
        "description": "Repair overlapping SRT/WebVTT cues, enforce minimum cue duration, and snap micro-gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "strategy": {"type": "string", "enum": ["trim_previous", "midpoint", "push_next"], "default": "trim_previous"},
                "min_gap_ms": {"type": "integer", "default": 40},
                "snap_gap_threshold_ms": {"type": "integer", "default": 120},
                "min_duration_ms": {"type": "integer", "default": 500},
                "sort_cues": {"type": "boolean", "default": True},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "audit_subtitle_overlaps",
        "description": "Detect overlaps, non-monotonic starts, micro-gaps, and short or inverted cues without modifying input.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "micro_gap_ms": {"type": "integer", "default": 120},
                "min_duration_ms": {"type": "integer", "default": 500},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "snap_micro_gaps",
        "description": "Snap tiny gaps below a millisecond threshold between consecutive SRT/WebVTT cues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "threshold_ms": {"type": "integer", "default": 150},
                "target_gap_ms": {"type": "integer", "default": 0},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "diff_subtitle_timings",
        "description": "Compare original and repaired SRT/WebVTT tracks cue-by-cue with millisecond shifts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "original_subtitle": {"type": "string"},
                "fixed_subtitle": {"type": "string"},
            },
            "required": ["original_subtitle", "fixed_subtitle"],
        },
    },
]


def _parse_ts_ms(ts: str) -> int:
    m = re.match(r"^(\d{1,2}):(\d{2}):(\d{2})[.,](\d{1,3})$", ts.strip())
    if not m:
        raise ValueError(f"Invalid timestamp: {ts}")
    h, mn, sec, frac = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4).ljust(3, "0"))
    return ((h * 3600) + (mn * 60) + sec) * 1000 + frac


def _fmt_ts_ms(ms: int, is_vtt: bool) -> str:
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
        left, right = lines[t_idx].split("-->", 1)
        start_ms = _parse_ts_ms(left.strip())
        end_ms = _parse_ts_ms(right.strip().split(" ", 1)[0])
        body = "\n".join(lines[t_idx + 1 :])
        cues.append(
            {
                "index": len(cues) + 1,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "text": body,
            }
        )
    return is_vtt, cues


def _render_cues(cues: list[dict[str, Any]], is_vtt: bool) -> str:
    blocks: list[str] = ["WEBVTT"] if is_vtt else []
    for idx, cue in enumerate(cues, start=1):
        timing = f"{_fmt_ts_ms(cue['start_ms'], is_vtt)} --> {_fmt_ts_ms(cue['end_ms'], is_vtt)}"
        if is_vtt:
            blocks.append(f"{timing}\n{cue['text']}")
        else:
            blocks.append(f"{idx}\n{timing}\n{cue['text']}")
    return ("\n\n".join(blocks) + "\n") if blocks else ""


def audit_subtitle_overlaps(
    subtitle: str,
    micro_gap_ms: int = 120,
    min_duration_ms: int = 500,
) -> dict[str, Any]:
    """Detect overlaps, non-monotonic starts, short/inverted cues, and micro-gaps."""
    is_vtt, cues = _parse_cues(subtitle)
    issues: list[dict[str, Any]] = []
    for i, cue in enumerate(cues):
        idx = i + 1
        dur = cue["end_ms"] - cue["start_ms"]
        if dur <= 0:
            issues.append({"index": idx, "severity": "error", "code": "non_positive_duration", "detail": f"{dur}ms"})
        elif dur < min_duration_ms:
            issues.append({"index": idx, "severity": "warning", "code": "short_duration", "detail": f"{dur}ms < {min_duration_ms}ms"})
        if i > 0:
            prev = cues[i - 1]
            if cue["start_ms"] < prev["start_ms"]:
                issues.append({"index": idx, "severity": "error", "code": "out_of_order_start", "detail": f"{cue['start_ms']} < {prev['start_ms']}"})
            gap = cue["start_ms"] - prev["end_ms"]
            if gap < 0:
                issues.append({"index": idx, "severity": "error", "code": "cue_overlap", "detail": f"overlap={-gap}ms"})
            elif 0 < gap <= micro_gap_ms:
                issues.append({"index": idx, "severity": "warning", "code": "micro_gap", "detail": f"gap={gap}ms"})

    err_count = sum(1 for item in issues if item["severity"] == "error")
    warn_count = sum(1 for item in issues if item["severity"] == "warning")
    return {
        "format": "vtt" if is_vtt else "srt",
        "cue_count": len(cues),
        "error_count": err_count,
        "warning_count": warn_count,
        "passed": err_count == 0 and warn_count == 0,
        "issues": issues,
    }


def fix_subtitle_timings(
    subtitle: str,
    strategy: str = "trim_previous",
    min_gap_ms: int = 40,
    snap_gap_threshold_ms: int = 120,
    min_duration_ms: int = 500,
    sort_cues: bool = True,
) -> dict[str, Any]:
    """Repair overlapping cues, enforce minimum cue duration, and snap micro-gaps."""
    if strategy not in {"trim_previous", "midpoint", "push_next"}:
        raise ValueError(f"Unsupported strategy: {strategy}")
    is_vtt, raw_cues = _parse_cues(subtitle)
    cues = [dict(c) for c in raw_cues]
    if sort_cues:
        cues.sort(key=lambda c: (c["start_ms"], c["end_ms"]))

    changes: list[dict[str, Any]] = []
    min_gap = max(0, int(min_gap_ms))
    min_dur = max(100, int(min_duration_ms))
    snap_thr = max(0, int(snap_gap_threshold_ms))

    for i, cue in enumerate(cues):
        if cue["end_ms"] - cue["start_ms"] < min_dur:
            old_end = cue["end_ms"]
            cue["end_ms"] = cue["start_ms"] + min_dur
            changes.append({"index": i + 1, "action": "extend_min_duration", "old_end_ms": old_end, "new_end_ms": cue["end_ms"]})

    for i in range(1, len(cues)):
        prev = cues[i - 1]
        curr = cues[i]
        gap = curr["start_ms"] - prev["end_ms"]
        if gap < min_gap:
            if strategy == "trim_previous":
                old_end = prev["end_ms"]
                target_end = max(prev["start_ms"] + 100, curr["start_ms"] - min_gap)
                prev["end_ms"] = target_end
                if prev["end_ms"] + min_gap > curr["start_ms"]:
                    curr["start_ms"] = prev["end_ms"] + min_gap
                    if curr["end_ms"] - curr["start_ms"] < 100:
                        curr["end_ms"] = curr["start_ms"] + min_dur
                changes.append({"index": i, "action": "trim_previous", "old_end_ms": old_end, "new_end_ms": prev["end_ms"]})
            elif strategy == "midpoint":
                mid = (prev["end_ms"] + curr["start_ms"]) // 2
                old_prev_end = prev["end_ms"]
                old_curr_start = curr["start_ms"]
                prev["end_ms"] = max(prev["start_ms"] + 100, mid - min_gap // 2)
                curr["start_ms"] = prev["end_ms"] + min_gap
                if curr["end_ms"] - curr["start_ms"] < 100:
                    curr["end_ms"] = curr["start_ms"] + min_dur
                changes.append(
                    {
                        "index": i + 1,
                        "action": "midpoint_split",
                        "old_prev_end_ms": old_prev_end,
                        "new_prev_end_ms": prev["end_ms"],
                        "old_curr_start_ms": old_curr_start,
                        "new_curr_start_ms": curr["start_ms"],
                    }
                )
            else:  # push_next
                shift = (prev["end_ms"] + min_gap) - curr["start_ms"]
                old_start = curr["start_ms"]
                curr["start_ms"] += shift
                curr["end_ms"] += shift
                changes.append({"index": i + 1, "action": "push_next", "old_start_ms": old_start, "new_start_ms": curr["start_ms"], "shift_ms": shift})
        elif 0 < gap <= snap_thr and gap > min_gap:
            old_end = prev["end_ms"]
            prev["end_ms"] = curr["start_ms"] - min_gap
            changes.append({"index": i, "action": "snap_micro_gap", "old_end_ms": old_end, "new_end_ms": prev["end_ms"]})

    return {
        "format": "vtt" if is_vtt else "srt",
        "strategy": strategy,
        "cue_count": len(cues),
        "change_count": len(changes),
        "changes": changes,
        "content": _render_cues(cues, is_vtt),
    }


def snap_micro_gaps(
    subtitle: str,
    threshold_ms: int = 150,
    target_gap_ms: int = 0,
) -> dict[str, Any]:
    """Close consecutive cue gaps smaller than threshold_ms to target_gap_ms."""
    is_vtt, cues = _parse_cues(subtitle)
    snapped = 0
    thr = max(0, int(threshold_ms))
    tgt = max(0, int(target_gap_ms))
    for i in range(1, len(cues)):
        prev = cues[i - 1]
        curr = cues[i]
        gap = curr["start_ms"] - prev["end_ms"]
        if tgt < gap <= thr:
            prev["end_ms"] = curr["start_ms"] - tgt
            snapped += 1
    return {
        "format": "vtt" if is_vtt else "srt",
        "cue_count": len(cues),
        "snapped_count": snapped,
        "content": _render_cues(cues, is_vtt),
    }


def diff_subtitle_timings(original_subtitle: str, fixed_subtitle: str) -> dict[str, Any]:
    """Compare cue start/end shifts between original and fixed subtitle strings."""
    _, orig = _parse_cues(original_subtitle)
    _, fixed = _parse_cues(fixed_subtitle)
    diffs: list[dict[str, Any]] = []
    for i in range(min(len(orig), len(fixed))):
        ds = fixed[i]["start_ms"] - orig[i]["start_ms"]
        de = fixed[i]["end_ms"] - orig[i]["end_ms"]
        if ds != 0 or de != 0:
            diffs.append({"index": i + 1, "start_delta_ms": ds, "end_delta_ms": de})
    return {
        "original_count": len(orig),
        "fixed_count": len(fixed),
        "changed_cue_count": len(diffs),
        "diffs": diffs,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "fix_subtitle_timings":
        return fix_subtitle_timings(**args)
    if name == "audit_subtitle_overlaps":
        return audit_subtitle_overlaps(**args)
    if name == "snap_micro_gaps":
        return snap_micro_gaps(**args)
    if name == "diff_subtitle_timings":
        return diff_subtitle_timings(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Subtitle Overlap & Micro-Gap Fixer CLI")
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
