"""Meeting Transcript Diarizer & Cleaner using only Python 3.12 stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-transcript-diarizer"

EN_FILLERS = (
    "you know",
    "i mean",
    "sort of",
    "kind of",
    "basically",
    "actually",
    "literally",
    "um",
    "uh",
    "er",
    "ah",
    "hmm",
)

ZH_FILLERS = (
    "就是说",
    "然后呢",
    "怎么说呢",
    "对对对",
    "那个",
    "这个",
    "嗯嗯",
    "呃",
    "嗯",
    "啊",
)

EN_ACTION_PATTERNS = (
    r"\b(?:i'll|i will|we'll|we will|will)\s+(?P<task>[^.!?;\n]{6,})",
    r"\b(?:please|can you|could you|need to|needs to|must|should)\s+(?P<task>[^.!?;\n]{6,})",
    r"\baction(?:\s+item)?\s*[:\-]\s*(?P<task>[^.!?\n]{4,})",
    r"\btodo\s*[:\-]\s*(?P<task>[^.!?\n]{4,})",
)

ZH_ACTION_PATTERNS = (
    r"(?:待办|行动项|TODO)\s*[:：\-]\s*(?P<task>[^。！？\n]{4,})",
    r"(?:麻烦|请|需要|负责|记得|务必)\s*(?P<task>[^。！？\n]{4,})",
    r"(?:我来|我会|我去|我们这周|本周内|下周前)\s*(?P<task>[^。！？\n]{4,})",
)

DEADLINE_PATTERN = (
    r"(?:\bby\s+(?:eod|eow|tomorrow|tonight|monday|tuesday|wednesday|thursday|friday|"
    r"saturday|sunday|next\s+week|\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2})"
    r"|(?:今天|明天|后天|本周|下周|周五前|月底前|截止|\d{1,2}月\d{1,2}日|\d{4}-\d{2}-\d{2}))"
)

URGENT_PATTERN = r"\b(?:urgent|asap|critical|blocker|immediately|p0|p1)\b|紧急|加急|马上|立刻|阻塞"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "clean_transcript",
        "description": "Clean filler words, stutters, glossary terms, and merge consecutive same-speaker turns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "glossary": {"type": "object", "description": "Mapping of variant term -> canonical term."},
                "max_merge_gap_sec": {"type": "number", "default": 4.0},
                "remove_fillers": {"type": "boolean", "default": True},
                "collapse_stutters": {"type": "boolean", "default": True},
                "output_format": {"type": "string", "enum": ["text", "markdown", "srt"], "default": "markdown"},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "analyze_speakers",
        "description": "Compute per-speaker talk ratio, speaking pace, turns, overlaps, and interruption stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "rapid_turn_gap_sec": {"type": "number", "default": 0.4},
                "speaker_aliases": {"type": "object"},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "extract_action_items",
        "description": "Extract timestamped bilingual action items with owner, deadline hint, and priority.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "speaker_aliases": {"type": "object"},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "process_meeting_transcript",
        "description": "Run full clean + speaker analytics + action-item extraction pipeline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "glossary": {"type": "object"},
                "speaker_aliases": {"type": "object"},
                "max_merge_gap_sec": {"type": "number", "default": 4.0},
                "output_format": {"type": "string", "enum": ["text", "markdown", "srt"], "default": "markdown"},
            },
            "required": ["transcript"],
        },
    },
]


def _parse_timestamp(raw: str) -> float:
    cleaned = raw.strip().replace(",", ".")
    parts = cleaned.split(":")
    if len(parts) == 3:
        hours, mins, secs = int(parts[0]), int(parts[1]), float(parts[2])
        return round(hours * 3600.0 + mins * 60.0 + secs, 3)
    if len(parts) == 2:
        mins, secs = int(parts[0]), float(parts[1])
        return round(mins * 60.0 + secs, 3)
    return round(float(cleaned), 3)


def _format_ts(seconds: float, srt: bool = False) -> str:
    safe = max(0.0, seconds)
    total_ms = int(round(safe * 1000.0))
    hours = total_ms // 3_600_000
    rem = total_ms % 3_600_000
    mins = rem // 60_000
    rem = rem % 60_000
    secs = rem // 1000
    ms = rem % 1000
    if srt:
        return f"{hours:02d}:{mins:02d}:{secs:02d},{ms:03d}"
    return f"{hours:02d}:{mins:02d}:{secs:02d}"


def _count_tokens(text: str) -> tuple[int, int]:
    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin_words = len(re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?", text))
    return latin_words, cjk_chars


def _estimate_duration(text: str) -> float:
    words, cjk = _count_tokens(text)
    est = words / 2.4 + cjk / 4.2
    return round(max(1.2, est), 3)


def _normalize_speaker(name: str, aliases: dict[str, str] | None = None) -> str:
    stripped = re.sub(r"\s+", " ", name.strip())
    if not aliases:
        return stripped
    lowered = stripped.lower()
    for src, target in aliases.items():
        if src.strip().lower() == lowered:
            return target.strip()
    return stripped


def parse_transcript(
    transcript: str,
    speaker_aliases: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Parse timestamped or plain speaker-labeled ASR transcript text into segments."""
    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("transcript must be a non-empty string.")

    segments: list[dict[str, Any]] = []
    ts_token = r"\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?"
    range_pat = rf"^\s*\[?(?P<start>{ts_token})\s*(?:-|-->|~|to)\s*(?P<end>{ts_token})\]?\s+(?P<speaker>[^:\uff1a\n]{{1,40}})\s*[:\uff1a]\s*(?P<text>.+)$"
    single_pat = rf"^\s*\[?(?P<start>{ts_token})\]?\s+(?P<speaker>[^:\uff1a\n]{{1,40}})\s*[:\uff1a]\s*(?P<text>.+)$"
    paren_pat = rf"^\s*(?P<speaker>[^(\uff08:\uff1a\n]{{1,40}})\s*[\(\uff08](?P<start>{ts_token})(?:\s*(?:-|-->|~)\s*(?P<end>{ts_token}))?[\)\uff09]\s*[:\uff1a]\s*(?P<text>.+)$"
    plain_pat = r"^\s*(?P<speaker>[A-Za-z\u4e00-\u9fff][A-Za-z0-9_\-\s\u4e00-\u9fff]{0,28})\s*[:\uff1a]\s*(?P<text>.+)$"

    cursor = 0.0
    for raw_line in transcript.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = re.match(range_pat, line)
        if match:
            start = _parse_timestamp(match.group("start"))
            end = _parse_timestamp(match.group("end"))
            if end < start:
                end = start
            speaker = _normalize_speaker(match.group("speaker"), speaker_aliases)
            text = match.group("text").strip()
            segments.append({"start": start, "end": end, "speaker": speaker, "text": text})
            cursor = max(cursor, end)
            continue
        match = re.match(paren_pat, line)
        if match:
            start = _parse_timestamp(match.group("start"))
            text = match.group("text").strip()
            end_raw = match.group("end")
            end = _parse_timestamp(end_raw) if end_raw else round(start + _estimate_duration(text), 3)
            speaker = _normalize_speaker(match.group("speaker"), speaker_aliases)
            segments.append({"start": start, "end": max(start, end), "speaker": speaker, "text": text})
            cursor = max(cursor, end)
            continue
        match = re.match(single_pat, line)
        if match:
            start = _parse_timestamp(match.group("start"))
            text = match.group("text").strip()
            end = round(start + _estimate_duration(text), 3)
            speaker = _normalize_speaker(match.group("speaker"), speaker_aliases)
            segments.append({"start": start, "end": end, "speaker": speaker, "text": text})
            cursor = max(cursor, end)
            continue
        match = re.match(plain_pat, line)
        if match:
            text = match.group("text").strip()
            start = round(cursor, 3)
            end = round(start + _estimate_duration(text), 3)
            speaker = _normalize_speaker(match.group("speaker"), speaker_aliases)
            segments.append({"start": start, "end": end, "speaker": speaker, "text": text})
            cursor = end
            continue
        if segments:
            segments[-1]["text"] = f"{segments[-1]['text']} {line}".strip()
            segments[-1]["end"] = max(
                segments[-1]["end"],
                round(segments[-1]["start"] + _estimate_duration(segments[-1]["text"]), 3),
            )
            cursor = max(cursor, segments[-1]["end"])
        else:
            start = round(cursor, 3)
            end = round(start + _estimate_duration(line), 3)
            segments.append({"start": start, "end": end, "speaker": "Unknown", "text": line})
            cursor = end

    if not segments:
        raise ValueError("No utterances could be parsed from transcript.")
    return segments


