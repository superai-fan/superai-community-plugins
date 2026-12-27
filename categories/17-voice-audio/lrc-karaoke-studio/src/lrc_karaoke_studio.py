"""LRC Lyrics Sync & Karaoke Studio using only Python 3.12 stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-lrc-karaoke-studio"

META_KEYS = {"ti", "ar", "al", "au", "by", "offset", "re", "ve", "length", "la"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_lrc",
        "description": "Parse and lint standard or Enhanced-LRC lyrics for ordering, duplicate, and syllable-tag issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "track_duration_ms": {"type": "integer"},
                "apply_offset": {"type": "boolean", "default": False},
            },
            "required": ["content"],
        },
    },
    {
        "name": "rescale_lrc",
        "description": "Shift and/or speed-scale line and syllable timestamps in an LRC file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "offset_ms": {"type": "number", "default": 0.0},
                "speed": {"type": "number", "default": 1.0},
                "apply_meta_offset": {"type": "boolean", "default": True},
                "preserve_syllables": {"type": "boolean", "default": True},
            },
            "required": ["content"],
        },
    },
    {
        "name": "merge_bilingual_lrc",
        "description": "Merge primary and secondary translation LRC tracks by timestamp tolerance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "primary": {"type": "string"},
                "secondary": {"type": "string"},
                "tolerance_ms": {"type": "integer", "default": 600},
                "separator": {"type": "string", "default": " / "},
                "output_mode": {"type": "string", "enum": ["inline", "stacked"], "default": "stacked"},
            },
            "required": ["primary", "secondary"],
        },
    },
    {
        "name": "export_lrc_subtitles",
        "description": "Export LRC or Enhanced-LRC lyrics to SRT, VTT, or normalized LRC format.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "output_format": {"type": "string", "enum": ["srt", "vtt", "lrc"], "default": "srt"},
                "default_last_duration_ms": {"type": "integer", "default": 4000},
                "apply_meta_offset": {"type": "boolean", "default": True},
            },
            "required": ["content"],
        },
    },
]


def _lrc_ts_to_ms(minutes: str, seconds: str, frac: str | None) -> int:
    mins = int(minutes)
    secs = int(seconds)
    millis = 0
    if frac:
        if len(frac) == 1:
            millis = int(frac) * 100
        elif len(frac) == 2:
            millis = int(frac) * 10
        else:
            millis = int(frac[:3])
    return (mins * 60 + secs) * 1000 + millis


def _ms_to_lrc_ts(ms: int) -> str:
    safe = max(0, int(round(ms)))
    total_cs = (safe + 5) // 10
    mins, rem_cs = divmod(total_cs, 6000)
    secs, cs = divmod(rem_cs, 100)
    return f"{mins:02d}:{secs:02d}.{cs:02d}"


def _ms_to_srt_ts(ms: int) -> str:
    safe = max(0, int(round(ms)))
    hours, rem = divmod(safe, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def _ms_to_vtt_ts(ms: int) -> str:
    return _ms_to_srt_ts(ms).replace(",", ".")


def _parse_syllables(body: str) -> tuple[str, list[dict[str, Any]]]:
    tag_pat = r"<(\d{1,3}):(\d{2})(?:\.(\d{1,3}))?>"
    matches = list(re.finditer(tag_pat, body))
    if not matches:
        return body.strip(), []

    syllables: list[dict[str, Any]] = []
    plain_parts: list[str] = []
    for idx, hit in enumerate(matches):
        ts_ms = _lrc_ts_to_ms(hit.group(1), hit.group(2), hit.group(3))
        start = hit.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
        token = body[start:end]
        syllables.append({"time_ms": ts_ms, "text": token})
        plain_parts.append(token)
    prefix = body[: matches[0].start()]
    plain = (prefix + "".join(plain_parts)).strip()
    return plain, syllables


def parse_lrc(content: str, apply_offset: bool = False) -> dict[str, Any]:
    """Parse standard or Enhanced-LRC content into metadata and timestamped lyric lines."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("LRC content must be a non-empty string.")
    meta: dict[str, str] = {}
    raw_lines: list[dict[str, Any]] = []
    line_tag_pat = r"\[(\d{1,3}):(\d{2})(?:\.(\d{1,3}))?\]"
    meta_pat = r"^\s*\[([A-Za-z]+):([^\]]*)\]\s*$"

    for line_no, raw_line in enumerate(content.lstrip("\ufeff").splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        meta_hit = re.match(meta_pat, stripped)
        if meta_hit and meta_hit.group(1).lower() in META_KEYS:
            meta[meta_hit.group(1).lower()] = meta_hit.group(2).strip()
            continue

        tags = list(re.finditer(line_tag_pat, stripped))
        if not tags:
            continue
        last_end = tags[-1].end()
        body = stripped[last_end:]
        plain, syllables = _parse_syllables(body)
        for tag in tags:
            ts_ms = _lrc_ts_to_ms(tag.group(1), tag.group(2), tag.group(3))
            raw_lines.append(
                {
                    "line_no": line_no,
                    "time_ms": ts_ms,
                    "text": plain,
                    "syllables": [dict(s) for s in syllables],
                    "raw_body": body.strip(),
                }
            )

    offset_val = 0
    if "offset" in meta:
        try:
            offset_val = int(round(float(meta["offset"])))
        except ValueError:
            offset_val = 0

    if apply_offset and offset_val != 0:
        for item in raw_lines:
            item["time_ms"] = max(0, item["time_ms"] + offset_val)
            for syl in item["syllables"]:
                syl["time_ms"] = max(0, syl["time_ms"] + offset_val)

    return {
        "metadata": meta,
        "meta_offset_ms": offset_val,
        "lines": raw_lines,
        "is_enhanced": any(bool(ln["syllables"]) for ln in raw_lines),
    }


def _render_lrc_line(line: dict[str, Any], preserve_syllables: bool = True) -> str:
    prefix = f"[{_ms_to_lrc_ts(line['time_ms'])}]"
    if preserve_syllables and line["syllables"]:
        body = "".join(f"<{_ms_to_lrc_ts(s['time_ms'])}>{s['text']}" for s in line["syllables"])
        return f"{prefix}{body}"
    return f"{prefix}{line['text']}"


def _format_metadata_header(meta: dict[str, str], drop_offset: bool = False) -> list[str]:
    rows: list[str] = []
    for key, val in meta.items():
        if drop_offset and key == "offset":
            continue
        rows.append(f"[{key}:{val}]")
    return rows


def lint_lrc(
    content: str,
    track_duration_ms: int | None = None,
    apply_offset: bool = False,
) -> dict[str, Any]:
    """Audit LRC/Enhanced-LRC timing consistency and syllable-tag validity."""
    parsed = parse_lrc(content, apply_offset=apply_offset)
    lines = parsed["lines"]
    issues: list[dict[str, Any]] = []

    if not lines:
        issues.append({"line": 0, "severity": "error", "code": "no_lyric_lines", "detail": "No timestamped lines found."})

    prev_ms = -1
    seen_ts: set[int] = set()
    for idx, line in enumerate(lines):
        ts = line["time_ms"]
        lno = line["line_no"]
        if ts < prev_ms:
            issues.append(
                {"line": lno, "severity": "error", "code": "line_out_of_order", "detail": f"{ts}ms < {prev_ms}ms"}
            )
        if ts in seen_ts:
            issues.append(
                {"line": lno, "severity": "warning", "code": "duplicate_line_timestamp", "detail": f"{ts}ms"}
            )
        seen_ts.add(ts)
        if track_duration_ms is not None and ts > track_duration_ms:
            issues.append(
                {
                    "line": lno,
                    "severity": "error",
                    "code": "line_past_duration",
                    "detail": f"{ts}ms > {track_duration_ms}ms",
                }
            )
        if not line["text"]:
            issues.append({"line": lno, "severity": "info", "code": "empty_lyric_line", "detail": f"{ts}ms"})

        next_line_ms = lines[idx + 1]["time_ms"] if idx + 1 < len(lines) else track_duration_ms
        prev_syl_ms = ts - 1
        for s_idx, syl in enumerate(line["syllables"]):
            s_ms = syl["time_ms"]
            if s_ms < ts:
                issues.append(
                    {
                        "line": lno,
                        "severity": "error",
                        "code": "syllable_before_line",
                        "detail": f"syl[{s_idx}] {s_ms}ms < {ts}ms",
                    }
                )
            if s_ms < prev_syl_ms:
                issues.append(
                    {
                        "line": lno,
                        "severity": "error",
                        "code": "syllable_out_of_order",
                        "detail": f"syl[{s_idx}] {s_ms}ms < {prev_syl_ms}ms",
                    }
                )
            if next_line_ms is not None and next_line_ms > ts and s_ms > next_line_ms:
                issues.append(
                    {
                        "line": lno,
                        "severity": "warning",
                        "code": "syllable_past_next_line",
                        "detail": f"syl[{s_idx}] {s_ms}ms > {next_line_ms}ms",
                    }
                )
            if not syl["text"].strip() and s_idx < len(line["syllables"]) - 1:
                issues.append(
                    {"line": lno, "severity": "warning", "code": "empty_syllable_tag", "detail": f"syl[{s_idx}]"}
                )
            prev_syl_ms = s_ms
        prev_ms = ts

    error_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "metadata": parsed["metadata"],
        "line_count": len(lines),
        "is_enhanced": parsed["is_enhanced"],
        "syllable_count": sum(len(ln["syllables"]) for ln in lines),
        "issue_count": len(issues),
        "error_count": error_count,
        "passed": error_count == 0,
        "issues": issues,
    }


