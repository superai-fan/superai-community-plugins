"""Pure-Python converter between Markdown, video-description, Podcasting 2.0 JSON, and WebVTT chapters."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-podcast-chapter-md"

_FORMATS = {"markdown", "youtube", "podcast20_json", "webvtt"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_chapters",
        "description": "Convert podcast chapters between Markdown, YouTube/video description, Podcasting 2.0 JSON, and WebVTT.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "target_format": {"type": "string", "enum": sorted(_FORMATS)},
                "source_format": {"type": "string", "enum": ["auto"] + sorted(_FORMATS), "default": "auto"},
                "total_duration": {"type": ["string", "number"]},
                "title": {"type": "string"},
            },
            "required": ["content", "target_format"],
        },
    },
    {
        "name": "parse_chapter_text",
        "description": "Parse Markdown, plain timestamps, Podcasting 2.0 JSON, or WebVTT chapters into normalized JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "source_format": {"type": "string", "enum": ["auto"] + sorted(_FORMATS), "default": "auto"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "validate_chapters_spec",
        "description": "Validate chapters against platform rules (starts at 00:00, >= 3 chapters, >= 10s duration, monotonic order).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "source_format": {"type": "string", "enum": ["auto"] + sorted(_FORMATS), "default": "auto"},
                "total_duration": {"type": ["string", "number"]},
                "min_chapters": {"type": "integer", "default": 3},
                "min_chapter_sec": {"type": "number", "default": 10.0},
            },
            "required": ["content"],
        },
    },
    {
        "name": "export_all_chapter_formats",
        "description": "Export Markdown, YouTube/description, Podcasting 2.0 JSON, and WebVTT chapter tracks in one call.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "source_format": {"type": "string", "enum": ["auto"] + sorted(_FORMATS), "default": "auto"},
                "total_duration": {"type": ["string", "number"]},
                "title": {"type": "string"},
            },
            "required": ["content"],
        },
    },
]


def _parse_time_sec(value: str | int | float) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return max(0.0, float(value))
    text = str(value).strip()
    m_hms = re.match(r"^(\d+):(\d{1,2}):(\d{1,2})(?:[.,](\d{1,3}))?$", text)
    if m_hms:
        h, mn, sec = int(m_hms.group(1)), int(m_hms.group(2)), int(m_hms.group(3))
        frac = int((m_hms.group(4) or "0").ljust(3, "0")) / 1000.0
        return h * 3600.0 + mn * 60.0 + sec + frac
    m_ms = re.match(r"^(\d+):(\d{1,2})(?:[.,](\d{1,3}))?$", text)
    if m_ms:
        mn, sec = int(m_ms.group(1)), int(m_ms.group(2))
        frac = int((m_ms.group(3) or "0").ljust(3, "0")) / 1000.0
        return mn * 60.0 + sec + frac
    if re.match(r"^\d+(?:\.\d+)?$", text):
        return float(text)
    raise ValueError(f"Unrecognized timestamp: {value}")


def _fmt_short(sec: float, force_hours: bool) -> str:
    s = max(0, int(round(sec)))
    h, rem = divmod(s, 3600)
    mn, rem_s = divmod(rem, 60)
    if force_hours or h > 0:
        return f"{h:02d}:{mn:02d}:{rem_s:02d}"
    return f"{mn:02d}:{rem_s:02d}"


def _fmt_vtt(sec: float) -> str:
    ms = max(0, int(round(sec * 1000.0)))
    h, rem = divmod(ms, 3_600_000)
    mn, rem = divmod(rem, 60_000)
    s, millis = divmod(rem, 1000)
    return f"{h:02d}:{mn:02d}:{s:02d}.{millis:03d}"


def _detect_format(content: str, source_format: str) -> str:
    if source_format in _FORMATS:
        return source_format
    if source_format != "auto":
        raise ValueError(f"Unsupported source_format: {source_format}")
    stripped = content.lstrip("\ufeff").strip()
    if stripped.startswith("{") or stripped.startswith("["):
        return "podcast20_json"
    if stripped.startswith("WEBVTT"):
        return "webvtt"
    if any(re.match(r"^\s*[-*]\s+", ln) for ln in stripped.splitlines()):
        return "markdown"
    return "youtube"


def parse_chapter_text(content: str, source_format: str = "auto") -> dict[str, Any]:
    """Parse Podcasting 2.0 JSON, WebVTT, Markdown, or description timestamps."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty string.")
    fmt = _detect_format(content, source_format)
    chapters: list[dict[str, Any]] = []

    if fmt == "podcast20_json":
        obj = json.loads(content)
        raw_list = obj.get("chapters", []) if isinstance(obj, dict) else obj
        if not isinstance(raw_list, list):
            raise ValueError("Podcasting 2.0 JSON must contain a 'chapters' array.")
        for entry in raw_list:
            start = _parse_time_sec(entry.get("startTime", entry.get("start", 0)))
            title = str(entry.get("title", "")).strip()
            item: dict[str, Any] = {"start_sec": round(start, 3), "title": title}
            if "url" in entry and entry["url"]:
                item["url"] = str(entry["url"]).strip()
            if "img" in entry and entry["img"]:
                item["img"] = str(entry["img"]).strip()
            chapters.append(item)
    elif fmt == "webvtt":
        text = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        for block in re.split(r"\n\s*\n", text.strip()):
            lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
            if not lines or lines[0].startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
                continue
            t_idx = 1 if (len(lines) >= 2 and "-->" in lines[1]) else (0 if "-->" in lines[0] else -1)
            if t_idx < 0:
                continue
            left = lines[t_idx].split("-->", 1)[0].strip()
            start = _parse_time_sec(left)
            title = " ".join(lines[t_idx + 1 :]).strip()
            chapters.append({"start_sec": round(start, 3), "title": title})
    else:
        for raw_ln in content.replace("\r\n", "\n").split("\n"):
            ln = raw_ln.strip()
            if not ln:
                continue
            ln = re.sub(r"^[-*]\s+", "", ln)
            m = re.match(r"^(\d+:\d{1,2}(?::\d{1,2})?(?:[.,]\d{1,3})?)\s*[-–—]?\s*(.*)$", ln)
            if not m:
                continue
            start = _parse_time_sec(m.group(1))
            title = m.group(2).strip()
            chapters.append({"start_sec": round(start, 3), "title": title})

    if not chapters:
        raise ValueError("No valid chapter entries could be parsed.")
    return {"source_format": fmt, "chapter_count": len(chapters), "chapters": chapters}