def _clean_utterance_text(
    text: str,
    glossary: dict[str, str] | None = None,
    remove_fillers: bool = True,
    collapse_stutters: bool = True,
) -> tuple[str, int, int]:
    working = text.strip()
    fillers_removed = 0
    glossary_hits = 0

    if remove_fillers:
        for filler in sorted(EN_FILLERS, key=len, reverse=True):
            pat = rf"(?i)(?:^|(?<=[\s,;:.!?]))\b{re.escape(filler)}\b(?:\s*[,])?\s*"
            working, count = re.subn(pat, " ", working)
            fillers_removed += count
        for filler in sorted(ZH_FILLERS, key=len, reverse=True):
            pat = rf"{re.escape(filler)}[，,、]?\s*"
            working, count = re.subn(pat, "", working)
            fillers_removed += count

    if collapse_stutters:
        working = re.sub(r"(?i)\b([a-z]+)(?:\s+\1\b)+", r"\1", working)
        working = re.sub(r"([\u4e00-\u9fff]{1,2})\s+\1", r"\1", working)

    if glossary:
        for variant in sorted(glossary.keys(), key=len, reverse=True):
            canonical = glossary[variant]
            if re.search(r"[\u4e00-\u9fff]", variant):
                working, count = re.subn(re.escape(variant), canonical, working)
            else:
                pat = rf"(?i)\b{re.escape(variant)}\b"
                working, count = re.subn(pat, canonical, working)
            glossary_hits += count

    working = re.sub(r"\s+", " ", working)
    working = re.sub(r"\s+([,.;:!?，。！？；：])", r"\1", working)
    working = re.sub(r"^[,.;:\uff0c\u3002\uff1b\uff1a\s]+", "", working).strip()
    if working and re.match(r"^[a-z]", working):
        working = working[0].upper() + working[1:]
    return working, fillers_removed, glossary_hits


