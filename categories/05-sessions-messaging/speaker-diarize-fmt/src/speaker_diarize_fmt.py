"""Pure-stdlib WebVTT/SRT/raw diarization cleaner, turn merger, and talk-time analyzer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-speaker-diarize-fmt"

_CUE_TIME_RE = re.compile(
    r"^\s*(?:(?P<sh>\d{1,2}):)?(?P<sm>\d{2}):(?P<ss>\d{2})[.,](?P<sms>\d{3})\s*-->\s*(?:(?P<eh>\d{1,2}):)?(?P<em>\d{2}):(?P<es>\d{2})[.,](?P<ems>\d{3})"
)
_VTT_VOICE_RE = re.compile(r"^<v(?:\.[^ >]+)?\s+([^>]+)>(.*?)(?:</v>)?$", re.DOTALL)
_SPEAKER_TEXT_RE = re.compile(r"^([A-Za-z\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff.\- ]{0,24})\s*[:：]\s*(.+)$", re.DOTALL)
_RAW_LOG_RE = re.compile(r"^\s*\[(?:(\d{1,2}):)?(\d{2}):(\d{2})\]\s*([^:：]+)[:：]\s*(.+?)\s*$")
_WORD_RE = re.compile(r"[A-Za-z0-9']+|[\u4e00-\u9fff]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_diarized_transcript",
        "description": "Parse WebVTT, SRT, or raw timestamped speaker logs into normalized segments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "fmt": {"type": "string", "enum": ["auto", "vtt", "srt", "raw"]},
            },
            "required": ["content"],
        },
    },
    {
        "name": "merge_speaker_turns",
        "description": "Merge consecutive segments from the same speaker within max_gap_ms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "segments": {"type": "array", "items": {"type": "object"}},
                "max_gap_ms": {"type": "integer"},
            },
            "required": ["segments"],
        },
    },
    {
        "name": "analyze_talk_time",
        "description": "Compute talk-time duration, percentage share, word counts, and overlapping interruptions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "segments": {"type": "array", "items": {"type": "object"}},
                "overlap_min_ms": {"type": "integer"},
            },
            "required": ["segments"],
        },
    },
    {
        "name": "rename_speakers",
        "description": "Remap diarization speaker IDs to readable names across all segments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "segments": {"type": "array", "items": {"type": "object"}},
                "mapping": {"type": "object"},
            },
            "required": ["segments", "mapping"],
        },
    },
    {
        "name": "export_formatted_transcript",
        "description": "Export diarized segments to Markdown, JSON, or standard SRT format.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "segments": {"type": "array", "items": {"type": "object"}},
                "fmt": {"type": "string", "enum": ["markdown", "json", "srt"]},
                "title": {"type": "string"},
            },
            "required": ["segments"],
        },
    },
]


def _to_ms(h: str | None, m: str, s: str, ms: str) -> int:
    return (int(h or 0) * 3600 + int(m) * 60 + int(s)) * 1000 + int(ms)


def _fmt_ms(ms: int, sep: str = ",") -> str:
    clamped = max(0, int(ms))
    hours = clamped // 3_600_000
    rem = clamped % 3_600_000
    minutes = rem // 60_000
    rem %= 60_000
    seconds = rem // 1000
    millis = rem % 1000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{sep}{millis:03d}"


def _extract_speaker_and_text(raw_text: str) -> tuple[str, str]:
    joined = " ".join(ln.strip() for ln in raw_text.splitlines() if ln.strip()).strip()
    mv = _VTT_VOICE_RE.match(joined)
    if mv:
        return mv.group(1).strip(), re.sub(r"<[^>]+>", "", mv.group(2)).strip()
    plain = re.sub(r"<[^>]+>", "", joined).strip()
    ms = _SPEAKER_TEXT_RE.match(plain)
    if ms:
        return ms.group(1).strip(), ms.group(2).strip()
    return "Unknown", plain


def parse_diarized_transcript(content: str, fmt: str = "auto") -> dict[str, Any]:
    """Parse WebVTT, SRT, or raw speaker log into timed segments."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty string")
    if fmt not in ("auto", "vtt", "srt", "raw"):
        raise ValueError("fmt must be one of auto, vtt, srt, raw")

    detected = fmt
    if detected == "auto":
        if content.lstrip().startswith("WEBVTT"):
            detected = "vtt"
        elif "-->" in content:
            detected = "srt"
        else:
            detected = "raw"

    segments: list[dict[str, Any]] = []
    if detected in ("vtt", "srt"):
        lines = content.splitlines()
        idx = 0
        while idx < len(lines):
            line = lines[idx].strip()
            if not line or line.startswith(("WEBVTT", "NOTE", "STYLE")):
                idx += 1
                continue
            tm = _CUE_TIME_RE.match(line)
            if not tm:
                idx += 1
                continue
            start_ms = _to_ms(tm.group("sh"), tm.group("sm"), tm.group("ss"), tm.group("sms"))
            end_ms = _to_ms(tm.group("eh"), tm.group("em"), tm.group("es"), tm.group("ems"))
            idx += 1
            body_lines: list[str] = []
            while idx < len(lines) and lines[idx].strip():
                body_lines.append(lines[idx])
                idx += 1
            speaker, text = _extract_speaker_and_text("\n".join(body_lines))
            if text:
                segments.append({
                    "index": len(segments) + 1,
                    "start_ms": start_ms,
                    "end_ms": max(start_ms, end_ms),
                    "duration_ms": max(0, end_ms - start_ms),
                    "speaker": speaker,
                    "text": text,
                })
    else:
        cursor_ms = 0
        for raw in content.splitlines():
            line = raw.strip()
            if not line:
                continue
            ml = _RAW_LOG_RE.match(line)
            if ml:
                start_ms = _to_ms(ml.group(1), ml.group(2), ml.group(3), "000")
                speaker = ml.group(4).strip()
                text = ml.group(5).strip()
                cursor_ms = start_ms
            else:
                speaker, text = _extract_speaker_and_text(line)
                start_ms = cursor_ms
            words = max(1, len(_WORD_RE.findall(text)))
            est_dur = max(1500, words * 400)
            segments.append({
                "index": len(segments) + 1,
                "start_ms": start_ms,
                "end_ms": start_ms + est_dur,
                "duration_ms": est_dur,
                "speaker": speaker,
                "text": text,
            })
            cursor_ms = start_ms + est_dur

    speakers = sorted({s["speaker"] for s in segments})
    return {
        "detected_format": detected,
        "segment_count": len(segments),
        "speakers": speakers,
        "segments": segments,
    }


