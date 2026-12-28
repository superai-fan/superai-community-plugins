"""Word-Timestamp JSON to Balanced SRT/VTT Compiler using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-speech-srt-split"

DANGLING_WORDS = {
    "a", "an", "the", "to", "of", "in", "on", "at", "by", "for", "with", "and", "or", "but",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "words_to_srt",
        "description": "Compile word-level ASR timestamps into balanced, punctuation-aware SRT subtitles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "words": {"type": "array", "items": {"type": "object"}},
                "max_chars_per_line": {"type": "integer", "default": 42},
                "max_lines": {"type": "integer", "default": 2},
                "max_duration_sec": {"type": "number", "default": 5.5},
                "pause_break_sec": {"type": "number", "default": 0.65},
                "include_speaker": {"type": "boolean", "default": False},
            },
            "required": ["words"],
        },
    },
    {
        "name": "words_to_vtt",
        "description": "Compile word-level ASR timestamps into balanced WebVTT subtitles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "words": {"type": "array", "items": {"type": "object"}},
                "max_chars_per_line": {"type": "integer", "default": 42},
                "max_lines": {"type": "integer", "default": 2},
                "max_duration_sec": {"type": "number", "default": 5.5},
                "pause_break_sec": {"type": "number", "default": 0.65},
                "include_speaker": {"type": "boolean", "default": False},
            },
            "required": ["words"],
        },
    },
    {
        "name": "validate_word_timestamps",
        "description": "Validate word timestamp JSON arrays for negative/inverted times, overlaps, and blank tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "words": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["words"],
        },
    },
    {
        "name": "optimize_cue_breaks",
        "description": "Group word-level timestamps into structured subtitle cue dicts with CPS metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "words": {"type": "array", "items": {"type": "object"}},
                "max_chars_per_line": {"type": "integer", "default": 42},
                "max_lines": {"type": "integer", "default": 2},
                "max_duration_sec": {"type": "number", "default": 5.5},
                "pause_break_sec": {"type": "number", "default": 0.65},
                "include_speaker": {"type": "boolean", "default": False},
            },
            "required": ["words"],
        },
    },
]


def _extract_ms(item: dict[str, Any], prefix: str) -> int:
    ms_key = f"{prefix}_ms"
    if ms_key in item:
        return int(round(float(item[ms_key])))
    if prefix in item:
        return int(round(float(item[prefix]) * 1000.0))
    raise ValueError(f"Word entry missing '{prefix}' or '{ms_key}': {item}")


def _normalize_words(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(words, list) or not words:
        raise ValueError("words must be a non-empty list.")
    out: list[dict[str, Any]] = []
    for raw in words:
        token = str(raw.get("word", raw.get("text", ""))).strip()
        if not token:
            continue
        s_ms = _extract_ms(raw, "start")
        e_ms = _extract_ms(raw, "end")
        if e_ms < s_ms:
            e_ms = s_ms + 80
        out.append(
            {
                "word": token,
                "start_ms": max(0, s_ms),
                "end_ms": max(0, e_ms),
                "speaker": str(raw.get("speaker", "")).strip(),
            }
        )
    if not out:
        raise ValueError("No non-empty words found.")
    return out


def _ms_to_ts(ms: int, vtt: bool = False) -> str:
    safe = max(0, int(round(ms)))
    h, rem = divmod(safe, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, millis = divmod(rem, 1000)
    sep = "." if vtt else ","
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{millis:03d}"


def _join_tokens(tokens: list[str]) -> str:
    if not tokens:
        return ""
    out = tokens[0]
    for tok in tokens[1:]:
        is_cjk_pair = bool(re.search(r"[\u4e00-\u9fff]$", out)) and bool(re.match(r"^[\u4e00-\u9fff]", tok))
        is_punct = bool(re.match(r"^[,.;:!?，。；：！？]", tok))
        out += tok if (is_cjk_pair or is_punct) else f" {tok}"
    return out


def _visual_len(text: str) -> int:
    return sum(2 if "\u4e00" <= ch <= "\u9fff" else 1 for ch in text)


def _balance_lines(tokens: list[str], max_chars_per_line: int, max_lines: int) -> str:
    flat = _join_tokens(tokens)
    if max_lines <= 1 or _visual_len(flat) <= max_chars_per_line or len(tokens) < 2:
        return flat
    best_idx = 1
    best_cost = 1e9
    for idx in range(1, len(tokens)):
        left = _join_tokens(tokens[:idx])
        right = _join_tokens(tokens[idx:])
        lw, rw = _visual_len(left), _visual_len(right)
        cost = abs(lw - rw)
        last_tok = tokens[idx - 1]
        if last_tok[-1] in ",.;:!?，。；：！？":
            cost -= 8.0
        clean_last = re.sub(r"[^a-zA-Z]", "", last_tok).lower()
        if clean_last in DANGLING_WORDS:
            cost += 10.0
        if lw > max_chars_per_line:
            cost += (lw - max_chars_per_line) * 4.0
        if rw > max_chars_per_line:
            cost += (rw - max_chars_per_line) * 4.0
        if cost < best_cost:
            best_cost = cost
            best_idx = idx
    return f"{_join_tokens(tokens[:best_idx])}\n{_join_tokens(tokens[best_idx:])}"


def validate_word_timestamps(words: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit raw word timestamp JSON entries for ordering, overlap, and formatting issues."""
    if not isinstance(words, list) or not words:
        raise ValueError("words must be a non-empty list.")
    issues: list[dict[str, Any]] = []
    prev_end = -1

    for idx, raw in enumerate(words, start=1):
        token = str(raw.get("word", raw.get("text", ""))).strip()
        if not token:
            issues.append({"index": idx, "severity": "warning", "code": "blank_word", "detail": "Empty word token."})
        try:
            s_ms = _extract_ms(raw, "start")
            e_ms = _extract_ms(raw, "end")
        except ValueError as exc:
            issues.append({"index": idx, "severity": "error", "code": "missing_timestamp", "detail": str(exc)})
            continue
        if s_ms < 0 or e_ms < 0:
            issues.append({"index": idx, "severity": "error", "code": "negative_time", "detail": f"{s_ms}..{e_ms}ms"})
        if e_ms < s_ms:
            issues.append({"index": idx, "severity": "error", "code": "inverted_time", "detail": f"{s_ms}..{e_ms}ms"})
        if prev_end >= 0 and s_ms < prev_end - 5:
            issues.append({"index": idx, "severity": "warning", "code": "word_overlap", "detail": f"overlap={prev_end - s_ms}ms"})
        elif prev_end >= 0 and s_ms - prev_end > 4000:
            issues.append({"index": idx, "severity": "info", "code": "long_gap", "detail": f"gap={s_ms - prev_end}ms"})
        prev_end = max(prev_end, e_ms)

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "word_count": len(words),
        "error_count": err_count,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "passed": err_count == 0,
        "issues": issues,
    }


