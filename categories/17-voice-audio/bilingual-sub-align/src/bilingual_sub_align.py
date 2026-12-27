"""Bilingual Subtitle Aligner & Timing Sync using only Python 3.12 stdlib."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-bilingual-sub-align"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "align_subtitles",
        "description": "Align primary and secondary SRT/VTT tracks using dynamic programming (1-1, 1-2, 2-1).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "primary": {"type": "string", "description": "Primary SRT or WebVTT content."},
                "secondary": {"type": "string", "description": "Secondary SRT or WebVTT content."},
                "skip_penalty": {"type": "number", "default": 1.35},
                "merge_penalty": {"type": "number", "default": 0.25},
                "max_time_distance_ms": {"type": "number", "default": 4000.0},
            },
            "required": ["primary", "secondary"],
        },
    },
    {
        "name": "rescale_subtitles",
        "description": "Rescale subtitle timestamps using linear drift t' = a*t + b or anchor points.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "scale": {"type": "number", "default": 1.0},
                "offset_ms": {"type": "number", "default": 0.0},
                "anchors": {
                    "type": "array",
                    "description": "Optional list of {source_ms, target_ms} pairs for least-squares fit.",
                    "items": {"type": "object"},
                },
                "output_format": {"type": "string", "enum": ["srt", "vtt"], "default": "srt"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "merge_bilingual_subtitles",
        "description": "Align dual-track subtitles and export merged SRT, VTT, or ASS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "primary": {"type": "string"},
                "secondary": {"type": "string"},
                "output_format": {"type": "string", "enum": ["srt", "vtt", "ass"], "default": "srt"},
                "primary_on_top": {"type": "boolean", "default": True},
                "title": {"type": "string", "default": "Bilingual Subtitles"},
            },
            "required": ["primary", "secondary"],
        },
    },
    {
        "name": "audit_subtitles",
        "description": "Audit SRT/VTT subtitles for overlaps, narrow gaps, abnormal duration, CPS, and line limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "min_gap_ms": {"type": "integer", "default": 40},
                "min_duration_ms": {"type": "integer", "default": 600},
                "max_duration_ms": {"type": "integer", "default": 7000},
                "max_cps": {"type": "number", "default": 20.0},
                "max_lines": {"type": "integer", "default": 2},
                "max_line_chars": {"type": "integer", "default": 42},
            },
            "required": ["content"],
        },
    },
]


def _ts_to_ms(raw: str) -> int:
    cleaned = raw.strip().replace(",", ".")
    parts = cleaned.split(":")
    if len(parts) == 3:
        hours, mins, secs = int(parts[0]), int(parts[1]), float(parts[2])
    elif len(parts) == 2:
        hours, mins, secs = 0, int(parts[0]), float(parts[1])
    else:
        raise ValueError(f"Invalid subtitle timestamp: {raw}")
    return int(round((hours * 3600.0 + mins * 60.0 + secs) * 1000.0))


def _ms_to_srt(ms: int) -> str:
    safe = max(0, int(round(ms)))
    hours, rem = divmod(safe, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def _ms_to_vtt(ms: int) -> str:
    return _ms_to_srt(ms).replace(",", ".")


def _ms_to_ass(ms: int) -> str:
    safe = max(0, int(round(ms)))
    hours, rem = divmod(safe, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    centis = millis // 10
    return f"{hours}:{mins:02d}:{secs:02d}.{centis:02d}"


def _clean_cue_text(lines: list[str]) -> str:
    cleaned = [re.sub(r"<[^>]+>", "", ln).strip() for ln in lines if ln.strip()]
    return "\n".join(cleaned).strip()


def parse_subtitles(content: str) -> list[dict[str, Any]]:
    """Parse SRT or WebVTT subtitle content into a normalized list of cues."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Subtitle content must be a non-empty string.")
    normalized = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n\s*\n+", normalized.strip())
    ts_re = (
        r"^(?P<start>\d{1,2}:\d{2}(?::\d{2})?[.,]\d{1,3})\s*-->\s*"
        r"(?P<end>\d{1,2}:\d{2}(?::\d{2})?[.,]\d{1,3})(?:\s+.*)?$"
    )
    cues: list[dict[str, Any]] = []
    for block in blocks:
        lines = [ln.rstrip() for ln in block.splitlines()]
        if not lines:
            continue
        first = lines[0].strip()
        if first.startswith("WEBVTT") or first.startswith("NOTE") or first.startswith("STYLE"):
            continue
        ts_idx = -1
        ts_match = None
        for idx, line in enumerate(lines[:3]):
            hit = re.match(ts_re, line.strip())
            if hit:
                ts_idx = idx
                ts_match = hit
                break
        if ts_match is None:
            continue
        start_ms = _ts_to_ms(ts_match.group("start"))
        end_ms = _ts_to_ms(ts_match.group("end"))
        text = _clean_cue_text(lines[ts_idx + 1 :])
        if not text:
            continue
        cues.append(
            {
                "index": len(cues) + 1,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "text": text,
            }
        )
    if not cues:
        raise ValueError("No valid SRT/VTT cues found in input.")
    return cues


