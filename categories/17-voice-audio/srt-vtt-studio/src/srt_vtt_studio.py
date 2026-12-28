"""SRT VTT Studio — bidirectional SRT/WebVTT/text/JSON subtitle converter & editor.

Pure Python 3.12 stdlib only. Zero external dependencies.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any
import unicodedata

PLUGIN_ID = "superai-srt-vtt-studio"

TS_RE = re.compile(
    r"^\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})[,.](\d{3})(.*)$"
)
VALID_FORMATS = ("srt", "vtt", "json", "text")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_subtitles",
        "description": "Convert subtitles between SRT, WebVTT, JSON, and plain text formats with automatic source format detection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"description": "Subtitle string (SRT/VTT/JSON) or list of cue objects."},
                "input_format": {"type": "string", "enum": ["auto", "srt", "vtt", "json"]},
                "output_format": {"type": "string", "enum": ["srt", "vtt", "json", "text"]},
                "keep_cue_settings": {"type": "boolean", "description": "Preserve WebVTT cue positioning settings when outputting VTT."},
            },
            "required": ["source", "output_format"],
        },
    },
    {
        "name": "retime_subtitles",
        "description": "Shift subtitle timestamps by offset_ms and/or stretch linearly by scale factor.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "offset_ms": {"type": "number", "description": "Milliseconds to shift (+later, -earlier)."},
                "scale": {"type": "number", "description": "Time multiplier (e.g. 1.041667 for PAL->NTSC)."},
                "output_format": {"type": "string", "enum": ["srt", "vtt", "json", "text"]},
            },
            "required": ["source"],
        },
    },
    {
        "name": "wrap_subtitle_lines",
        "description": "Balance and wrap subtitle cue lines using CJK-aware display width.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "max_chars_per_line": {"type": "integer", "description": "Maximum display width per line (default 42)."},
                "max_lines": {"type": "integer", "description": "Maximum lines per cue (default 2)."},
                "output_format": {"type": "string", "enum": ["srt", "vtt", "json", "text"]},
            },
            "required": ["source"],
        },
    },
    {
        "name": "merge_bilingual_subtitles",
        "description": "Merge a primary and secondary subtitle track by time overlap into bilingual cues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "primary": {"type": "string"},
                "secondary": {"type": "string"},
                "tolerance_ms": {"type": "integer", "description": "Matching tolerance in milliseconds (default 500)."},
                "order": {"type": "string", "enum": ["primary_top", "secondary_top"]},
                "output_format": {"type": "string", "enum": ["srt", "vtt", "json", "text"]},
            },
            "required": ["primary", "secondary"],
        },
    },
]


def _to_ms(h: str | None, m: str, s: str, ms: str) -> int:
    hours = int(h) if h is not None else 0
    return ((hours * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms)


def _format_ms(total_ms: int, sep: str) -> str:
    ms = max(0, int(round(total_ms)))
    hours, rem = divmod(ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{sep}{millis:03d}"


def _display_width(text: str) -> int:
    width = 0
    for ch in text:
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def _parse_cues(source: Any, input_format: str = "auto") -> tuple[list[dict[str, Any]], str]:
    if isinstance(source, list):
        cues = []
        for idx, item in enumerate(source, start=1):
            if not isinstance(item, dict):
                raise ValueError("JSON cue list entries must be objects")
            cues.append({
                "index": int(item.get("index", idx)),
                "start_ms": int(item["start_ms"]),
                "end_ms": int(item["end_ms"]),
                "text": str(item.get("text", "")),
                "settings": str(item.get("settings", "")).strip(),
            })
        return cues, "json"

    if not isinstance(source, str):
        raise ValueError("Subtitle source must be a string or list of cue dicts")

    raw = source.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    stripped = raw.strip()
    if not stripped:
        return [], "vtt" if input_format == "vtt" else "srt"

    detected = input_format
    if detected == "auto":
        if stripped.startswith("[") or stripped.startswith("{"):
            detected = "json"
        elif stripped.startswith("WEBVTT"):
            detected = "vtt"
        else:
            detected = "srt"

    if detected == "json":
        parsed = json.loads(stripped)
        if isinstance(parsed, dict) and isinstance(parsed.get("cues"), list):
            parsed = parsed["cues"]
        if not isinstance(parsed, list):
            raise ValueError("JSON subtitle input must be a list or an object with 'cues'")
        cues, _ = _parse_cues(parsed, "json")
        return cues, "json"

    blocks = re.split(r"\n{2,}", stripped)
    cues = []
    next_index = 1
    for block in blocks:
        lines = [ln for ln in block.split("\n")]
        if not lines:
            continue
        head = lines[0].strip()
        if detected == "vtt" and (
            head.startswith("WEBVTT") or head.startswith("NOTE") or head.startswith("STYLE") or head.startswith("REGION")
        ):
            continue
        ts_idx = -1
        for i, ln in enumerate(lines[:2]):
            if TS_RE.match(ln):
                ts_idx = i
                break
        if ts_idx == -1:
            continue
        m = TS_RE.match(lines[ts_idx])
        assert m is not None
        start_ms = _to_ms(m.group(1), m.group(2), m.group(3), m.group(4))
        end_ms = _to_ms(m.group(5), m.group(6), m.group(7), m.group(8))
        settings = m.group(9).strip()
        text = "\n".join(lines[ts_idx + 1 :]).strip()
        cue_id = lines[0].strip() if ts_idx == 1 else str(next_index)
        idx_val = int(cue_id) if cue_id.isdigit() else next_index
        cues.append({
            "index": idx_val,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "text": text,
            "settings": settings,
        })
        next_index += 1
    return cues, detected


def _render_cues(
    cues: list[dict[str, Any]],
    output_format: str,
    keep_cue_settings: bool = True,
) -> str | list[dict[str, Any]]:
    if output_format not in VALID_FORMATS:
        raise ValueError(f"Unsupported output_format: {output_format!r}")
    if output_format == "json":
        return [
            {
                "index": i,
                "start_ms": int(c["start_ms"]),
                "end_ms": int(c["end_ms"]),
                "text": c["text"],
                **({"settings": c["settings"]} if c.get("settings") else {}),
            }
            for i, c in enumerate(cues, start=1)
        ]
    if output_format == "text":
        return "\n".join(c["text"].replace("\n", " ").strip() for c in cues if c["text"].strip())
    if output_format == "srt":
        parts = []
        for i, c in enumerate(cues, start=1):
            parts.append(
                f"{i}\n{_format_ms(c['start_ms'], ',')} --> {_format_ms(c['end_ms'], ',')}\n{c['text']}"
            )
        return "\n\n".join(parts) + ("\n" if parts else "")
    # vtt
    parts = ["WEBVTT"]
    for c in cues:
        suffix = f" {c['settings']}" if keep_cue_settings and c.get("settings") else ""
        parts.append(
            f"{_format_ms(c['start_ms'], '.')} --> {_format_ms(c['end_ms'], '.')}{suffix}\n{c['text']}"
        )
    return "\n\n".join(parts) + "\n"


def convert_subtitles(
    source: Any,
    output_format: str,
    input_format: str = "auto",
    keep_cue_settings: bool = True,
) -> dict[str, Any]:
    cues, detected = _parse_cues(source, input_format)
    output = _render_cues(cues, output_format, keep_cue_settings=keep_cue_settings)
    return {
        "input_format": detected,
        "output_format": output_format,
        "cue_count": len(cues),
        "output": output,
    }


def retime_subtitles(
    source: str,
    offset_ms: float = 0.0,
    scale: float = 1.0,
    output_format: str = "srt",
) -> dict[str, Any]:
    if scale <= 0.0:
        raise ValueError("scale must be greater than 0")
    cues, detected = _parse_cues(source, "auto")
    clamped = 0
    retimed: list[dict[str, Any]] = []
    for c in cues:
        new_start = int(round(c["start_ms"] * scale + offset_ms))
        new_end = int(round(c["end_ms"] * scale + offset_ms))
        if new_start < 0:
            new_start = 0
            clamped += 1
        if new_end < new_start:
            new_end = new_start
            clamped += 1
        retimed.append({**c, "start_ms": new_start, "end_ms": new_end})
    return {
        "input_format": detected,
        "output_format": output_format,
        "cue_count": len(retimed),
        "clamped_count": clamped,
        "offset_ms": float(offset_ms),
        "scale": float(scale),
        "output": _render_cues(retimed, output_format),
    }


def _wrap_text(text: str, max_width: int, max_lines: int) -> tuple[str, bool]:
    flat = re.sub(r"\s+", " ", text.replace("\n", " ")).strip()
    if not flat:
        return "", False
    if _display_width(flat) <= max_width:
        return flat, False

    has_spaces = " " in flat and not any(unicodedata.east_asian_width(ch) in ("W", "F") for ch in flat)
    lines: list[str] = []
    truncated = False

    if has_spaces:
        words = flat.split(" ")
        cur = ""
        for w in words:
            cand = f"{cur} {w}".strip()
            if _display_width(cand) <= max_width or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        # Re-balance 2 lines for better aesthetics
        if len(lines) == 2 and max_lines >= 2:
            best_split = None
            best_diff = 10**9
            for k in range(1, len(words)):
                left = " ".join(words[:k])
                right = " ".join(words[k:])
                lw, rw = _display_width(left), _display_width(right)
                if lw <= max_width and rw <= max_width and abs(lw - rw) < best_diff:
                    best_diff = abs(lw - rw)
                    best_split = (left, right)
            if best_split:
                lines = list(best_split)
    else:
        cur = ""
        cur_w = 0
        for ch in flat:
            cw = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
            if cur and cur_w + cw > max_width:
                lines.append(cur.rstrip())
                cur = ch.lstrip()
                cur_w = _display_width(cur)
            else:
                cur += ch
                cur_w += cw
        if cur:
            lines.append(cur.rstrip())

    if len(lines) > max_lines:
        truncated = True
        head = lines[: max_lines - 1]
        tail = (" " if has_spaces else "").join(lines[max_lines - 1 :])
        lines = head + [tail]
    return "\n".join(lines), truncated


def wrap_subtitle_lines(
    source: str,
    max_chars_per_line: int = 42,
    max_lines: int = 2,
    output_format: str = "srt",
) -> dict[str, Any]:
    if max_chars_per_line < 6 or max_lines < 1:
        raise ValueError("max_chars_per_line must be >= 6 and max_lines >= 1")
    cues, detected = _parse_cues(source, "auto")
    wrapped_count = 0
    overflow_count = 0
    updated: list[dict[str, Any]] = []
    for c in cues:
        new_text, overflow = _wrap_text(c["text"], max_chars_per_line, max_lines)
        if new_text != c["text"]:
            wrapped_count += 1
        if overflow:
            overflow_count += 1
        updated.append({**c, "text": new_text})
    return {
        "input_format": detected,
        "output_format": output_format,
        "cue_count": len(updated),
        "wrapped_cues": wrapped_count,
        "overflow_cues": overflow_count,
        "output": _render_cues(updated, output_format),
    }


def merge_bilingual_subtitles(
    primary: str,
    secondary: str,
    tolerance_ms: int = 500,
    order: str = "primary_top",
    output_format: str = "srt",
) -> dict[str, Any]:
    if order not in ("primary_top", "secondary_top"):
        raise ValueError("order must be 'primary_top' or 'secondary_top'")
    p_cues, _ = _parse_cues(primary, "auto")
    s_cues, _ = _parse_cues(secondary, "auto")
    used_secondary: set[int] = set()
    merged: list[dict[str, Any]] = []
    matched = 0

    for pc in p_cues:
        p_mid = (pc["start_ms"] + pc["end_ms"]) / 2.0
        best_idx = -1
        best_score = -1.0
        for si, sc in enumerate(s_cues):
            if si in used_secondary:
                continue
            overlap = min(pc["end_ms"], sc["end_ms"]) - max(pc["start_ms"], sc["start_ms"])
            s_mid = (sc["start_ms"] + sc["end_ms"]) / 2.0
            dist = abs(p_mid - s_mid)
            if overlap > 0 or dist <= tolerance_ms:
                score = float(overlap) if overlap > 0 else -dist / 10.0
                if score > best_score:
                    best_score = score
                    best_idx = si
        if best_idx >= 0:
            used_secondary.add(best_idx)
            matched += 1
            s_text = s_cues[best_idx]["text"].strip()
            p_text = pc["text"].strip()
            text = f"{p_text}\n{s_text}" if order == "primary_top" else f"{s_text}\n{p_text}"
        else:
            text = pc["text"].strip()
        merged.append({**pc, "text": text})

    return {
        "primary_count": len(p_cues),
        "secondary_count": len(s_cues),
        "matched_count": matched,
        "unmatched_primary": len(p_cues) - matched,
        "unmatched_secondary": len(s_cues) - len(used_secondary),
        "output_format": output_format,
        "output": _render_cues(merged, output_format),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "convert_subtitles":
            return {
                "ok": True,
                "result": convert_subtitles(
                    source=args.get("source", ""),
                    output_format=str(args.get("output_format", "vtt")),
                    input_format=str(args.get("input_format", "auto")),
                    keep_cue_settings=bool(args.get("keep_cue_settings", True)),
                ),
            }
        if tool_name == "retime_subtitles":
            return {
                "ok": True,
                "result": retime_subtitles(
                    source=str(args.get("source", "")),
                    offset_ms=float(args.get("offset_ms", 0.0)),
                    scale=float(args.get("scale", 1.0)),
                    output_format=str(args.get("output_format", "srt")),
                ),
            }
        if tool_name == "wrap_subtitle_lines":
            return {
                "ok": True,
                "result": wrap_subtitle_lines(
                    source=str(args.get("source", "")),
                    max_chars_per_line=int(args.get("max_chars_per_line", 42)),
                    max_lines=int(args.get("max_lines", 2)),
                    output_format=str(args.get("output_format", "srt")),
                ),
            }
        if tool_name == "merge_bilingual_subtitles":
            return {
                "ok": True,
                "result": merge_bilingual_subtitles(
                    primary=str(args.get("primary", "")),
                    secondary=str(args.get("secondary", "")),
                    tolerance_ms=int(args.get("tolerance_ms", 500)),
                    order=str(args.get("order", "primary_top")),
                    output_format=str(args.get("output_format", "srt")),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SRT VTT Studio CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)
    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON --args: {exc}"}))
        return 1
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