def _merge_same_speaker(
    segments: list[dict[str, Any]],
    max_merge_gap_sec: float = 4.0,
) -> tuple[list[dict[str, Any]], int]:
    merged: list[dict[str, Any]] = []
    merge_count = 0
    for seg in segments:
        if not seg["text"]:
            continue
        if (
            merged
            and merged[-1]["speaker"] == seg["speaker"]
            and (seg["start"] - merged[-1]["end"]) <= max_merge_gap_sec
        ):
            sep = "" if (
                re.search(r"[\u4e00-\u9fff]$", merged[-1]["text"])
                and re.match(r"^[\u4e00-\u9fff]", seg["text"])
            ) else " "
            merged[-1]["text"] = f"{merged[-1]['text']}{sep}{seg['text']}".strip()
            merged[-1]["end"] = max(merged[-1]["end"], seg["end"])
            merge_count += 1
        else:
            merged.append(dict(seg))
    return merged, merge_count


def format_transcript(segments: list[dict[str, Any]], output_format: str = "markdown") -> str:
    """Render structured transcript segments as text, markdown, or SRT."""
    if output_format == "text":
        return "\n".join(
            f"[{_format_ts(s['start'])} - {_format_ts(s['end'])}] {s['speaker']}: {s['text']}"
            for s in segments
        )
    if output_format == "markdown":
        return "\n".join(
            f"- **[{_format_ts(s['start'])}]** **{s['speaker']}**: {s['text']}"
            for s in segments
        )
    if output_format == "srt":
        blocks: list[str] = []
        for idx, seg in enumerate(segments, start=1):
            start_ts = _format_ts(seg["start"], srt=True)
            end_ts = _format_ts(max(seg["start"] + 0.5, seg["end"]), srt=True)
            blocks.append(f"{idx}\n{start_ts} --> {end_ts}\n{seg['speaker']}: {seg['text']}")
        return "\n\n".join(blocks)
    raise ValueError(f"Unsupported output_format: {output_format}")


