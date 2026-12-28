"""Speech Disfluency, Pace & Clarity Scorer using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-speech-filler-stat"

EN_FILLERS = (
    "you know",
    "i mean",
    "sort of",
    "kind of",
    "basically",
    "literally",
    "actually",
    "like",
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
    "那个",
    "这个",
    "嗯嗯",
    "呃",
    "嗯",
    "啊",
    "然后",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_disfluencies",
        "description": "Count bilingual EN/ZH filler words, stutters, repeated bigrams, and filler density.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "duration_sec": {"type": "number"},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "analyze_pace_variance",
        "description": "Analyze segment-by-segment WPM/CPM speaking pace, burst variance, and outlier segments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "segments": {
                    "type": "array",
                    "description": "List of {start_sec, end_sec, text} dicts.",
                    "items": {"type": "object"},
                },
                "rush_wpm": {"type": "number", "default": 190.0},
                "slow_wpm": {"type": "number", "default": 100.0},
            },
            "required": ["segments"],
        },
    },
    {
        "name": "score_speech_clarity",
        "description": "Compute a 0-100 speech clarity scorecard with grade and actionable coaching tips.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "duration_sec": {"type": "number"},
                "max_sentence_words": {"type": "integer", "default": 28},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "compare_rehearsals",
        "description": "Compare two rehearsal transcripts showing filler density, stutter, and clarity deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_transcript": {"type": "string"},
                "revised_transcript": {"type": "string"},
                "baseline_duration_sec": {"type": "number"},
                "revised_duration_sec": {"type": "number"},
            },
            "required": ["baseline_transcript", "revised_transcript"],
        },
    },
]


def _count_units(text: str) -> tuple[int, int]:
    en_words = len(re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?", text))
    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    return en_words, cjk_chars


def analyze_disfluencies(
    transcript: str,
    duration_sec: float | None = None,
) -> dict[str, Any]:
    """Measure EN/ZH filler words, repeated-word stutters, and repeated bigrams."""
    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("transcript must be a non-empty string.")
    en_words, cjk_chars = _count_units(transcript)
    total_units = max(1, en_words + cjk_chars)

    filler_counts: Counter[str] = Counter()
    working = transcript
    for term in sorted(EN_FILLERS, key=len, reverse=True):
        pat = rf"(?i)\b{re.escape(term)}\b"
        hits = re.findall(pat, working)
        if hits:
            filler_counts[term] += len(hits)
            working = re.sub(pat, " ", working)
    for term in sorted(ZH_FILLERS, key=len, reverse=True):
        hits = re.findall(re.escape(term), working)
        if hits:
            filler_counts[term] += len(hits)
            working = working.replace(term, " ")

    total_fillers = sum(filler_counts.values())
    cleaned_for_stutter = re.sub(r"\s+", " ", working).strip()
    word_stutters = re.findall(r"(?i)\b([a-z]{1,12})\s+\1\b", cleaned_for_stutter)
    bigram_stutters = re.findall(r"(?i)\b([a-z]+\s+[a-z]+)\s+\1\b", cleaned_for_stutter)
    cjk_stutters = re.findall(r"([\u4e00-\u9fff]{1,2})\s+\1", transcript)
    stutter_total = len(word_stutters) + len(bigram_stutters) + len(cjk_stutters)

    per_100 = total_fillers / total_units * 100.0
    per_min = (total_fillers / (duration_sec / 60.0)) if (duration_sec and duration_sec > 0) else None
    top_fillers = [{"term": k, "count": v} for k, v in filler_counts.most_common(10)]

    return {
        "en_word_count": en_words,
        "cjk_char_count": cjk_chars,
        "total_units": total_units,
        "total_fillers": total_fillers,
        "filler_pct_per_100": round(per_100, 2),
        "fillers_per_min": round(per_min, 2) if per_min is not None else None,
        "stutter_count": stutter_total,
        "repeated_words": [w.lower() for w in word_stutters],
        "repeated_bigrams": [b.lower() for b in bigram_stutters],
        "top_fillers": top_fillers,
    }


def analyze_pace_variance(
    segments: list[dict[str, Any]],
    rush_wpm: float = 190.0,
    slow_wpm: float = 100.0,
) -> dict[str, Any]:
    """Evaluate speaking pace stability across timed transcript segments."""
    if not segments:
        raise ValueError("segments must be a non-empty list.")
    rates: list[float] = []
    rush_segments: list[dict[str, Any]] = []
    slow_segments: list[dict[str, Any]] = []

    for idx, seg in enumerate(segments, start=1):
        start = float(seg["start_sec"])
        end = float(seg["end_sec"])
        dur = end - start
        if dur <= 0.1:
            continue
        text = str(seg.get("text", ""))
        en_w, cjk = _count_units(text)
        equiv_words = en_w + (cjk / 1.6)
        wpm = equiv_words / (dur / 60.0)
        rates.append(wpm)
        if wpm > rush_wpm:
            rush_segments.append({"segment": idx, "start_sec": start, "wpm": round(wpm, 1)})
        elif wpm < slow_wpm:
            slow_segments.append({"segment": idx, "start_sec": start, "wpm": round(wpm, 1)})

    if not rates:
        raise ValueError("No segments with valid positive duration (>0.1s).")
    mean_wpm = sum(rates) / len(rates)
    variance = sum((r - mean_wpm) ** 2 for r in rates) / len(rates)
    std_wpm = math.sqrt(variance)
    cv = (std_wpm / mean_wpm) if mean_wpm > 0 else 0.0

    return {
        "segment_count": len(rates),
        "avg_wpm": round(mean_wpm, 1),
        "min_wpm": round(min(rates), 1),
        "max_wpm": round(max(rates), 1),
        "std_wpm": round(std_wpm, 1),
        "variation_coeff": round(cv, 3),
        "rush_segments": rush_segments,
        "slow_segments": slow_segments,
        "pacing_status": "steady" if cv <= 0.2 else "uneven_bursts",
    }


def score_speech_clarity(
    transcript: str,
    duration_sec: float | None = None,
    max_sentence_words: int = 28,
) -> dict[str, Any]:
    """Generate a 0-100 clarity scorecard with grade and coaching recommendations."""
    disf = analyze_disfluencies(transcript, duration_sec=duration_sec)
    sentences = [s.strip() for s in re.split(r"[.!?。！？]+", transcript) if s.strip()]
    sent_lengths = []
    for sent in sentences:
        ew, cc = _count_units(sent)
        sent_lengths.append(ew + cc / 1.6)
    avg_sent = sum(sent_lengths) / max(1, len(sent_lengths))
    long_sents = sum(1 for ln in sent_lengths if ln > max_sentence_words)

    score = 100.0
    score -= min(40.0, disf["filler_pct_per_100"] * 3.8)
    score -= min(25.0, disf["stutter_count"] * 5.0)
    score -= min(20.0, long_sents * 4.5)
    score = max(0.0, round(score, 1))

    if score >= 88.0:
        grade = "A"
    elif score >= 75.0:
        grade = "B"
    elif score >= 60.0:
        grade = "C"
    else:
        grade = "D"

    tips: list[str] = []
    if disf["filler_pct_per_100"] >= 3.0 and disf["top_fillers"]:
        top_term = disf["top_fillers"][0]["term"]
        tips.append(f"Reduce filler word '{top_term}' by pausing silently instead.")
    if disf["stutter_count"] > 0:
        tips.append("Slow slightly at phrase openings to cut word/bigram repetitions.")
    if long_sents > 0:
        tips.append(f"Split {long_sents} long sentence(s) (> {max_sentence_words} words) for cleaner breath pacing.")
    if not tips:
        tips.append("Strong vocal clarity; maintain current pacing and pause discipline.")

    return {
        "clarity_score": score,
        "grade": grade,
        "sentence_count": len(sentences),
        "avg_sentence_units": round(avg_sent, 1),
        "long_sentence_count": long_sents,
        "disfluencies": disf,
        "coaching_tips": tips,
    }


def compare_rehearsals(
    baseline_transcript: str,
    revised_transcript: str,
    baseline_duration_sec: float | None = None,
    revised_duration_sec: float | None = None,
) -> dict[str, Any]:
    """Compare two rehearsal takes to quantify filler and clarity improvements."""
    base = score_speech_clarity(baseline_transcript, duration_sec=baseline_duration_sec)
    rev = score_speech_clarity(revised_transcript, duration_sec=revised_duration_sec)
    score_delta = round(rev["clarity_score"] - base["clarity_score"], 1)
    filler_delta = round(
        rev["disfluencies"]["filler_pct_per_100"] - base["disfluencies"]["filler_pct_per_100"], 2
    )
    stutter_delta = rev["disfluencies"]["stutter_count"] - base["disfluencies"]["stutter_count"]
    return {
        "baseline_score": base["clarity_score"],
        "revised_score": rev["clarity_score"],
        "score_delta": score_delta,
        "filler_pct_delta": filler_delta,
        "stutter_delta": stutter_delta,
        "improved": score_delta > 0.0,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for speech-filler-stat."""
    args = arguments or {}
    if name == "analyze_disfluencies":
        return analyze_disfluencies(**args)
    if name == "analyze_pace_variance":
        return analyze_pace_variance(**args)
    if name == "score_speech_clarity":
        return score_speech_clarity(**args)
    if name == "compare_rehearsals":
        return compare_rehearsals(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Speech Disfluency, Pace & Clarity Scorer CLI")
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