def rescale_lrc(
    content: str,
    offset_ms: float = 0.0,
    speed: float = 1.0,
    apply_meta_offset: bool = True,
    preserve_syllables: bool = True,
) -> dict[str, Any]:
    """Apply linear speed and offset rescaling to LRC line and syllable timestamps."""
    if speed <= 0.0:
        raise ValueError("speed multiplier must be positive.")
    parsed = parse_lrc(content, apply_offset=apply_meta_offset)
    meta = dict(parsed["metadata"])
    if apply_meta_offset and "offset" in meta:
        meta.pop("offset", None)

    out_lines = _format_metadata_header(meta)
    adjusted_count = 0
    for line in parsed["lines"]:
        new_line_ms = max(0, int(round(line["time_ms"] * speed + offset_ms)))
        new_syllables = [
            {
                "time_ms": max(new_line_ms, int(round(s["time_ms"] * speed + offset_ms))),
                "text": s["text"],
            }
            for s in line["syllables"]
        ]
        rendered = _render_lrc_line(
            {"time_ms": new_line_ms, "text": line["text"], "syllables": new_syllables},
            preserve_syllables=preserve_syllables,
        )
        out_lines.append(rendered)
        adjusted_count += 1

    return {
        "line_count": adjusted_count,
        "speed": float(speed),
        "offset_ms": float(offset_ms),
        "content": "\n".join(out_lines) + "\n",
    }