def clean_transcript(
    transcript: str,
    glossary: dict[str, str] | None = None,
    speaker_aliases: dict[str, str] | None = None,
    max_merge_gap_sec: float = 4.0,
    remove_fillers: bool = True,
    collapse_stutters: bool = True,
    output_format: str = "markdown",
) -> dict[str, Any]:
    """Clean ASR transcript text and merge consecutive same-speaker turns."""
    raw_segments = parse_transcript(transcript, speaker_aliases=speaker_aliases)
    cleaned_segments: list[dict[str, Any]] = []
    total_fillers = 0
    total_glossary = 0
    dropped = 0

    for seg in raw_segments:
        text, f_count, g_count = _clean_utterance_text(
            seg["text"],
            glossary=glossary,
            remove_fillers=remove_fillers,
            collapse_stutters=collapse_stutters,
        )
        total_fillers += f_count
        total_glossary += g_count
        if not text:
            dropped += 1
            continue
        cleaned_segments.append(
            {"start": seg["start"], "end": seg["end"], "speaker": seg["speaker"], "text": text}
        )

    merged_segments, merged_count = _merge_same_speaker(cleaned_segments, max_merge_gap_sec=max_merge_gap_sec)
    formatted = format_transcript(merged_segments, output_format=output_format)
    return {
        "segments": merged_segments,
        "formatted": formatted,
        "output_format": output_format,
        "stats": {
            "raw_segments": len(raw_segments),
            "output_segments": len(merged_segments),
            "fillers_removed": total_fillers,
            "glossary_replacements": total_glossary,
            "merged_turns": merged_count,
            "dropped_empty_segments": dropped,
        },
    }


