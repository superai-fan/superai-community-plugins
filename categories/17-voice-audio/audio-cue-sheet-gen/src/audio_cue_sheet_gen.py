"""CUE Sheet & Multi-Track Chapter Compiler using only Python 3.12 stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-audio-cue-sheet-gen"

SUPPORTED_FORMATS = ("cue", "ffmetadata", "timestamps", "podlove_json")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_and_validate_cue",
        "description": "Parse and validate an audio .cue sheet (MM:SS:FF at 75fps) for ordering, duplicates, and bounds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cue_content": {"type": "string"},
                "total_duration_sec": {"type": "number"},
            },
            "required": ["cue_content"],
        },
    },
    {
        "name": "convert_chapters",
        "description": "Convert chapters between cue, ffmetadata, timestamps, and podlove_json formats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "source_format": {"type": "string", "enum": list(SUPPORTED_FORMATS)},
                "target_format": {"type": "string", "enum": list(SUPPORTED_FORMATS)},
                "title": {"type": "string", "default": "Untitled Album"},
                "performer": {"type": "string", "default": "Unknown Artist"},
                "audio_file": {"type": "string", "default": "episode.wav"},
                "file_type": {"type": "string", "default": "WAVE"},
                "total_duration_sec": {"type": "number"},
            },
            "required": ["content", "source_format", "target_format"],
        },
    },
    {
        "name": "generate_cue_sheet",
        "description": "Generate a standard .cue sheet from structured metadata and track list.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "performer": {"type": "string", "default": "Unknown Artist"},
                "audio_file": {"type": "string", "default": "episode.wav"},
                "file_type": {"type": "string", "default": "WAVE"},
                "tracks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["title", "tracks"],
        },
    },
    {
        "name": "audit_chapter_timeline",
        "description": "Audit a chapter list for overlaps, ordering errors, empty titles, and duration violations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "source_format": {"type": "string", "enum": list(SUPPORTED_FORMATS)},
                "total_duration_sec": {"type": "number"},
                "min_chapter_sec": {"type": "number", "default": 5.0},
            },
            "required": ["content", "source_format"],
        },
    },
]


def _unquote(raw: str) -> str:
    text = raw.strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return text[1:-1]
    return text


def _cue_ts_to_ms(raw: str) -> tuple[int | None, str | None]:
    hit = re.fullmatch(r"(\d{1,3}):(\d{2}):(\d{2})", raw.strip())
    if not hit:
        return None, f"Invalid CUE timestamp format: {raw}"
    mins, secs, frames = int(hit.group(1)), int(hit.group(2)), int(hit.group(3))
    if secs >= 60:
        return None, f"Seconds out of range (>=60): {raw}"
    if frames >= 75:
        return None, f"Frames out of range (>=75fps): {raw}"
    ms = int(round((mins * 60 + secs) * 1000 + frames * 1000.0 / 75.0))
    return ms, None


def _ms_to_cue_ts(ms: int) -> str:
    safe = max(0, int(round(ms)))
    total_frames = int(round(safe * 75.0 / 1000.0))
    frames = total_frames % 75
    total_sec = total_frames // 75
    mins, secs = divmod(total_sec, 60)
    return f"{mins:02d}:{secs:02d}:{frames:02d}"


def _hms_to_ms(raw: str) -> int:
    text = raw.strip()
    parts = text.split(":")
    if len(parts) == 3:
        hours, mins, secs = int(parts[0]), int(parts[1]), float(parts[2])
        return int(round((hours * 3600.0 + mins * 60.0 + secs) * 1000.0))
    if len(parts) == 2:
        mins, secs = int(parts[0]), float(parts[1])
        return int(round((mins * 60.0 + secs) * 1000.0))
    raise ValueError(f"Invalid timestamp: {raw}")


def _ms_to_hms(ms: int, include_ms: bool = False) -> str:
    safe = max(0, int(round(ms)))
    hours, rem = divmod(safe, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    if include_ms:
        return f"{hours:02d}:{mins:02d}:{secs:02d}.{millis:03d}"
    if hours > 0:
        return f"{hours:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def _escape_ffmeta(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("=", "\\=")
        .replace(";", "\\;")
        .replace("#", "\\#")
        .replace("\n", " ")
    )


def parse_and_validate_cue(
    cue_content: str,
    total_duration_sec: float | None = None,
) -> dict[str, Any]:
    """Parse and validate a .cue sheet extracting album info, tracks, and issues."""
    if not isinstance(cue_content, str) or not cue_content.strip():
        raise ValueError("cue_content must be a non-empty string.")

    disc_meta: dict[str, str] = {"title": "", "performer": "", "file": "", "file_type": ""}
    tracks: list[dict[str, Any]] = []
    issues: list[dict[str, str]] = []
    current: dict[str, Any] | None = None

    for line_no, raw_line in enumerate(cue_content.lstrip("\ufeff").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.upper().startswith("REM "):
            continue
        upper = line.upper()
        if upper.startswith("FILE "):
            hit = re.match(r'^FILE\s+(?:"([^"]+)"|(\S+))\s+(\S+)', line, flags=re.IGNORECASE)
            if hit:
                disc_meta["file"] = hit.group(1) or hit.group(2)
                disc_meta["file_type"] = hit.group(3).upper()
            continue
        if upper.startswith("TRACK "):
            hit = re.match(r"^TRACK\s+(\d+)\s+(\S+)", line, flags=re.IGNORECASE)
            if not hit:
                issues.append({"severity": "error", "code": "bad_track_header", "detail": f"line {line_no}: {line}"})
                continue
            current = {
                "number": int(hit.group(1)),
                "mode": hit.group(2).upper(),
                "title": "",
                "performer": "",
                "index_00_ms": None,
                "index_01_ms": None,
                "start_ms": None,
            }
            tracks.append(current)
            continue
        if upper.startswith("TITLE "):
            val = _unquote(line[6:])
            if current is not None:
                current["title"] = val
            else:
                disc_meta["title"] = val
            continue
        if upper.startswith("PERFORMER "):
            val = _unquote(line[10:])
            if current is not None:
                current["performer"] = val
            else:
                disc_meta["performer"] = val
            continue
        if upper.startswith("INDEX "):
            hit = re.match(r"^INDEX\s+(\d{2})\s+(\S+)", line, flags=re.IGNORECASE)
            if not hit or current is None:
                issues.append({"severity": "error", "code": "orphan_index", "detail": f"line {line_no}: {line}"})
                continue
            idx_code = hit.group(1)
            ms, err = _cue_ts_to_ms(hit.group(2))
            if err:
                issues.append({"severity": "error", "code": "invalid_cue_timestamp", "detail": f"line {line_no}: {err}"})
                continue
            if idx_code == "00":
                current["index_00_ms"] = ms
            elif idx_code == "01":
                current["index_01_ms"] = ms
                current["start_ms"] = ms

    if not tracks:
        issues.append({"severity": "error", "code": "no_tracks", "detail": "No TRACK entries found in CUE sheet."})
    if not disc_meta["file"]:
        issues.append({"severity": "warning", "code": "missing_file_directive", "detail": "Missing FILE directive."})

    seen_nums: set[int] = set()
    prev_start = -1
    for t in tracks:
        num = t["number"]
        if num in seen_nums:
            issues.append({"severity": "error", "code": "duplicate_track_number", "detail": f"track={num}"})
        seen_nums.add(num)
        if not t["title"]:
            issues.append({"severity": "warning", "code": "missing_track_title", "detail": f"track={num}"})
        if t["start_ms"] is None:
            issues.append({"severity": "error", "code": "missing_index_01", "detail": f"track={num}"})
            continue
        if t["index_00_ms"] is not None and t["index_00_ms"] > t["start_ms"]:
            issues.append({"severity": "error", "code": "pregap_after_start", "detail": f"track={num}"})
        if t["start_ms"] < prev_start:
            issues.append({"severity": "error", "code": "track_out_of_order", "detail": f"track={num}"})
        if total_duration_sec is not None and t["start_ms"] > total_duration_sec * 1000.0:
            issues.append({"severity": "error", "code": "track_past_duration", "detail": f"track={num}"})
        prev_start = t["start_ms"]

    # Fill end_ms using next track start (or total_duration_sec).
    for idx, t in enumerate(tracks):
        if t["start_ms"] is None:
            t["end_ms"] = None
        elif idx + 1 < len(tracks) and tracks[idx + 1]["start_ms"] is not None:
            t["end_ms"] = tracks[idx + 1]["start_ms"]
        elif total_duration_sec is not None:
            t["end_ms"] = int(round(total_duration_sec * 1000.0))
        else:
            t["end_ms"] = None

    error_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "disc": disc_meta,
        "track_count": len(tracks),
        "tracks": tracks,
        "error_count": error_count,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "passed": error_count == 0,
        "issues": issues,
    }


def _parse_ffmetadata(content: str) -> tuple[dict[str, str], list[dict[str, Any]]]:
    meta: dict[str, str] = {"title": "", "performer": ""}
    chapters: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for raw_line in content.lstrip("\ufeff").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        if line == "[CHAPTER]":
            current = {"timebase_num": 1, "timebase_den": 1000, "start": 0, "end": 0, "title": ""}
            chapters.append(current)
            continue
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip().lower()
        val = val.strip()
        if current is None:
            if key == "title":
                meta["title"] = val
            elif key == "artist":
                meta["performer"] = val
        elif key == "timebase" and "/" in val:
            num, den = val.split("/", 1)
            current["timebase_num"] = int(num)
            current["timebase_den"] = int(den)
        elif key == "start":
            current["start"] = int(val)
        elif key == "end":
            current["end"] = int(val)
        elif key == "title":
            current["title"] = val

    normalized: list[dict[str, Any]] = []
    for ch in chapters:
        factor = 1000.0 * ch["timebase_num"] / max(1, ch["timebase_den"])
        normalized.append(
            {
                "title": ch["title"],
                "start_ms": int(round(ch["start"] * factor)),
                "end_ms": int(round(ch["end"] * factor)) if ch["end"] > 0 else None,
                "performer": meta["performer"],
            }
        )
    return meta, normalized


def _parse_timestamps(content: str) -> list[dict[str, Any]]:
    pat = r"^\s*(?:[-*]\s*)?[\[(]?(\d{1,2}:\d{2}(?::\d{2})?(?:\.\d{1,3})?)[\])]?\s+(?:[-|]\s*)?(.+?)\s*$"
    chapters: list[dict[str, Any]] = []
    for raw_line in content.lstrip("\ufeff").splitlines():
        hit = re.match(pat, raw_line)
        if not hit:
            continue
        chapters.append(
            {
                "title": hit.group(2).strip(),
                "start_ms": _hms_to_ms(hit.group(1)),
                "end_ms": None,
                "performer": "",
            }
        )
    return chapters


def _parse_podlove_json(content: str) -> list[dict[str, Any]]:
    data = json.loads(content)
    raw_items = data.get("chapters", data) if isinstance(data, dict) else data
    if not isinstance(raw_items, list):
        raise ValueError("podlove_json must contain a list or {'chapters': [...]}.")
    chapters: list[dict[str, Any]] = []
    for item in raw_items:
        start_raw = str(item.get("start", "00:00:00"))
        chapters.append(
            {
                "title": str(item.get("title", "")).strip(),
                "start_ms": _hms_to_ms(start_raw),
                "end_ms": None,
                "performer": "",
                "href": str(item.get("href", "")).strip(),
            }
        )
    return chapters


def _load_chapters(content: str, source_format: str) -> tuple[dict[str, str], list[dict[str, Any]]]:
    if source_format == "cue":
        parsed = parse_and_validate_cue(content)
        chaps = [
            {
                "title": t["title"],
                "start_ms": t["start_ms"] if t["start_ms"] is not None else 0,
                "end_ms": t["end_ms"],
                "performer": t["performer"] or parsed["disc"]["performer"],
            }
            for t in parsed["tracks"]
        ]
        return parsed["disc"], chaps
    if source_format == "ffmetadata":
        return _parse_ffmetadata(content)
    if source_format == "timestamps":
        return {"title": "", "performer": ""}, _parse_timestamps(content)
    if source_format == "podlove_json":
        return {"title": "", "performer": ""}, _parse_podlove_json(content)
    raise ValueError(f"Unsupported source_format: {source_format}")


def generate_cue_sheet(
    title: str,
    tracks: list[dict[str, Any]],
    performer: str = "Unknown Artist",
    audio_file: str = "episode.wav",
    file_type: str = "WAVE",
) -> dict[str, Any]:
    """Generate a standard .cue sheet string from album metadata and tracks."""
    if not tracks:
        raise ValueError("tracks must be a non-empty list.")
    lines = [
        f'PERFORMER "{performer}"',
        f'TITLE "{title}"',
        f'FILE "{audio_file}" {file_type.upper()}',
    ]
    for idx, tr in enumerate(tracks, start=1):
        num = int(tr.get("number", idx))
        tr_title = str(tr.get("title", f"Track {num:02d}"))
        tr_perf = str(tr.get("performer", performer))
        start_ms = int(round(float(tr.get("start_ms", tr.get("start_sec", 0.0) * 1000.0))))
        lines.append(f"  TRACK {num:02d} AUDIO")
        lines.append(f'    TITLE "{tr_title}"')
        if tr_perf:
            lines.append(f'    PERFORMER "{tr_perf}"')
        if tr.get("pregap_ms") is not None:
            pre_ms = max(0, min(start_ms, int(tr["pregap_ms"])))
            lines.append(f"    INDEX 00 {_ms_to_cue_ts(pre_ms)}")
        lines.append(f"    INDEX 01 {_ms_to_cue_ts(start_ms)}")
    cue_text = "\n".join(lines) + "\n"
    return {"track_count": len(tracks), "cue": cue_text}


def convert_chapters(
    content: str,
    source_format: str,
    target_format: str,
    title: str = "Untitled Album",
    performer: str = "Unknown Artist",
    audio_file: str = "episode.wav",
    file_type: str = "WAVE",
    total_duration_sec: float | None = None,
) -> dict[str, Any]:
    """Convert chapter definitions between cue, ffmetadata, timestamps, and podlove_json."""
    if target_format not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported target_format: {target_format}")
    meta, chapters = _load_chapters(content, source_format)
    if not chapters:
        raise ValueError("No chapters could be parsed from input.")

    eff_title = meta.get("title") or title
    eff_perf = meta.get("performer") or performer
    total_ms = int(round(total_duration_sec * 1000.0)) if total_duration_sec is not None else None

    for idx, ch in enumerate(chapters):
        if ch.get("end_ms") is None:
            if idx + 1 < len(chapters):
                ch["end_ms"] = chapters[idx + 1]["start_ms"]
            elif total_ms is not None:
                ch["end_ms"] = total_ms
            else:
                ch["end_ms"] = ch["start_ms"] + 60_000

    if target_format == "cue":
        rendered = generate_cue_sheet(
            title=eff_title,
            performer=eff_perf,
            audio_file=audio_file,
            file_type=file_type,
            tracks=[
                {"number": idx, "title": c["title"], "performer": c.get("performer") or eff_perf, "start_ms": c["start_ms"]}
                for idx, c in enumerate(chapters, start=1)
            ],
        )["cue"]
    elif target_format == "ffmetadata":
        rows = [
            ";FFMETADATA1",
            f"title={_escape_ffmeta(eff_title)}",
            f"artist={_escape_ffmeta(eff_perf)}",
        ]
        for ch in chapters:
            rows.extend(
                [
                    "",
                    "[CHAPTER]",
                    "TIMEBASE=1/1000",
                    f"START={ch['start_ms']}",
                    f"END={max(ch['start_ms'], ch['end_ms'])}",
                    f"title={_escape_ffmeta(ch['title'])}",
                ]
            )
        rendered = "\n".join(rows) + "\n"
    elif target_format == "timestamps":
        rendered = "\n".join(f"{_ms_to_hms(c['start_ms'])} {c['title']}" for c in chapters) + "\n"
    else:
        podlove_obj = {
            "version": "1.2.0",
            "chapters": [
                {
                    "start": _ms_to_hms(c["start_ms"], include_ms=True),
                    "title": c["title"],
                }
                for c in chapters
            ],
        }
        rendered = json.dumps(podlove_obj, ensure_ascii=False, indent=2) + "\n"

    return {
        "source_format": source_format,
        "target_format": target_format,
        "chapter_count": len(chapters),
        "content": rendered,
    }


def audit_chapter_timeline(
    content: str,
    source_format: str,
    total_duration_sec: float | None = None,
    min_chapter_sec: float = 5.0,
) -> dict[str, Any]:
    """Audit chapters for overlaps, out-of-order starts, empty titles, and duration limits."""
    _, chapters = _load_chapters(content, source_format)
    issues: list[dict[str, Any]] = []
    if not chapters:
        issues.append({"chapter": 0, "severity": "error", "code": "no_chapters", "detail": "No chapters found."})

    prev_start = -1
    prev_end: int | None = None
    for idx, ch in enumerate(chapters, start=1):
        start_ms = ch["start_ms"]
        end_ms = ch.get("end_ms")
        if end_ms is None and idx < len(chapters):
            end_ms = chapters[idx]["start_ms"]
        if not ch["title"].strip():
            issues.append({"chapter": idx, "severity": "warning", "code": "empty_title", "detail": f"start={start_ms}ms"})
        if start_ms < prev_start:
            issues.append({"chapter": idx, "severity": "error", "code": "out_of_order", "detail": f"{start_ms}ms < {prev_start}ms"})
        if prev_end is not None and start_ms < prev_end:
            issues.append({"chapter": idx, "severity": "error", "code": "overlap", "detail": f"{start_ms}ms < prev_end={prev_end}ms"})
        if end_ms is not None and end_ms < start_ms:
            issues.append({"chapter": idx, "severity": "error", "code": "negative_duration", "detail": f"end={end_ms}ms"})
        elif end_ms is not None and (end_ms - start_ms) / 1000.0 < min_chapter_sec:
            issues.append(
                {
                    "chapter": idx,
                    "severity": "warning",
                    "code": "chapter_too_short",
                    "detail": f"dur={round((end_ms - start_ms) / 1000.0, 2)}s",
                }
            )
        if total_duration_sec is not None and start_ms > total_duration_sec * 1000.0:
            issues.append({"chapter": idx, "severity": "error", "code": "past_duration", "detail": f"start={start_ms}ms"})
        prev_start = start_ms
        prev_end = end_ms if ch.get("end_ms") is not None else None

    error_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "chapter_count": len(chapters),
        "error_count": error_count,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "passed": error_count == 0,
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for audio-cue-sheet-gen."""
    args = arguments or {}
    if name == "parse_and_validate_cue":
        return parse_and_validate_cue(**args)
    if name == "convert_chapters":
        return convert_chapters(**args)
    if name == "generate_cue_sheet":
        return generate_cue_sheet(**args)
    if name == "audit_chapter_timeline":
        return audit_chapter_timeline(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CUE Sheet & Multi-Track Chapter Compiler CLI")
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
