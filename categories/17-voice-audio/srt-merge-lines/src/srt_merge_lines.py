"""Pure-Python SRT/WebVTT fragmented cue consolidator honoring CPS, duration, and speaker bounds."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-srt-merge-lines"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "merge_short_cues",
        "description": "Merge overly short, fragmented SRT/WebVTT cues belonging to the same sentence while respecting duration, character, CPS, gap, and speaker bounds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "max_gap_ms": {"type": "integer", "default": 450},
                "max_duration_ms": {"type": "integer", "default": 5500},
                "max_chars": {"type": "integer", "default": 72},
                "max_cps": {"type": "number", "default": 22.0},
                "min_merge_trigger_ms": {"type": "integer", "default": 2200},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "detect_fragmented_cues",
        "description": "Audit SRT/WebVTT subtitles for rapid-fire short cues and mid-sentence splits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "short_cue_ms": {"type": "integer", "default": 1200},
                "short_chars": {"type": "integer", "default": 16},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "compare_consolidation_stats",
        "description": "Compare cue counts, average duration, and peak CPS before and after cue consolidation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "max_gap_ms": {"type": "integer", "default": 450},
                "max_duration_ms": {"type": "integer", "default": 5500},
                "max_chars": {"type": "integer", "default": 72},
                "max_cps": {"type": "number", "default": 22.0},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "smooth_cue_pauses",
        "description": "Extend trailing edges across micro-gaps under a threshold without merging subtitle text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "max_gap_ms": {"type": "integer", "default": 200},
                "keep_gap_ms": {"type": "integer", "default": 40},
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
        body = re.sub(r"\s+", " ", " ".join(lines[t_idx + 1 :])).strip()
        cues.append({"start_ms": start_ms, "end_ms": end_ms, "text": body})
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


def _extract_speaker(text: str) -> str:
    m_br = re.match(r"^\[([A-Za-z0-9\u4e00-\u9fff .'\-]{1,20})\]\s+", text)
    if m_br:
        return m_br.group(1).strip().lower()
    m_col = re.match(r"^([A-Za-z0-9\u4e00-\u9fff .'\-]{1,20})[:：]\s+", text)
    if m_col:
        return m_col.group(1).strip().lower()
    return ""


def _strip_leading_speaker(text: str) -> str:
    text = re.sub(r"^\[[A-Za-z0-9\u4e00-\u9fff .'\-]{1,20}\]\s+", "", text)
    return re.sub(r"^[A-Za-z0-9\u4e00-\u9fff .'\-]{1,20}[:：]\s+", "", text)


def _join_texts(left: str, right: str) -> str:
    if not left:
        return right
    if not right:
        return left
    if re.search(r"[\u4e00-\u9fff，。；：！？]$", left) and re.match(r"^[\u4e00-\u9fff]", right):
        return left + right
    if re.match(r"^[,.;:!?，。；：！？]", right):
        return left + right
    return f"{left} {right}"


def _calc_cps(text: str, start_ms: int, end_ms: int) -> float:
    dur_sec = max(0.001, (end_ms - start_ms) / 1000.0)
    chars = len(re.sub(r"\s+", "", text))
    return chars / dur_sec


def _ends_sentence(text: str) -> bool:
    return text.rstrip().endswith((".", "!", "?", "。", "！", "？"))


def detect_fragmented_cues(
    subtitle: str,
    short_cue_ms: int = 1200,
    short_chars: int = 16,
) -> dict[str, Any]:
    """Identify rapid-fire short cues and mid-sentence breaks."""
    is_vtt, cues = _parse_cues(subtitle)
    flagged: list[dict[str, Any]] = []
    for idx, cue in enumerate(cues, start=1):
        dur = cue["end_ms"] - cue["start_ms"]
        char_len = len(re.sub(r"\s+", "", cue["text"]))
        reasons: list[str] = []
        if dur < int(short_cue_ms):
            reasons.append("short_duration")
        if char_len < int(short_chars):
            reasons.append("short_text")
        if idx < len(cues) and not _ends_sentence(cue["text"]):
            reasons.append("mid_sentence_split")
        if len(reasons) >= 2:
            flagged.append({"index": idx, "duration_ms": dur, "chars": char_len, "reasons": reasons, "text": cue["text"]})
    return {
        "format": "vtt" if is_vtt else "srt",
        "cue_count": len(cues),
        "fragmented_count": len(flagged),
        "fragmentation_ratio": round(len(flagged) / len(cues), 4) if cues else 0.0,
        "items": flagged,
    }


def merge_short_cues(
    subtitle: str,
    max_gap_ms: int = 450,
    max_duration_ms: int = 5500,
    max_chars: int = 72,
    max_cps: float = 22.0,
    min_merge_trigger_ms: int = 2200,
) -> dict[str, Any]:
    """Consolidate fragmented same-sentence cues within readability bounds."""
    is_vtt, raw = _parse_cues(subtitle)
    if not raw:
        return {
            "format": "vtt" if is_vtt else "srt",
            "original_count": 0,
            "merged_count": 0,
            "reduction_count": 0,
            "content": "WEBVTT\n" if is_vtt else "",
        }

    merged: list[dict[str, Any]] = [dict(raw[0])]
    for curr in raw[1:]:
        prev = merged[-1]
        gap = curr["start_ms"] - prev["end_ms"]
        prev_dur = prev["end_ms"] - prev["start_ms"]
        curr_dur = curr["end_ms"] - curr["start_ms"]
        prev_sp = _extract_speaker(prev["text"])
        curr_sp = _extract_speaker(curr["text"])

        speaker_conflict = bool(prev_sp and curr_sp and prev_sp != curr_sp) or (not prev_sp and bool(curr_sp))
        same_speaker = bool(prev_sp and curr_sp and prev_sp == curr_sp)
        right_body = _strip_leading_speaker(curr["text"]) if same_speaker else curr["text"]
        combined_text = _join_texts(prev["text"], right_body)
        combined_dur = curr["end_ms"] - prev["start_ms"]
        combined_cps = _calc_cps(combined_text, prev["start_ms"], curr["end_ms"])

        should_try = (prev_dur < min_merge_trigger_ms or curr_dur < min_merge_trigger_ms or not _ends_sentence(prev["text"]))
        can_merge = (
            should_try
            and not speaker_conflict
            and not _ends_sentence(prev["text"])
            and gap <= int(max_gap_ms)
            and combined_dur <= int(max_duration_ms)
            and len(combined_text) <= int(max_chars)
            and combined_cps <= float(max_cps)
        )
        if can_merge:
            prev["end_ms"] = curr["end_ms"]
            prev["text"] = combined_text
        else:
            merged.append(dict(curr))

    return {
        "format": "vtt" if is_vtt else "srt",
        "original_count": len(raw),
        "merged_count": len(merged),
        "reduction_count": len(raw) - len(merged),
        "content": _render_cues(merged, is_vtt),
    }


def _track_stats(cues: list[dict[str, Any]]) -> dict[str, float]:
    if not cues:
        return {"cue_count": 0, "mean_duration_ms": 0.0, "max_cps": 0.0}
    durs = [c["end_ms"] - c["start_ms"] for c in cues]
    cpss = [_calc_cps(c["text"], c["start_ms"], c["end_ms"]) for c in cues]
    return {
        "cue_count": len(cues),
        "mean_duration_ms": round(sum(durs) / len(durs), 1),
        "max_cps": round(max(cpss), 2),
    }


def compare_consolidation_stats(
    subtitle: str,
    max_gap_ms: int = 450,
    max_duration_ms: int = 5500,
    max_chars: int = 72,
    max_cps: float = 22.0,
) -> dict[str, Any]:
    """Compare readability metrics before and after cue consolidation."""
    _, before_cues = _parse_cues(subtitle)
    res = merge_short_cues(
        subtitle,
        max_gap_ms=max_gap_ms,
        max_duration_ms=max_duration_ms,
        max_chars=max_chars,
        max_cps=max_cps,
    )
    _, after_cues = _parse_cues(res["content"])
    return {
        "before": _track_stats(before_cues),
        "after": _track_stats(after_cues),
        "reduction_count": res["reduction_count"],
    }


def smooth_cue_pauses(
    subtitle: str,
    max_gap_ms: int = 200,
    keep_gap_ms: int = 40,
) -> dict[str, Any]:
    """Extend cue end times across tiny pauses without merging text."""
    is_vtt, cues = _parse_cues(subtitle)
    smoothed = 0
    max_g = max(0, int(max_gap_ms))
    keep_g = max(0, int(keep_gap_ms))
    for i in range(1, len(cues)):
        gap = cues[i]["start_ms"] - cues[i - 1]["end_ms"]
        if keep_g < gap <= max_g:
            cues[i - 1]["end_ms"] = cues[i]["start_ms"] - keep_g
            smoothed += 1
    return {
        "format": "vtt" if is_vtt else "srt",
        "cue_count": len(cues),
        "smoothed_count": smoothed,
        "content": _render_cues(cues, is_vtt),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "merge_short_cues":
        return merge_short_cues(**args)
    if name == "detect_fragmented_cues":
        return detect_fragmented_cues(**args)
    if name == "compare_consolidation_stats":
        return compare_consolidation_stats(**args)
    if name == "smooth_cue_pauses":
        return smooth_cue_pauses(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Over-Fragmented Subtitle Cue Consolidator CLI")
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