def _merge_cues(cues: list[dict[str, Any]]) -> dict[str, Any]:
    start_ms = min(c["start_ms"] for c in cues)
    end_ms = max(c["end_ms"] for c in cues)
    joined_lines: list[str] = []
    for c in cues:
        joined_lines.append(c["text"].replace("\n", " ").strip())
    is_cjk = bool(re.search(r"[\u4e00-\u9fff]", "".join(joined_lines)))
    sep = "" if is_cjk else " "
    return {"start_ms": start_ms, "end_ms": end_ms, "text": sep.join(joined_lines).strip()}


def _pair_cost(
    a_cue: dict[str, Any],
    b_cue: dict[str, Any],
    max_time_distance_ms: float,
) -> float:
    a_start, a_end = a_cue["start_ms"], max(a_cue["start_ms"] + 1, a_cue["end_ms"])
    b_start, b_end = b_cue["start_ms"], max(b_cue["start_ms"] + 1, b_cue["end_ms"])
    overlap = max(0, min(a_end, b_end) - max(a_start, b_start))
    union = max(1, max(a_end, b_end) - min(a_start, b_start))
    iou = overlap / union

    a_mid = (a_start + a_end) / 2.0
    b_mid = (b_start + b_end) / 2.0
    mid_dist = abs(a_mid - b_mid) / max(1.0, max_time_distance_ms)

    a_dur = a_end - a_start
    b_dur = b_end - b_start
    dur_ratio = abs(math.log(max(a_dur, 1.0) / max(b_dur, 1.0)))

    return (1.0 - iou) + 0.65 * mid_dist + 0.2 * dur_ratio