def merge_speaker_turns(segments: list[dict[str, Any]], max_gap_ms: int = 1500) -> dict[str, Any]:
    """Merge consecutive segments spoken by the same speaker within max_gap_ms."""
    if not isinstance(segments, list) or not segments:
        raise ValueError("segments must be a non-empty list")
    if max_gap_ms < 0:
        raise ValueError("max_gap_ms must be >= 0")

    merged: list[dict[str, Any]] = []
    for seg in segments:
        cur = {
            "start_ms": int(seg["start_ms"]),
            "end_ms": int(seg["end_ms"]),
            "speaker": str(seg.get("speaker", "Unknown")),
            "text": str(seg.get("text", "")).strip(),
        }
        if merged and merged[-1]["speaker"] == cur["speaker"] and (cur["start_ms"] - merged[-1]["end_ms"]) <= max_gap_ms:
            prev = merged[-1]
            prev["end_ms"] = max(prev["end_ms"], cur["end_ms"])
            prev["duration_ms"] = max(0, prev["end_ms"] - prev["start_ms"])
            prev["text"] = f"{prev['text']} {cur['text']}".strip()
        else:
            cur["index"] = len(merged) + 1
            cur["duration_ms"] = max(0, cur["end_ms"] - cur["start_ms"])
            merged.append(cur)

    return {
        "input_count": len(segments),
        "merged_count": len(merged),
        "turns_collapsed": len(segments) - len(merged),
        "segments": merged,
    }


