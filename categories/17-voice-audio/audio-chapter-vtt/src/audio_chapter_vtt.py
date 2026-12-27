"""Pure-Python WebVTT chapter track compiler, parser, overlap/gap linter, and normalizer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-audio-chapter-vtt"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compile_chapters_vtt",
        "description": "Compile a JSON list of audio chapters into a valid WEBVTT chapter track.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chapters": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "title": {"type": "string"},
                            "start": {"type": ["string", "number"]},
                            "end": {"type": ["string", "number"]},
                        },
                        "required": ["title", "start"],
                    },
                },
                "total_duration": {"type": ["string", "number"]},
                "include_cue_ids": {"type": "boolean", "default": True},
                "default_last_duration_sec": {"type": "number", "default": 60.0},
            },
            "required": ["chapters"],
        },
    },
    {
        "name": "parse_chapters_vtt",
        "description": "Parse a WEBVTT chapter track into structured JSON chapter entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vtt_content": {"type": "string"},
            },
            "required": ["vtt_content"],
        },
    },
    {
        "name": "lint_chapter_track",
        "description": "Validate a WEBVTT chapter track for monotonic ordering, bounds, overlaps, gaps, and title hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vtt_content": {"type": "string"},
                "total_duration": {"type": ["string", "number"]},
                "max_gap_ms": {"type": "integer", "default": 1000},
                "min_chapter_ms": {"type": "integer", "default": 3000},
            },
            "required": ["vtt_content"],
        },
    },
    {
        "name": "normalize_chapter_timeline",
        "description": "Sort chapters chronologically, heal overlaps and gaps into contiguous cues, and emit repaired WEBVTT.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chapters": {"type": "array", "items": {"type": "object"}},
                "total_duration": {"type": ["string", "number"]},
                "include_cue_ids": {"type": "boolean", "default": True},
            },
            "required": ["chapters"],
        },
    },
]


def _parse_time_to_ms(value: str | int | float) -> int:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(round(float(value) * 1000.0))
    if not isinstance(value, str):
        raise ValueError(f"Unsupported timestamp value: {value!r}")
    text = value.strip()
    if not text:
        raise ValueError("Empty timestamp string.")
    if re.match(r"^\d+(?:\.\d+)?$", text):
        return int(round(float(text) * 1000.0))
    m_hms = re.match(r"^(\d+):(\d{1,2}):(\d{1,2})(?:[.,](\d{1,3}))?$", text)
    if m_hms:
        hours = int(m_hms.group(1))
        minutes = int(m_hms.group(2))
        seconds = int(m_hms.group(3))
        frac = m_hms.group(4) or "0"
        millis = int(frac.ljust(3, "0"))
        if minutes >= 60 or seconds >= 60:
            raise ValueError(f"Invalid minutes/seconds in timestamp: {value}")
        return ((hours * 3600) + (minutes * 60) + seconds) * 1000 + millis
    m_ms = re.match(r"^(\d+):(\d{1,2})(?:[.,](\d{1,3}))?$", text)
    if m_ms:
        minutes = int(m_ms.group(1))
        seconds = int(m_ms.group(2))
        frac = m_ms.group(3) or "0"
        millis = int(frac.ljust(3, "0"))
        if seconds >= 60:
            raise ValueError(f"Invalid seconds in timestamp: {value}")
        return ((minutes * 60) + seconds) * 1000 + millis
    raise ValueError(f"Unrecognized timestamp format: {value}")


def _format_vtt_ms(ms: int) -> str:
    safe = max(0, int(round(ms)))
    hours, rem = divmod(safe, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


def _clean_title(raw: str) -> str:
    text = re.sub(r"\s+", " ", str(raw or "")).strip()
    return text.replace("-->", "->")


def _extract_start_end(entry: dict[str, Any], index: int) -> tuple[int, int | None]:
    if not isinstance(entry, dict):
        raise ValueError(f"chapters[{index}] must be an object.")
    if "start_ms" in entry and entry["start_ms"] is not None:
        start_ms = int(round(float(entry["start_ms"])))
    elif "start" in entry and entry["start"] is not None:
        start_ms = _parse_time_to_ms(entry["start"])
    elif "start_time" in entry and entry["start_time"] is not None:
        start_ms = _parse_time_to_ms(entry["start_time"])
    else:
        raise ValueError(f"chapters[{index}] missing start timestamp.")

    end_ms: int | None = None
    if "end_ms" in entry and entry["end_ms"] is not None:
        end_ms = int(round(float(entry["end_ms"])))
    elif "end" in entry and entry["end"] is not None:
        end_ms = _parse_time_to_ms(entry["end"])
    elif "end_time" in entry and entry["end_time"] is not None:
        end_ms = _parse_time_to_ms(entry["end_time"])
    return start_ms, end_ms


def _render_vtt(cues: list[dict[str, Any]], include_cue_ids: bool) -> str:
    blocks = ["WEBVTT"]
    for idx, cue in enumerate(cues, start=1):
        lines: list[str] = []
        if include_cue_ids:
            cue_id = str(cue.get("id") or f"chapter-{idx}").strip()
            lines.append(cue_id)
        lines.append(f"{_format_vtt_ms(cue['start_ms'])} --> {_format_vtt_ms(cue['end_ms'])}")
        lines.append(cue["title"])
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"


def compile_chapters_vtt(
    chapters: list[dict[str, Any]],
    total_duration: str | int | float | None = None,
    include_cue_ids: bool = True,
    default_last_duration_sec: float = 60.0,
) -> dict[str, Any]:
    """Compile JSON chapter definitions into a standard WEBVTT chapter track."""
    if not isinstance(chapters, list) or not chapters:
        raise ValueError("chapters must be a non-empty list.")
    total_ms = _parse_time_to_ms(total_duration) if total_duration is not None else None
    parsed: list[dict[str, Any]] = []
    for idx, entry in enumerate(chapters):
        start_ms, end_ms = _extract_start_end(entry, idx)
        title = _clean_title(entry.get("title", ""))
        if not title:
            raise ValueError(f"chapters[{idx}] has an empty title.")
        parsed.append(
            {
                "id": str(entry.get("id") or f"chapter-{idx + 1}"),
                "title": title,
                "start_ms": start_ms,
                "end_ms": end_ms,
            }
        )

    final_cues: list[dict[str, Any]] = []
    for idx, cue in enumerate(parsed):
        s_ms = cue["start_ms"]
        e_ms = cue["end_ms"]
        if e_ms is None:
            if idx + 1 < len(parsed):
                e_ms = parsed[idx + 1]["start_ms"]
            elif total_ms is not None:
                e_ms = total_ms
            else:
                e_ms = s_ms + int(round(max(1.0, float(default_last_duration_sec)) * 1000.0))
        final_cues.append(
            {
                "id": cue["id"],
                "title": cue["title"],
                "start_ms": s_ms,
                "end_ms": e_ms,
                "duration_ms": e_ms - s_ms,
                "start_vtt": _format_vtt_ms(s_ms),
                "end_vtt": _format_vtt_ms(e_ms),
            }
        )

    return {
        "chapter_count": len(final_cues),
        "total_duration_ms": total_ms if total_ms is not None else max(c["end_ms"] for c in final_cues),
        "vtt_content": _render_vtt(final_cues, include_cue_ids=include_cue_ids),
        "chapters": final_cues,
    }


def parse_chapters_vtt(vtt_content: str) -> dict[str, Any]:
    """Parse a WEBVTT chapter track into structured JSON chapter records."""
    if not isinstance(vtt_content, str) or not vtt_content.strip():
        raise ValueError("vtt_content must be a non-empty string.")
    normalized = vtt_content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if not lines[0].strip().startswith("WEBVTT"):
        raise ValueError("Missing WEBVTT header on the first line.")

    blocks: list[list[str]] = []
    current: list[str] = []
    for line in lines[1:]:
        if not line.strip():
            if current:
                blocks.append(current)
                current = []
        else:
            current.append(line.strip())
    if current:
        blocks.append(current)

    chapters: list[dict[str, Any]] = []
    for block in blocks:
        if block[0].startswith(("NOTE", "STYLE", "REGION")):
            continue
        cue_id = ""
        timing_idx = 0
        if "-->" not in block[0]:
            if len(block) >= 2 and "-->" in block[1]:
                cue_id = block[0]
                timing_idx = 1
            else:
                raise ValueError(f"Invalid WEBVTT cue block: {block[0]}")
        timing_line = block[timing_idx]
        left_raw, right_raw = timing_line.split("-->", 1)
        start_str = left_raw.strip()
        end_str = right_raw.strip().split(" ", 1)[0]
        start_ms = _parse_time_to_ms(start_str)
        end_ms = _parse_time_to_ms(end_str)
        title = " ".join(block[timing_idx + 1 :]).strip()
        chapters.append(
            {
                "id": cue_id or f"chapter-{len(chapters) + 1}",
                "title": title,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "duration_ms": end_ms - start_ms,
                "start_vtt": _format_vtt_ms(start_ms),
                "end_vtt": _format_vtt_ms(end_ms),
            }
        )

    return {
        "chapter_count": len(chapters),
        "chapters": chapters,
    }


def lint_chapter_track(
    vtt_content: str,
    total_duration: str | int | float | None = None,
    max_gap_ms: int = 1000,
    min_chapter_ms: int = 3000,
) -> dict[str, Any]:
    """Audit a WEBVTT chapter track for ordering, bounds, overlaps, gaps, and titles."""
    parsed = parse_chapters_vtt(vtt_content)
    chapters = parsed["chapters"]
    total_ms = _parse_time_to_ms(total_duration) if total_duration is not None else None
    issues: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    if not chapters:
        issues.append({"index": 0, "severity": "error", "code": "empty_track", "detail": "No chapter cues found."})

    prev_start = -1
    prev_end = -1
    for idx, ch in enumerate(chapters, start=1):
        s_ms = ch["start_ms"]
        e_ms = ch["end_ms"]
        title = ch["title"]

        if e_ms <= s_ms:
            issues.append({"index": idx, "severity": "error", "code": "non_positive_duration", "detail": f"{s_ms}..{e_ms}ms"})
        elif (e_ms - s_ms) < min_chapter_ms:
            issues.append({"index": idx, "severity": "warning", "code": "short_chapter", "detail": f"duration={e_ms - s_ms}ms"})

        if prev_start >= 0 and s_ms < prev_start:
            issues.append({"index": idx, "severity": "error", "code": "non_monotonic_start", "detail": f"{s_ms}ms < prev {prev_start}ms"})
        if prev_end >= 0:
            if s_ms < prev_end:
                issues.append({"index": idx, "severity": "error", "code": "chapter_overlap", "detail": f"overlap={prev_end - s_ms}ms"})
            elif s_ms - prev_end > max_gap_ms:
                issues.append({"index": idx, "severity": "warning", "code": "chapter_gap", "detail": f"gap={s_ms - prev_end}ms"})

        if total_ms is not None and e_ms > total_ms:
            issues.append({"index": idx, "severity": "error", "code": "out_of_bounds", "detail": f"{e_ms}ms > total {total_ms}ms"})

        if not title:
            issues.append({"index": idx, "severity": "error", "code": "blank_title", "detail": "Chapter title is empty."})
        else:
            key = title.lower()
            if key in seen_titles:
                issues.append({"index": idx, "severity": "warning", "code": "duplicate_title", "detail": title})
            seen_titles.add(key)

        prev_start = s_ms
        prev_end = max(prev_end, e_ms)

    err_count = sum(1 for i in issues if i["severity"] == "error")
    warn_count = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "chapter_count": len(chapters),
        "error_count": err_count,
        "warning_count": warn_count,
        "passed": err_count == 0,
        "issues": issues,
    }


def normalize_chapter_timeline(
    chapters: list[dict[str, Any]],
    total_duration: str | int | float | None = None,
    include_cue_ids: bool = True,
) -> dict[str, Any]:
    """Sort chapters and heal overlaps/gaps into contiguous non-overlapping WEBVTT cues."""
    if not isinstance(chapters, list) or not chapters:
        raise ValueError("chapters must be a non-empty list.")
    total_ms = _parse_time_to_ms(total_duration) if total_duration is not None else None
    raw_items: list[dict[str, Any]] = []
    for idx, entry in enumerate(chapters):
        start_ms, end_ms = _extract_start_end(entry, idx)
        title = _clean_title(entry.get("title", "")) or f"Chapter {idx + 1}"
        raw_items.append(
            {
                "id": str(entry.get("id") or f"chapter-{idx + 1}"),
                "title": title,
                "start_ms": max(0, start_ms),
                "end_ms": end_ms,
            }
        )
    raw_items.sort(key=lambda item: item["start_ms"])
    if total_ms is not None:
        raw_items = [item for item in raw_items if item["start_ms"] < total_ms]
    if not raw_items:
        raise ValueError("No chapters remain inside total_duration.")

    repaired: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_items):
        s_ms = item["start_ms"]
        if idx + 1 < len(raw_items):
            e_ms = raw_items[idx + 1]["start_ms"]
        elif total_ms is not None:
            e_ms = total_ms
        elif item["end_ms"] is not None and item["end_ms"] > s_ms:
            e_ms = item["end_ms"]
        else:
            e_ms = s_ms + 60_000
        if e_ms <= s_ms:
            continue
        repaired.append(
            {
                "id": f"chapter-{len(repaired) + 1}",
                "title": item["title"],
                "start_ms": s_ms,
                "end_ms": e_ms,
                "duration_ms": e_ms - s_ms,
                "start_vtt": _format_vtt_ms(s_ms),
                "end_vtt": _format_vtt_ms(e_ms),
            }
        )

    return {
        "chapter_count": len(repaired),
        "vtt_content": _render_vtt(repaired, include_cue_ids=include_cue_ids),
        "chapters": repaired,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "compile_chapters_vtt":
        return compile_chapters_vtt(**args)
    if name == "parse_chapters_vtt":
        return parse_chapters_vtt(**args)
    if name == "lint_chapter_track":
        return lint_chapter_track(**args)
    if name == "normalize_chapter_timeline":
        return normalize_chapter_timeline(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WebVTT Chapter Track & Overlap Linter CLI")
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