def align_subtitles(
    primary: str,
    secondary: str,
    skip_penalty: float = 1.35,
    merge_penalty: float = 0.25,
    max_time_distance_ms: float = 4000.0,
) -> dict[str, Any]:
    """Align two subtitle tracks with dynamic programming supporting 1-1, 1-2, and 2-1 merges."""
    p_cues = parse_subtitles(primary)
    s_cues = parse_subtitles(secondary)
    n, m = len(p_cues), len(s_cues)
    inf = 1e18

    dp = [[inf] * (m + 1) for _ in range(n + 1)]
    back: list[list[tuple[int, int, str] | None]] = [[None] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0.0

    for i in range(n + 1):
        for j in range(m + 1):
            cur = dp[i][j]
            if cur >= inf:
                continue
            if i < n and cur + skip_penalty < dp[i + 1][j]:
                dp[i + 1][j] = cur + skip_penalty
                back[i + 1][j] = (i, j, "skip_p")
            if j < m and cur + skip_penalty < dp[i][j + 1]:
                dp[i][j + 1] = cur + skip_penalty
                back[i][j + 1] = (i, j, "skip_s")
            if i < n and j < m:
                cost_11 = cur + _pair_cost(p_cues[i], s_cues[j], max_time_distance_ms)
                if cost_11 < dp[i + 1][j + 1]:
                    dp[i + 1][j + 1] = cost_11
                    back[i + 1][j + 1] = (i, j, "1-1")
            if i + 1 < n and j < m:
                merged_p = _merge_cues([p_cues[i], p_cues[i + 1]])
                cost_21 = cur + merge_penalty + _pair_cost(merged_p, s_cues[j], max_time_distance_ms)
                if cost_21 < dp[i + 2][j + 1]:
                    dp[i + 2][j + 1] = cost_21
                    back[i + 2][j + 1] = (i, j, "2-1")
            if i < n and j + 1 < m:
                merged_s = _merge_cues([s_cues[j], s_cues[j + 1]])
                cost_12 = cur + merge_penalty + _pair_cost(p_cues[i], merged_s, max_time_distance_ms)
                if cost_12 < dp[i + 1][j + 2]:
                    dp[i + 1][j + 2] = cost_12
                    back[i + 1][j + 2] = (i, j, "1-2")

    steps: list[tuple[int, int, str]] = []
    ci, cj = n, m
    while ci > 0 or cj > 0:
        entry = back[ci][cj]
        if entry is None:
            break
        pi, pj, op = entry
        steps.append((pi, pj, op))
        ci, cj = pi, pj
    steps.reverse()

    aligned: list[dict[str, Any]] = []
    counts = {"1-1": 0, "1-2": 0, "2-1": 0, "skip_p": 0, "skip_s": 0}
    for pi, pj, op in steps:
        counts[op] += 1
        if op == "1-1":
            p_m, s_m = p_cues[pi], s_cues[pj]
            aligned.append(
                {
                    "op": op,
                    "start_ms": p_m["start_ms"],
                    "end_ms": max(p_m["end_ms"], s_m["end_ms"] if abs(s_m["end_ms"] - p_m["end_ms"]) < 600 else p_m["end_ms"]),
                    "primary_text": p_m["text"],
                    "secondary_text": s_m["text"],
                }
            )
        elif op == "2-1":
            p_m = _merge_cues([p_cues[pi], p_cues[pi + 1]])
            s_m = s_cues[pj]
            aligned.append(
                {
                    "op": op,
                    "start_ms": p_m["start_ms"],
                    "end_ms": p_m["end_ms"],
                    "primary_text": p_m["text"],
                    "secondary_text": s_m["text"],
                }
            )
        elif op == "1-2":
            p_m = p_cues[pi]
            s_m = _merge_cues([s_cues[pj], s_cues[pj + 1]])
            aligned.append(
                {
                    "op": op,
                    "start_ms": p_m["start_ms"],
                    "end_ms": p_m["end_ms"],
                    "primary_text": p_m["text"],
                    "secondary_text": s_m["text"],
                }
            )
        elif op == "skip_p":
            p_m = p_cues[pi]
            aligned.append(
                {
                    "op": op,
                    "start_ms": p_m["start_ms"],
                    "end_ms": p_m["end_ms"],
                    "primary_text": p_m["text"],
                    "secondary_text": "",
                }
            )
        else:
            s_m = s_cues[pj]
            aligned.append(
                {
                    "op": op,
                    "start_ms": s_m["start_ms"],
                    "end_ms": s_m["end_ms"],
                    "primary_text": "",
                    "secondary_text": s_m["text"],
                }
            )

    avg_cost = dp[n][m] / max(1, len(aligned))
    return {
        "aligned_cues": aligned,
        "alignment_cost": round(dp[n][m], 4),
        "avg_cost_per_cue": round(avg_cost, 4),
        "primary_count": n,
        "secondary_count": m,
        "op_counts": counts,
    }


def _fit_linear_drift(anchors: list[dict[str, Any]]) -> tuple[float, float]:
    if len(anchors) < 2:
        raise ValueError("At least 2 anchor points are required to fit linear drift.")
    xs = [float(a["source_ms"]) for a in anchors]
    ys = [float(a["target_ms"]) for a in anchors]
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    denom = sum((x - mean_x) ** 2 for x in xs)
    if denom == 0.0:
        raise ValueError("Anchor source_ms values must not all be identical.")
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denom
    intercept = mean_y - slope * mean_x
    return slope, intercept


def format_srt(cues: list[dict[str, Any]]) -> str:
    """Serialize cues to SubRip (.srt) format."""
    blocks = []
    for idx, cue in enumerate(cues, start=1):
        blocks.append(
            f"{idx}\n{_ms_to_srt(cue['start_ms'])} --> {_ms_to_srt(cue['end_ms'])}\n{cue['text']}"
        )
    return "\n\n".join(blocks) + "\n"


def format_vtt(cues: list[dict[str, Any]]) -> str:
    """Serialize cues to WebVTT (.vtt) format."""
    blocks = ["WEBVTT"]
    for cue in cues:
        blocks.append(f"{_ms_to_vtt(cue['start_ms'])} --> {_ms_to_vtt(cue['end_ms'])}\n{cue['text']}")
    return "\n\n".join(blocks) + "\n"


def format_ass(
    aligned_cues: list[dict[str, Any]],
    title: str = "Bilingual Subtitles",
    primary_on_top: bool = True,
) -> str:
    """Serialize aligned bilingual cues to SubStation Alpha (.ass) format."""
    header = [
        "[Script Info]",
        f"Title: {title}",
        "ScriptType: v4.00+",
        "PlayResX: 1920",
        "PlayResY: 1080",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        "Style: Default,Noto Sans CJK SC,52,&H00FFFFFF,&H000000FF,&H00101010,&H64000000,0,0,0,0,100,100,0,0,1,2,1,2,40,40,40,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for cue in aligned_cues:
        top = cue["primary_text"] if primary_on_top else cue["secondary_text"]
        bottom = cue["secondary_text"] if primary_on_top else cue["primary_text"]
        parts = [p.replace("\n", "\\N") for p in (top, bottom) if p.strip()]
        if not parts:
            continue
        if len(parts) == 2:
            dialogue = f"{parts[0]}\\N{{\\fs40\\c&H00D8D8D8&}}{parts[1]}"
        else:
            dialogue = parts[0]
        header.append(
            f"Dialogue: 0,{_ms_to_ass(cue['start_ms'])},{_ms_to_ass(cue['end_ms'])},Default,,0,0,0,,{dialogue}"
        )
    return "\n".join(header) + "\n"


def rescale_subtitles(
    content: str,
    scale: float = 1.0,
    offset_ms: float = 0.0,
    anchors: list[dict[str, Any]] | None = None,
    output_format: str = "srt",
) -> dict[str, Any]:
    """Rescale subtitle timings using t' = a * t + b (or anchor-fitted parameters)."""
    cues = parse_subtitles(content)
    if anchors:
        slope, intercept = _fit_linear_drift(anchors)
    else:
        slope, intercept = float(scale), float(offset_ms)
    if slope <= 0.0:
        raise ValueError("Linear scale factor 'a' must be positive.")

    rescaled: list[dict[str, Any]] = []
    for cue in cues:
        new_start = max(0, int(round(slope * cue["start_ms"] + intercept)))
        new_end = max(new_start + 100, int(round(slope * cue["end_ms"] + intercept)))
        rescaled.append(
            {"index": cue["index"], "start_ms": new_start, "end_ms": new_end, "text": cue["text"]}
        )

    if output_format == "srt":
        rendered = format_srt(rescaled)
    elif output_format == "vtt":
        rendered = format_vtt(rescaled)
    else:
        raise ValueError(f"Unsupported output_format: {output_format}")

    return {
        "scale_a": round(slope, 8),
        "offset_b_ms": round(intercept, 3),
        "cue_count": len(rescaled),
        "output_format": output_format,
        "content": rendered,
    }


def merge_bilingual_subtitles(
    primary: str,
    secondary: str,
    output_format: str = "srt",
    primary_on_top: bool = True,
    title: str = "Bilingual Subtitles",
) -> dict[str, Any]:
    """Align and merge two subtitle tracks into dual-track SRT, VTT, or ASS."""
    alignment = align_subtitles(primary, secondary)
    aligned = alignment["aligned_cues"]

    if output_format == "ass":
        rendered = format_ass(aligned, title=title, primary_on_top=primary_on_top)
    elif output_format in ("srt", "vtt"):
        merged_cues: list[dict[str, Any]] = []
        for idx, cue in enumerate(aligned, start=1):
            first = cue["primary_text"] if primary_on_top else cue["secondary_text"]
            second = cue["secondary_text"] if primary_on_top else cue["primary_text"]
            lines = [ln.replace("\n", " ").strip() for ln in (first, second) if ln.strip()]
            if not lines:
                continue
            merged_cues.append(
                {
                    "index": idx,
                    "start_ms": cue["start_ms"],
                    "end_ms": cue["end_ms"],
                    "text": "\n".join(lines),
                }
            )
        rendered = format_srt(merged_cues) if output_format == "srt" else format_vtt(merged_cues)
    else:
        raise ValueError(f"Unsupported output_format: {output_format}")

    return {
        "output_format": output_format,
        "cue_count": len(aligned),
        "op_counts": alignment["op_counts"],
        "avg_cost_per_cue": alignment["avg_cost_per_cue"],
        "content": rendered,
    }


def audit_subtitles(
    content: str,
    min_gap_ms: int = 40,
    min_duration_ms: int = 600,
    max_duration_ms: int = 7000,
    max_cps: float = 20.0,
    max_lines: int = 2,
    max_line_chars: int = 42,
) -> dict[str, Any]:
    """Audit SRT/VTT cues for timing overlaps, narrow gaps, CPS, and formatting errors."""
    cues = parse_subtitles(content)
    issues: list[dict[str, Any]] = []
    prev: dict[str, Any] | None = None

    for cue in cues:
        dur = cue["end_ms"] - cue["start_ms"]
        idx = cue["index"]
        if dur <= 0:
            issues.append({"cue": idx, "severity": "error", "code": "invalid_duration", "detail": f"duration={dur}ms"})
        elif dur < min_duration_ms:
            issues.append({"cue": idx, "severity": "warning", "code": "too_short", "detail": f"duration={dur}ms"})
        elif dur > max_duration_ms:
            issues.append({"cue": idx, "severity": "warning", "code": "too_long", "detail": f"duration={dur}ms"})

        lines = cue["text"].splitlines()
        if len(lines) > max_lines:
            issues.append({"cue": idx, "severity": "warning", "code": "too_many_lines", "detail": f"lines={len(lines)}"})
        for ln in lines:
            if len(ln) > max_line_chars:
                issues.append(
                    {"cue": idx, "severity": "warning", "code": "line_too_wide", "detail": f"len={len(ln)}"}
                )
                break

        if dur > 0:
            chars = len(re.sub(r"\s+", "", cue["text"]))
            cps = chars / (dur / 1000.0)
            if cps > max_cps:
                issues.append({"cue": idx, "severity": "warning", "code": "high_cps", "detail": f"cps={round(cps, 2)}"})

        if prev is not None:
            gap = cue["start_ms"] - prev["end_ms"]
            if gap < 0:
                issues.append(
                    {"cue": idx, "severity": "error", "code": "overlap", "detail": f"overlap_ms={abs(gap)}"}
                )
            elif gap < min_gap_ms:
                issues.append(
                    {"cue": idx, "severity": "info", "code": "narrow_gap", "detail": f"gap_ms={gap}"}
                )
        prev = cue

    by_code: dict[str, int] = {}
    for item in issues:
        by_code[item["code"]] = by_code.get(item["code"], 0) + 1

    return {
        "cue_count": len(cues),
        "issue_count": len(issues),
        "error_count": sum(1 for i in issues if i["severity"] == "error"),
        "passed": not any(i["severity"] == "error" for i in issues),
        "summary_by_code": by_code,
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for bilingual-sub-align."""
    args = arguments or {}
    if name == "align_subtitles":
        return align_subtitles(**args)
    if name == "rescale_subtitles":
        return rescale_subtitles(**args)
    if name == "merge_bilingual_subtitles":
        return merge_bilingual_subtitles(**args)
    if name == "audit_subtitles":
        return audit_subtitles(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bilingual Subtitle Aligner & Timing Sync CLI")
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