def merge_bilingual_lrc(
    primary: str,
    secondary: str,
    tolerance_ms: int = 600,
    separator: str = " / ",
    output_mode: str = "stacked",
) -> dict[str, Any]:
    """Merge primary and secondary translation LRC tracks by timestamp proximity."""
    if output_mode not in ("inline", "stacked"):
        raise ValueError("output_mode must be 'inline' or 'stacked'.")
    p_data = parse_lrc(primary, apply_offset=True)
    s_data = parse_lrc(secondary, apply_offset=True)
    p_lines = sorted(p_data["lines"], key=lambda x: x["time_ms"])
    s_lines = sorted(s_data["lines"], key=lambda x: x["time_ms"])

    used_sec: set[int] = set()
    out_rows = _format_metadata_header(p_data["metadata"], drop_offset=True)
    matched = 0

    for p_line in p_lines:
        best_idx = -1
        best_diff = tolerance_ms + 1
        for s_idx, s_line in enumerate(s_lines):
            if s_idx in used_sec:
                continue
            diff = abs(s_line["time_ms"] - p_line["time_ms"])
            if diff <= tolerance_ms and diff < best_diff:
                best_diff = diff
                best_idx = s_idx
        ts_str = _ms_to_lrc_ts(p_line["time_ms"])
        if best_idx >= 0:
            used_sec.add(best_idx)
            matched += 1
            sec_text = s_lines[best_idx]["text"]
            if output_mode == "inline":
                out_rows.append(f"[{ts_str}]{p_line['text']}{separator}{sec_text}")
            else:
                out_rows.append(f"[{ts_str}]{p_line['text']}")
                out_rows.append(f"[{ts_str}]{sec_text}")
        else:
            out_rows.append(f"[{ts_str}]{p_line['text']}")

    return {
        "primary_lines": len(p_lines),
        "secondary_lines": len(s_lines),
        "matched_pairs": matched,
        "output_mode": output_mode,
        "content": "\n".join(out_rows) + "\n",
    }


