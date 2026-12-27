"""Timed Lyrics & SRT to Styled ASS Subtitle Forge using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-audio-lrc-to-ass"

ASS_PRESETS: dict[str, dict[str, Any]] = {
    "1080p": {"play_res_x": 1920, "play_res_y": 1080, "font_size": 58, "sub_font_size": 42, "margin_h": 96, "margin_v": 64},
    "720p": {"play_res_x": 1280, "play_res_y": 720, "font_size": 42, "sub_font_size": 30, "margin_h": 64, "margin_v": 44},
    "vertical_9x16": {"play_res_x": 1080, "play_res_y": 1920, "font_size": 62, "sub_font_size": 44, "margin_h": 84, "margin_v": 220},
    "square_1x1": {"play_res_x": 1080, "play_res_y": 1080, "font_size": 52, "sub_font_size": 38, "margin_h": 72, "margin_v": 86},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_ass_presets",
        "description": "List resolution and safe-margin ASS presets.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "convert_lrc_to_ass",
        "description": "Convert LRC or Enhanced-LRC (with karaoke \\k tags and optional translation) to styled ASS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lrc_content": {"type": "string"},
                "translation_lrc": {"type": "string"},
                "title": {"type": "string", "default": "Lyric Video"},
                "preset": {"type": "string", "enum": list(ASS_PRESETS.keys()), "default": "1080p"},
                "font_name": {"type": "string", "default": "Noto Sans CJK SC"},
                "fade_in_ms": {"type": "integer", "default": 120},
                "fade_out_ms": {"type": "integer", "default": 180},
                "default_last_ms": {"type": "integer", "default": 4000},
                "karaoke_tags": {"type": "boolean", "default": True},
            },
            "required": ["lrc_content"],
        },
    },
    {
        "name": "convert_srt_to_ass",
        "description": "Convert single- or dual-line bilingual SRT subtitles into styled ASS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "srt_content": {"type": "string"},
                "title": {"type": "string", "default": "Subtitles"},
                "preset": {"type": "string", "enum": list(ASS_PRESETS.keys()), "default": "1080p"},
                "font_name": {"type": "string", "default": "Noto Sans CJK SC"},
                "fade_in_ms": {"type": "integer", "default": 0},
                "fade_out_ms": {"type": "integer", "default": 0},
            },
            "required": ["srt_content"],
        },
    },
    {
        "name": "audit_ass_script",
        "description": "Audit ASS script sections, style references, timestamp ordering, and overlaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ass_content": {"type": "string"},
            },
            "required": ["ass_content"],
        },
    },
]


def _lrc_ts_to_ms(minutes: str, seconds: str, frac: str | None) -> int:
    ms = 0
    if frac:
        ms = int(frac) * 100 if len(frac) == 1 else (int(frac) * 10 if len(frac) == 2 else int(frac[:3]))
    return (int(minutes) * 60 + int(seconds)) * 1000 + ms


def _srt_ts_to_ms(raw: str) -> int:
    h, m, s = raw.strip().replace(",", ".").split(":")
    return int(round((int(h) * 3600.0 + int(m) * 60.0 + float(s)) * 1000.0))


def _ms_to_ass_ts(ms: int) -> str:
    safe = max(0, int(round(ms)))
    h, rem = divmod(safe, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, millis = divmod(rem, 1000)
    return f"{h}:{m:02d}:{s:02d}.{millis // 10:02d}"


def _ass_ts_to_ms(raw: str) -> int:
    h, m, s = raw.strip().split(":")
    return int(round((int(h) * 3600.0 + int(m) * 60.0 + float(s)) * 1000.0))


def _esc_ass(text: str) -> str:
    return text.replace("{", "(").replace("}", ")").replace("\n", "\\N").strip()


def _parse_lrc_lines(content: str) -> list[dict[str, Any]]:
    if not isinstance(content, str) or not content.strip():
        raise ValueError("LRC content must be a non-empty string.")
    line_pat = r"\[(\d{1,3}):(\d{2})(?:\.(\d{1,3}))?\]"
    syl_pat = r"<(\d{1,3}):(\d{2})(?:\.(\d{1,3}))?>"
    meta_pat = r"^\s*\[(ti|ar|al|by|offset)[:][^\]]*\]\s*$"
    items: list[dict[str, Any]] = []
    offset_ms = 0

    for raw in content.lstrip("\ufeff").splitlines():
        line = raw.strip()
        if not line:
            continue
        off_hit = re.match(r"^\s*\[offset[:]\s*([+-]?\d+)\]\s*$", line, flags=re.IGNORECASE)
        if off_hit:
            offset_ms = int(off_hit.group(1))
            continue
        if re.match(meta_pat, line, flags=re.IGNORECASE):
            continue
        tags = list(re.finditer(line_pat, line))
        if not tags:
            continue
        body = line[tags[-1].end() :]
        s_hits = list(re.finditer(syl_pat, body))
        syllables: list[dict[str, Any]] = []
        if s_hits:
            for idx, m in enumerate(s_hits):
                ts = _lrc_ts_to_ms(m.group(1), m.group(2), m.group(3)) + offset_ms
                nxt_pos = s_hits[idx + 1].start() if idx + 1 < len(s_hits) else len(body)
                syllables.append({"time_ms": max(0, ts), "text": body[m.end() : nxt_pos]})
            plain = "".join(s["text"] for s in syllables).strip()
        else:
            plain = body.strip()
        for t in tags:
            ts = max(0, _lrc_ts_to_ms(t.group(1), t.group(2), t.group(3)) + offset_ms)
            items.append({"start_ms": ts, "text": plain, "syllables": [dict(s) for s in syllables]})
    items.sort(key=lambda x: x["start_ms"])
    return items


def _build_ass_header(title: str, preset_name: str, font_name: str) -> list[str]:
    if preset_name not in ASS_PRESETS:
        raise ValueError(f"Unknown ASS preset: {preset_name}. Expected one of {list(ASS_PRESETS.keys())}.")
    p = ASS_PRESETS[preset_name]
    return [
        "[Script Info]",
        f"Title: {title}",
        "ScriptType: v4.00+",
        f"PlayResX: {p['play_res_x']}",
        f"PlayResY: {p['play_res_y']}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Primary,{font_name},{p['font_size']},&H00FFFFFF,&H0000D7FF,&H00121212,&H64000000,-1,0,0,0,100,100,0,0,1,3,1,2,{p['margin_h']},{p['margin_h']},{p['margin_v']},1",
        f"Style: Secondary,{font_name},{p['sub_font_size']},&H00D6E4F0,&H0000D7FF,&H00121212,&H64000000,0,0,0,0,100,100,0,0,1,2,1,2,{p['margin_h']},{p['margin_h']},{max(16, p['margin_v'] - 38)},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]


def list_ass_presets() -> dict[str, Any]:
    """Return catalog of built-in ASS resolution and margin presets."""
    return {"preset_count": len(ASS_PRESETS), "presets": ASS_PRESETS}


def convert_lrc_to_ass(
    lrc_content: str,
    translation_lrc: str | None = None,
    title: str = "Lyric Video",
    preset: str = "1080p",
    font_name: str = "Noto Sans CJK SC",
    fade_in_ms: int = 120,
    fade_out_ms: int = 180,
    default_last_ms: int = 4000,
    karaoke_tags: bool = True,
) -> dict[str, Any]:
    """Convert LRC/Enhanced-LRC into styled ASS with optional karaoke \\k tags and translation track."""
    lines = _parse_lrc_lines(lrc_content)
    if not lines:
        raise ValueError("No lyric lines found in lrc_content.")
    trans_lines = _parse_lrc_lines(translation_lrc) if translation_lrc and translation_lrc.strip() else []
    header = _build_ass_header(title, preset, font_name)
    fad_tag = f"{{\\fad({max(0, fade_in_ms)},{max(0, fade_out_ms)})}}" if (fade_in_ms > 0 or fade_out_ms > 0) else ""
    karaoke_events = 0
    events: list[str] = []

    for idx, ln in enumerate(lines):
        if not ln["text"]:
            continue
        start_ms = ln["start_ms"]
        end_ms = lines[idx + 1]["start_ms"] if idx + 1 < len(lines) else start_ms + max(500, default_last_ms)
        if end_ms <= start_ms:
            end_ms = start_ms + 800

        if karaoke_tags and ln["syllables"]:
            k_parts: list[str] = []
            syls = ln["syllables"]
            for s_idx, syl in enumerate(syls):
                s_start = syl["time_ms"]
                s_end = syls[s_idx + 1]["time_ms"] if s_idx + 1 < len(syls) else end_ms
                dur_cs = max(1, int(round((s_end - s_start) / 10.0)))
                k_parts.append(f"{{\\k{dur_cs}}}{_esc_ass(syl['text'])}")
            body = fad_tag + "".join(k_parts)
            karaoke_events += 1
        else:
            body = fad_tag + _esc_ass(ln["text"])
        events.append(f"Dialogue: 1,{_ms_to_ass_ts(start_ms)},{_ms_to_ass_ts(end_ms)},Primary,,0,0,0,,{body}")

    for idx, tr in enumerate(trans_lines):
        if not tr["text"]:
            continue
        s_ms = tr["start_ms"]
        e_ms = trans_lines[idx + 1]["start_ms"] if idx + 1 < len(trans_lines) else s_ms + max(500, default_last_ms)
        if e_ms <= s_ms:
            e_ms = s_ms + 800
        events.append(f"Dialogue: 0,{_ms_to_ass_ts(s_ms)},{_ms_to_ass_ts(e_ms)},Secondary,,0,0,0,,{fad_tag}{_esc_ass(tr['text'])}")

    ass_text = "\n".join(header + events) + "\n"
    return {
        "preset": preset,
        "dialogue_count": len(events),
        "karaoke_line_count": karaoke_events,
        "ass": ass_text,
    }


def convert_srt_to_ass(
    srt_content: str,
    title: str = "Subtitles",
    preset: str = "1080p",
    font_name: str = "Noto Sans CJK SC",
    fade_in_ms: int = 0,
    fade_out_ms: int = 0,
) -> dict[str, Any]:
    """Convert single- or dual-line bilingual SRT subtitles into styled ASS."""
    if not isinstance(srt_content, str) or not srt_content.strip():
        raise ValueError("srt_content must be non-empty.")
    blocks = re.split(r"\n\s*\n+", srt_content.lstrip("\ufeff").replace("\r\n", "\n").strip())
    ts_pat = r"^(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})$"
    header = _build_ass_header(title, preset, font_name)
    fad_tag = f"{{\\fad({max(0, fade_in_ms)},{max(0, fade_out_ms)})}}" if (fade_in_ms > 0 or fade_out_ms > 0) else ""
    events: list[str] = []

    for block in blocks:
        rows = block.splitlines()
        if len(rows) < 3:
            continue
        hit = re.match(ts_pat, rows[1].strip())
        if not hit:
            continue
        s_ms, e_ms = _srt_ts_to_ms(hit.group(1)), _srt_ts_to_ms(hit.group(2))
        text_lines = [ln.strip() for ln in rows[2:] if ln.strip()]
        if not text_lines:
            continue
        events.append(f"Dialogue: 1,{_ms_to_ass_ts(s_ms)},{_ms_to_ass_ts(e_ms)},Primary,,0,0,0,,{fad_tag}{_esc_ass(text_lines[0])}")
        if len(text_lines) >= 2:
            sub_txt = _esc_ass(" ".join(text_lines[1:]))
            events.append(f"Dialogue: 0,{_ms_to_ass_ts(s_ms)},{_ms_to_ass_ts(e_ms)},Secondary,,0,0,0,,{fad_tag}{sub_txt}")

    if not events:
        raise ValueError("No valid SRT cues found.")
    return {
        "preset": preset,
        "dialogue_count": len(events),
        "ass": "\n".join(header + events) + "\n",
    }


def audit_ass_script(ass_content: str) -> dict[str, Any]:
    """Validate ASS required sections, style definitions, timestamp order, and overlaps."""
    if not isinstance(ass_content, str) or not ass_content.strip():
        raise ValueError("ass_content must be non-empty.")
    issues: list[dict[str, Any]] = []
    for section in ("[Script Info]", "[V4+ Styles]", "[Events]"):
        if section not in ass_content:
            issues.append({"severity": "error", "code": "missing_section", "detail": section})

    styles: set[str] = set()
    last_end_by_layer: dict[str, int] = {}
    dialogue_count = 0

    for line_no, raw in enumerate(ass_content.splitlines(), start=1):
        line = raw.strip()
        if line.startswith("Style:"):
            parts = line[6:].split(",", 1)
            if parts and parts[0].strip():
                styles.add(parts[0].strip())
        elif line.startswith("Dialogue:"):
            dialogue_count += 1
            parts = line[9:].split(",", 9)
            if len(parts) < 10:
                issues.append({"severity": "error", "code": "malformed_dialogue", "detail": f"line {line_no}"})
                continue
            layer = parts[0].strip()
            try:
                s_ms = _ass_ts_to_ms(parts[1])
                e_ms = _ass_ts_to_ms(parts[2])
            except ValueError:
                issues.append({"severity": "error", "code": "invalid_timestamp", "detail": f"line {line_no}"})
                continue
            style = parts[3].strip()
            if styles and style not in styles:
                issues.append({"severity": "error", "code": "unknown_style", "detail": f"line {line_no}: {style}"})
            if e_ms <= s_ms:
                issues.append({"severity": "error", "code": "invalid_duration", "detail": f"line {line_no}"})
            if layer in last_end_by_layer and s_ms < last_end_by_layer[layer]:
                issues.append({"severity": "warning", "code": "layer_overlap", "detail": f"line {line_no} layer={layer}"})
            last_end_by_layer[layer] = max(last_end_by_layer.get(layer, 0), e_ms)

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "style_count": len(styles),
        "dialogue_count": dialogue_count,
        "error_count": err_count,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "passed": err_count == 0,
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for audio-lrc-to-ass."""
    args = arguments or {}
    if name == "list_ass_presets":
        return list_ass_presets()
    if name == "convert_lrc_to_ass":
        return convert_lrc_to_ass(**args)
    if name == "convert_srt_to_ass":
        return convert_srt_to_ass(**args)
    if name == "audit_ass_script":
        return audit_ass_script(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Timed Lyrics to Styled ASS Subtitle Forge CLI")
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