def analyze_talk_time(segments: list[dict[str, Any]], overlap_min_ms: int = 100) -> dict[str, Any]:
    """Compute per-speaker talk-time share, word count, and overlapping interruptions."""
    if not isinstance(segments, list) or not segments:
        raise ValueError("segments must be a non-empty list")

    stats: dict[str, dict[str, Any]] = {}
    total_dur = 0
    interruptions: list[dict[str, Any]] = []
    ordered = sorted(segments, key=lambda s: int(s["start_ms"]))

    for idx, seg in enumerate(ordered):
        spk = str(seg.get("speaker", "Unknown"))
        s_ms = int(seg["start_ms"])
        e_ms = int(seg["end_ms"])
        dur = max(0, e_ms - s_ms)
        words = len(_WORD_RE.findall(str(seg.get("text", ""))))
        total_dur += dur
        bucket = stats.setdefault(spk, {"speaker": spk, "duration_ms": 0, "segments": 0, "words": 0, "interruptions": 0})
        bucket["duration_ms"] += dur
        bucket["segments"] += 1
        bucket["words"] += words

        if idx > 0:
            prev = ordered[idx - 1]
            prev_spk = str(prev.get("speaker", "Unknown"))
            prev_end = int(prev["end_ms"])
            overlap = prev_end - s_ms
            if prev_spk != spk and overlap >= overlap_min_ms:
                bucket["interruptions"] += 1
                interruptions.append({
                    "at_ms": s_ms,
                    "interrupted_speaker": prev_spk,
                    "interrupting_speaker": spk,
                    "overlap_ms": overlap,
                })

    ranking = []
    for item in stats.values():
        share = round((item["duration_ms"] / total_dur) * 100.0, 2) if total_dur > 0 else 0.0
        ranking.append({**item, "talk_time_pct": share})
    ranking.sort(key=lambda x: (-x["duration_ms"], x["speaker"]))

    return {
        "total_duration_ms": total_dur,
        "speaker_count": len(ranking),
        "interruption_count": len(interruptions),
        "speakers": ranking,
        "interruptions": interruptions,
    }


def rename_speakers(segments: list[dict[str, Any]], mapping: dict[str, str]) -> dict[str, Any]:
    """Remap speaker labels cleanly across all segments."""
    if not isinstance(segments, list) or not isinstance(mapping, dict):
        raise ValueError("segments must be a list and mapping must be an object")
    out: list[dict[str, Any]] = []
    renamed = 0
    for seg in segments:
        copy_seg = dict(seg)
        spk = str(copy_seg.get("speaker", "Unknown"))
        if spk in mapping:
            copy_seg["speaker"] = str(mapping[spk])
            renamed += 1
        out.append(copy_seg)
    return {"renamed_segments": renamed, "segments": out}


def export_formatted_transcript(
    segments: list[dict[str, Any]],
    fmt: str = "markdown",
    title: str = "Diarized Transcript",
) -> dict[str, Any]:
    """Export diarized segments as Markdown, JSON, or standard SRT captions."""
    if not isinstance(segments, list):
        raise ValueError("segments must be a list")
    if fmt not in ("markdown", "json", "srt"):
        raise ValueError("fmt must be 'markdown', 'json', or 'srt'")

    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, "segments": segments}, ensure_ascii=False, indent=2)}

    if fmt == "srt":
        blocks: list[str] = []
        for idx, seg in enumerate(segments, start=1):
            start_s = _fmt_ms(int(seg["start_ms"]), sep=",")
            end_s = _fmt_ms(int(seg["end_ms"]), sep=",")
            spk = seg.get("speaker", "Unknown")
            blocks.append(f"{idx}\n{start_s} --> {end_s}\n{spk}: {seg.get('text', '')}")
        return {"format": "srt", "rendered": "\n\n".join(blocks)}

    lines = [f"# {title}", ""]
    for seg in segments:
        ts = _fmt_ms(int(seg["start_ms"]), sep=".")[:8]
        lines.append(f"- **[{ts}] {seg.get('speaker', 'Unknown')}**: {seg.get('text', '')}")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "parse_diarized_transcript":
            result = parse_diarized_transcript(payload["content"], str(payload.get("fmt", "auto")))
        elif name == "merge_speaker_turns":
            result = merge_speaker_turns(payload["segments"], int(payload.get("max_gap_ms", 1500)))
        elif name == "analyze_talk_time":
            result = analyze_talk_time(payload["segments"], int(payload.get("overlap_min_ms", 100)))
        elif name == "rename_speakers":
            result = rename_speakers(payload["segments"], payload["mapping"])
        elif name == "export_formatted_transcript":
            result = export_formatted_transcript(
                payload["segments"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Diarized Transcript")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Speaker diarization cleaner and subtitle formatter")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