def export_lrc_subtitles(
    content: str,
    output_format: str = "srt",
    default_last_duration_ms: int = 4000,
    apply_meta_offset: bool = True,
) -> dict[str, Any]:
    """Convert LRC/Enhanced-LRC into SRT, VTT, or sorted normalized LRC."""
    if output_format not in ("srt", "vtt", "lrc"):
        raise ValueError(f"Unsupported output_format: {output_format}")
    parsed = parse_lrc(content, apply_offset=apply_meta_offset)
    sorted_lines = sorted(parsed["lines"], key=lambda x: x["time_ms"])

    if output_format == "lrc":
        rows = _format_metadata_header(parsed["metadata"], drop_offset=apply_meta_offset)
        rows.extend(_render_lrc_line(ln, preserve_syllables=True) for ln in sorted_lines)
        return {
            "output_format": "lrc",
            "cue_count": len(sorted_lines),
            "content": "\n".join(rows) + "\n",
        }

    # Group lines sharing the exact same timestamp into multi-line subtitle cues (supports bilingual stacked LRC).
    grouped: list[dict[str, Any]] = []
    for ln in sorted_lines:
        if not ln["text"]:
            continue
        if grouped and grouped[-1]["start_ms"] == ln["time_ms"]:
            grouped[-1]["text"] += "\n" + ln["text"]
        else:
            grouped.append({"start_ms": ln["time_ms"], "text": ln["text"]})

    cues: list[dict[str, Any]] = []
    for idx, cue in enumerate(grouped):
        if idx + 1 < len(grouped):
            end_ms = max(cue["start_ms"] + 400, grouped[idx + 1]["start_ms"])
        else:
            end_ms = cue["start_ms"] + max(500, int(default_last_duration_ms))
        cues.append({"start_ms": cue["start_ms"], "end_ms": end_ms, "text": cue["text"]})

    if output_format == "srt":
        blocks = [
            f"{idx}\n{_ms_to_srt_ts(c['start_ms'])} --> {_ms_to_srt_ts(c['end_ms'])}\n{c['text']}"
            for idx, c in enumerate(cues, start=1)
        ]
        rendered = "\n\n".join(blocks) + "\n"
    else:
        blocks = ["WEBVTT"]
        blocks.extend(
            f"{_ms_to_vtt_ts(c['start_ms'])} --> {_ms_to_vtt_ts(c['end_ms'])}\n{c['text']}"
            for c in cues
        )
        rendered = "\n\n".join(blocks) + "\n"

    return {
        "output_format": output_format,
        "cue_count": len(cues),
        "content": rendered,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for lrc-karaoke-studio."""
    args = arguments or {}
    if name == "lint_lrc":
        return lint_lrc(**args)
    if name == "rescale_lrc":
        return rescale_lrc(**args)
    if name == "merge_bilingual_lrc":
        return merge_bilingual_lrc(**args)
    if name == "export_lrc_subtitles":
        return export_lrc_subtitles(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LRC Lyrics Sync & Karaoke Studio CLI")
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