def analyze_speakers(
    transcript: str,
    rapid_turn_gap_sec: float = 0.4,
    speaker_aliases: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Compute speaking duration, talk ratios, pace, overlaps, and interruption stats."""
    segments = parse_transcript(transcript, speaker_aliases=speaker_aliases)
    per_speaker: dict[str, dict[str, Any]] = {}
    interruption_events: list[dict[str, Any]] = []

    prev: dict[str, Any] | None = None
    for seg in segments:
        spk = seg["speaker"]
        entry = per_speaker.setdefault(
            spk,
            {
                "speaker": spk,
                "utterances": 0,
                "duration_sec": 0.0,
                "word_count": 0,
                "cjk_char_count": 0,
                "interruptions_initiated": 0,
                "times_interrupted": 0,
            },
        )
        dur = max(0.2, seg["end"] - seg["start"])
        words, cjk = _count_tokens(seg["text"])
        entry["utterances"] += 1
        entry["duration_sec"] += dur
        entry["word_count"] += words
        entry["cjk_char_count"] += cjk

        if prev is not None and prev["speaker"] != spk:
            gap = round(seg["start"] - prev["end"], 3)
            if gap < 0.0:
                kind = "overlap"
            elif gap <= rapid_turn_gap_sec:
                kind = "rapid_cut_in"
            else:
                kind = ""
            if kind:
                entry["interruptions_initiated"] += 1
                per_speaker[prev["speaker"]]["times_interrupted"] += 1
                interruption_events.append(
                    {
                        "timestamp": _format_ts(seg["start"]),
                        "kind": kind,
                        "gap_sec": gap,
                        "interrupter": spk,
                        "interrupted": prev["speaker"],
                    }
                )
        prev = seg

    total_duration = sum(v["duration_sec"] for v in per_speaker.values())
    ranked: list[dict[str, Any]] = []
    for data in per_speaker.values():
        dur = data["duration_sec"]
        talk_ratio = (dur / total_duration * 100.0) if total_duration > 0 else 0.0
        mins = dur / 60.0
        units = data["word_count"] + data["cjk_char_count"]
        ranked.append(
            {
                "speaker": data["speaker"],
                "utterances": data["utterances"],
                "duration_sec": round(dur, 2),
                "talk_ratio_pct": round(talk_ratio, 2),
                "word_count": data["word_count"],
                "cjk_char_count": data["cjk_char_count"],
                "pace_units_per_min": round(units / mins, 1) if mins > 0 else 0.0,
                "interruptions_initiated": data["interruptions_initiated"],
                "times_interrupted": data["times_interrupted"],
            }
        )
    ranked.sort(key=lambda item: item["duration_sec"], reverse=True)

    return {
        "speaker_count": len(ranked),
        "total_duration_sec": round(total_duration, 2),
        "speakers": ranked,
        "interruption_count": len(interruption_events),
        "interruption_events": interruption_events,
    }


def extract_action_items(
    transcript: str,
    speaker_aliases: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Extract timestamped bilingual action items with owner and deadline hints."""
    segments = parse_transcript(transcript, speaker_aliases=speaker_aliases)
    items: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    for seg in segments:
        text = seg["text"]
        matched_tasks: list[str] = []
        for pattern in EN_ACTION_PATTERNS:
            for hit in re.finditer(pattern, text, flags=re.IGNORECASE):
                matched_tasks.append(hit.group(0).strip())
        for pattern in ZH_ACTION_PATTERNS:
            for hit in re.finditer(pattern, text):
                matched_tasks.append(hit.group(0).strip())

        for task in matched_tasks:
            norm_key = re.sub(r"\s+", " ", task.lower())[:80]
            if norm_key in seen_keys:
                continue
            seen_keys.add(norm_key)
            deadline_hit = re.search(DEADLINE_PATTERN, task, flags=re.IGNORECASE)
            if not deadline_hit:
                deadline_hit = re.search(DEADLINE_PATTERN, text, flags=re.IGNORECASE)
            is_urgent = bool(re.search(URGENT_PATTERN, text, flags=re.IGNORECASE))
            items.append(
                {
                    "timestamp": _format_ts(seg["start"]),
                    "start_sec": seg["start"],
                    "owner": seg["speaker"],
                    "task": task.strip(" ,;。，"),
                    "deadline_hint": deadline_hit.group(0) if deadline_hit else None,
                    "priority": "high" if is_urgent else "normal",
                }
            )

    return {"count": len(items), "action_items": items}


def process_meeting_transcript(
    transcript: str,
    glossary: dict[str, str] | None = None,
    speaker_aliases: dict[str, str] | None = None,
    max_merge_gap_sec: float = 4.0,
    output_format: str = "markdown",
) -> dict[str, Any]:
    """Run cleaning, speaker analysis, and action-item extraction in one call."""
    cleaned = clean_transcript(
        transcript,
        glossary=glossary,
        speaker_aliases=speaker_aliases,
        max_merge_gap_sec=max_merge_gap_sec,
        output_format=output_format,
    )
    cleaned_text = format_transcript(cleaned["segments"], output_format="text")
    speakers = analyze_speakers(cleaned_text)
    actions = extract_action_items(cleaned_text)
    return {
        "cleaned": cleaned,
        "speakers": speakers,
        "action_items": actions,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for transcript-diarizer."""
    args = arguments or {}
    if name == "clean_transcript":
        return clean_transcript(**args)
    if name == "analyze_speakers":
        return analyze_speakers(**args)
    if name == "extract_action_items":
        return extract_action_items(**args)
    if name == "process_meeting_transcript":
        return process_meeting_transcript(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Meeting Transcript Diarizer & Cleaner CLI")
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