def optimize_cue_breaks(
    words: list[dict[str, Any]],
    max_chars_per_line: int = 42,
    max_lines: int = 2,
    max_duration_sec: float = 5.5,
    pause_break_sec: float = 0.65,
    include_speaker: bool = False,
) -> dict[str, Any]:
    """Group word timestamps into balanced subtitle cues with CPS metrics."""
    norm = _normalize_words(words)
    max_total_chars = max_chars_per_line * max(1, max_lines)
    max_dur_ms = int(round(max_duration_sec * 1000.0))
    pause_ms = int(round(pause_break_sec * 1000.0))

    cues: list[dict[str, Any]] = []
    bucket: list[dict[str, Any]] = []

    def flush() -> None:
        if not bucket:
            return
        toks = [w["word"] for w in bucket]
        text = _balance_lines(toks, max_chars_per_line=max_chars_per_line, max_lines=max_lines)
        speaker = bucket[0]["speaker"]
        if include_speaker and speaker:
            text = f"{speaker}: {text}"
        s_ms = bucket[0]["start_ms"]
        e_ms = max(s_ms + 300, bucket[-1]["end_ms"])
        dur_sec = (e_ms - s_ms) / 1000.0
        chars = len(re.sub(r"\s+", "", text))
        cues.append(
            {
                "index": len(cues) + 1,
                "start_ms": s_ms,
                "end_ms": e_ms,
                "duration_sec": round(dur_sec, 3),
                "cps": round(chars / max(0.001, dur_sec), 2),
                "word_count": len(bucket),
                "text": text,
            }
        )
        bucket.clear()

    for w in norm:
        if bucket:
            prev = bucket[-1]
            gap = w["start_ms"] - prev["end_ms"]
            cand_text = _join_tokens([b["word"] for b in bucket] + [w["word"]])
            cand_dur = w["end_ms"] - bucket[0]["start_ms"]
            speaker_changed = bool(w["speaker"] and prev["speaker"] and w["speaker"] != prev["speaker"])
            sentence_ended = prev["word"].endswith((".", "!", "?", "。", "！", "？"))
            if (
                speaker_changed
                or gap >= pause_ms
                or sentence_ended
                or _visual_len(cand_text) > max_total_chars
                or cand_dur > max_dur_ms
            ):
                flush()
        bucket.append(w)
    flush()

    max_cps = max((c["cps"] for c in cues), default=0.0)
    return {
        "word_count": len(norm),
        "cue_count": len(cues),
        "max_cps": round(max_cps, 2),
        "cues": cues,
    }