def _render_target(
    chapters: list[dict[str, Any]],
    target_format: str,
    total_duration: str | int | float | None,
    title: str | None,
) -> str:
    force_hours = any(ch["start_sec"] >= 3600.0 for ch in chapters)
    if target_format == "youtube":
        return "\n".join(f"{_fmt_short(ch['start_sec'], force_hours)} {ch['title']}" for ch in chapters) + "\n"
    if target_format == "markdown":
        return "\n".join(f"- {_fmt_short(ch['start_sec'], force_hours)} — {ch['title']}" for ch in chapters) + "\n"
    if target_format == "podcast20_json":
        payload: dict[str, Any] = {"version": "1.2.0"}
        if title:
            payload["title"] = title
        out_items: list[dict[str, Any]] = []
        for ch in chapters:
            entry: dict[str, Any] = {"startTime": ch["start_sec"], "title": ch["title"]}
            if ch.get("url"):
                entry["url"] = ch["url"]
            if ch.get("img"):
                entry["img"] = ch["img"]
            out_items.append(entry)
        payload["chapters"] = out_items
        return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if target_format == "webvtt":
        total_sec = _parse_time_sec(total_duration) if total_duration is not None else None
        blocks = ["WEBVTT"]
        for i, ch in enumerate(chapters):
            s = ch["start_sec"]
            if i + 1 < len(chapters):
                e = max(s + 1.0, chapters[i + 1]["start_sec"])
            elif total_sec is not None and total_sec > s:
                e = total_sec
            else:
                e = s + 60.0
            blocks.append(f"chapter-{i + 1}\n{_fmt_vtt(s)} --> {_fmt_vtt(e)}\n{ch['title']}")
        return "\n\n".join(blocks) + "\n"
    raise ValueError(f"Unsupported target_format: {target_format}")