def words_to_srt(
    words: list[dict[str, Any]],
    max_chars_per_line: int = 42,
    max_lines: int = 2,
    max_duration_sec: float = 5.5,
    pause_break_sec: float = 0.65,
    include_speaker: bool = False,
) -> dict[str, Any]:
    """Compile word-level timestamps into balanced SRT subtitle text."""
    built = optimize_cue_breaks(
        words,
        max_chars_per_line=max_chars_per_line,
        max_lines=max_lines,
        max_duration_sec=max_duration_sec,
        pause_break_sec=pause_break_sec,
        include_speaker=include_speaker,
    )
    rendered = "\n\n".join(
        f"{c['index']}\n{_ms_to_ts(c['start_ms'])} --> {_ms_to_ts(c['end_ms'])}\n{c['text']}"
        for c in built["cues"]
    ) + "\n"
    return {
        "format": "srt",
        "cue_count": built["cue_count"],
        "max_cps": built["max_cps"],
        "content": rendered,
    }


def words_to_vtt(
    words: list[dict[str, Any]],
    max_chars_per_line: int = 42,
    max_lines: int = 2,
    max_duration_sec: float = 5.5,
    pause_break_sec: float = 0.65,
    include_speaker: bool = False,
) -> dict[str, Any]:
    """Compile word-level timestamps into balanced WebVTT subtitle text."""
    built = optimize_cue_breaks(
        words,
        max_chars_per_line=max_chars_per_line,
        max_lines=max_lines,
        max_duration_sec=max_duration_sec,
        pause_break_sec=pause_break_sec,
        include_speaker=include_speaker,
    )
    blocks = ["WEBVTT"]
    blocks.extend(
        f"{_ms_to_ts(c['start_ms'], vtt=True)} --> {_ms_to_ts(c['end_ms'], vtt=True)}\n{c['text']}"
        for c in built["cues"]
    )
    return {
        "format": "vtt",
        "cue_count": built["cue_count"],
        "max_cps": built["max_cps"],
        "content": "\n\n".join(blocks) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for speech-srt-split."""
    args = arguments or {}
    if name == "words_to_srt":
        return words_to_srt(**args)
    if name == "words_to_vtt":
        return words_to_vtt(**args)
    if name == "validate_word_timestamps":
        return validate_word_timestamps(**args)
    if name == "optimize_cue_breaks":
        return optimize_cue_breaks(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Word-Timestamp JSON to SRT/VTT Compiler CLI")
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