def convert_chapters(
    content: str,
    target_format: str,
    source_format: str = "auto",
    total_duration: str | int | float | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    """Convert podcast chapters into markdown, youtube, podcast20_json, or webvtt."""
    if target_format not in _FORMATS:
        raise ValueError(f"Unsupported target_format: {target_format}")
    parsed = parse_chapter_text(content, source_format=source_format)
    rendered = _render_target(parsed["chapters"], target_format, total_duration, title)
    return {
        "source_format": parsed["source_format"],
        "target_format": target_format,
        "chapter_count": parsed["chapter_count"],
        "output": rendered,
    }


def validate_chapters_spec(
    content: str,
    source_format: str = "auto",
    total_duration: str | int | float | None = None,
    min_chapters: int = 3,
    min_chapter_sec: float = 10.0,
) -> dict[str, Any]:
    """Validate chapter list against common video/podcast directory rules."""
    parsed = parse_chapter_text(content, source_format=source_format)
    chapters = parsed["chapters"]
    total_sec = _parse_time_sec(total_duration) if total_duration is not None else None
    issues: list[dict[str, Any]] = []

    if chapters[0]["start_sec"] != 0.0:
        issues.append({"index": 1, "severity": "error", "code": "must_start_at_zero", "detail": f"starts at {chapters[0]['start_sec']}s"})
    if len(chapters) < int(min_chapters):
        issues.append({"index": 0, "severity": "warning", "code": "too_few_chapters", "detail": f"{len(chapters)} < {min_chapters}"})

    for i, ch in enumerate(chapters):
        idx = i + 1
        if not ch["title"]:
            issues.append({"index": idx, "severity": "error", "code": "blank_title", "detail": "Chapter title is empty."})
        if i > 0:
            prev_s = chapters[i - 1]["start_sec"]
            if ch["start_sec"] <= prev_s:
                issues.append({"index": idx, "severity": "error", "code": "non_ascending_start", "detail": f"{ch['start_sec']} <= {prev_s}"})
            elif (ch["start_sec"] - prev_s) < float(min_chapter_sec):
                issues.append({"index": i, "severity": "warning", "code": "chapter_too_short", "detail": f"{round(ch['start_sec'] - prev_s, 2)}s < {min_chapter_sec}s"})
        if total_sec is not None and ch["start_sec"] >= total_sec:
            issues.append({"index": idx, "severity": "error", "code": "past_total_duration", "detail": f"{ch['start_sec']} >= {total_sec}"})

    err_count = sum(1 for x in issues if x["severity"] == "error")
    warn_count = sum(1 for x in issues if x["severity"] == "warning")
    return {
        "source_format": parsed["source_format"],
        "chapter_count": len(chapters),
        "error_count": err_count,
        "warning_count": warn_count,
        "passed": err_count == 0,
        "issues": issues,
    }


def export_all_chapter_formats(
    content: str,
    source_format: str = "auto",
    total_duration: str | int | float | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    """Export chapters simultaneously in all four supported formats."""
    parsed = parse_chapter_text(content, source_format=source_format)
    outputs = {
        fmt: _render_target(parsed["chapters"], fmt, total_duration, title)
        for fmt in ("markdown", "youtube", "podcast20_json", "webvtt")
    }
    return {
        "source_format": parsed["source_format"],
        "chapter_count": parsed["chapter_count"],
        "outputs": outputs,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "convert_chapters":
        return convert_chapters(**args)
    if name == "parse_chapter_text":
        return parse_chapter_text(**args)
    if name == "validate_chapters_spec":
        return validate_chapters_spec(**args)
    if name == "export_all_chapter_formats":
        return export_all_chapter_formats(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Podcast Chapters Multi-Format Converter CLI")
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
