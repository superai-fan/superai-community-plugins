"""Podcast Chapter Cut — timestamped transcript chapter segmenter & highlight picker.

Pure Python 3.12 stdlib only. Supports English and Chinese transcripts.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-podcast-chapter-cut"

LINE_TS_RE = re.compile(
    r"^\s*(?:\[(\d{1,2}):(\d{2})(?::(\d{2}))?\]|(\d{1,2}):(\d{2})(?::(\d{2}))?)\s*(?:[-–—]\s*)?(.*)$"
)
SPEAKER_RE = re.compile(r"^([A-Za-z\u4e00-\u9fff][A-Za-z0-9\u4e00-\u9fff _.-]{0,24})[:：]\s*(.+)$")
TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9'-]{1,}|[\u4e00-\u9fff]{2,}")

STOP_WORDS = frozenset({
    "the", "and", "for", "that", "this", "with", "from", "have", "what", "when",
    "where", "which", "about", "there", "their", "would", "could", "should", "been",
    "into", "your", "just", "like", "know", "yeah", "okay", "very", "really", "also",
    "some", "more", "than", "then", "they", "them", "were", "will", "here", "make",
    "going", "think", "right", "well", "over", "after", "before", "because", "today",
    "我们", "你们", "他们", "这个", "那个", "然后", "就是", "因为", "所以", "可以",
    "其实", "非常", "如果", "但是", "还是", "没有", "一个", "一些", "已经", "这样",
})

TRANSITION_CUES = (
    "next up", "moving on", "let's talk about", "lets talk about", "switching gears",
    "another topic", "final question", "wrapping up", "to summarize", "in conclusion",
    "part two", "second point", "third point", "now let's", "turning to",
    "接下来", "第二个", "第三个", "另一方面", "最后", "总结一下", "回到", "换个话题", "下面我们",
)

HOOK_CUES = (
    "secret", "mistake", "lesson", "surprising", "percent", "million", "billion",
    "why", "how", "biggest", "never", "always", "key takeaway", "truth", "myth",
    "关键", "误区", "秘密", "教训", "为什么", "核心", "最重要", "数据", "增长", "第一",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "segment_chapters",
        "description": "Segment a timestamped podcast transcript into chapters using lexical topic-shift scoring, transition cues, and pause gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"description": "Timestamped text transcript or list of {start_s, text, speaker?} objects."},
                "min_chapter_seconds": {"type": "number", "description": "Minimum duration between chapters (default 60)."},
                "max_chapters": {"type": "integer", "description": "Maximum number of chapters to emit (default 12)."},
                "sensitivity": {"type": "number", "description": "Topic-shift sensitivity 0.1..1.0 (default 0.55)."},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "generate_show_notes",
        "description": "Generate Markdown show notes, YouTube-compatible chapter timestamps, and bullet takeaways from a transcript.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "transcript": {},
                "summary": {"type": "string"},
                "min_chapter_seconds": {"type": "number"},
                "max_chapters": {"type": "integer"},
            },
            "required": ["title", "transcript"],
        },
    },
    {
        "name": "pick_clip_highlights",
        "description": "Identify top short-form highlight clip candidates from a timestamped transcript.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {},
                "target_duration_s": {"type": "number", "description": "Target clip length in seconds (default 45)."},
                "max_clips": {"type": "integer", "description": "Number of clip picks to return (default 3)."},
            },
            "required": ["transcript"],
        },
    },
]


def _format_ts(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def _parse_transcript(transcript: Any) -> list[dict[str, Any]]:
    if isinstance(transcript, list):
        entries = []
        for item in transcript:
            if not isinstance(item, dict):
                raise ValueError("Transcript list entries must be objects")
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            entries.append({
                "start_s": float(item.get("start_s", 0.0)),
                "speaker": str(item.get("speaker", "")).strip(),
                "text": text,
            })
        entries.sort(key=lambda x: x["start_s"])
        return entries

    if not isinstance(transcript, str):
        raise ValueError("transcript must be a string or list of segment dicts")

    entries = []
    for raw_line in transcript.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m = LINE_TS_RE.match(line)
        if m:
            if m.group(1) is not None:
                a, b, c = int(m.group(1)), int(m.group(2)), m.group(3)
                rest = m.group(7).strip()
            else:
                a, b, c = int(m.group(4)), int(m.group(5)), m.group(6)
                rest = m.group(7).strip()
            start_s = float(a * 3600 + b * 60 + int(c)) if c is not None else float(a * 60 + b)
            speaker = ""
            sm = SPEAKER_RE.match(rest)
            if sm:
                speaker, rest = sm.group(1).strip(), sm.group(2).strip()
            if rest:
                entries.append({"start_s": start_s, "speaker": speaker, "text": rest})
        elif entries:
            entries[-1]["text"] += " " + line
    entries.sort(key=lambda x: x["start_s"])
    return entries


def _tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for raw in TOKEN_RE.findall(text):
        if any("\u4e00" <= ch <= "\u9fff" for ch in raw):
            if len(raw) <= 4:
                if raw not in STOP_WORDS:
                    tokens.append(raw)
            else:
                for i in range(len(raw) - 1):
                    bg = raw[i : i + 2]
                    if bg not in STOP_WORDS:
                        tokens.append(bg)
        else:
            low = raw.lower()
            if low not in STOP_WORDS and len(low) >= 3:
                tokens.append(low)
    return tokens


def _cosine_sim(c1: Counter[str], c2: Counter[str]) -> float:
    if not c1 or not c2:
        return 0.0
    common = set(c1) & set(c2)
    dot = sum(c1[k] * c2[k] for k in common)
    n1 = math.sqrt(sum(v * v for v in c1.values()))
    n2 = math.sqrt(sum(v * v for v in c2.values()))
    return dot / (n1 * n2) if n1 and n2 else 0.0


def _derive_title(entries: list[dict[str, Any]], is_first: bool) -> str:
    combined = " ".join(e["text"] for e in entries)
    counts = Counter(_tokenize(combined))
    top_terms = [term for term, _ in counts.most_common(3)]
    if not top_terms:
        return "Introduction" if is_first else "Discussion"
    is_cjk = any("\u4e00" <= ch <= "\u9fff" for term in top_terms for ch in term)
    if is_cjk:
        return " / ".join(top_terms[:2])
    return " ".join(t.capitalize() for t in top_terms[:3])


def segment_chapters(
    transcript: Any,
    min_chapter_seconds: float = 60.0,
    max_chapters: int = 12,
    sensitivity: float = 0.55,
) -> dict[str, Any]:
    if max_chapters < 1:
        raise ValueError("max_chapters must be >= 1")
    sens = max(0.1, min(1.0, float(sensitivity)))
    entries = _parse_transcript(transcript)
    if not entries:
        return {"entry_count": 0, "chapter_count": 0, "duration_s": 0.0, "chapters": []}

    scored_breaks: list[tuple[float, int]] = []
    win = 2
    for idx in range(1, len(entries)):
        left_text = " ".join(e["text"] for e in entries[max(0, idx - win) : idx])
        right_text = " ".join(e["text"] for e in entries[idx : min(len(entries), idx + win)])
        sim = _cosine_sim(Counter(_tokenize(left_text)), Counter(_tokenize(right_text)))
        novelty = 1.0 - sim
        low_cur = entries[idx]["text"].lower()
        cue_bonus = 0.38 if any(cue in low_cur for cue in TRANSITION_CUES) else 0.0
        gap = entries[idx]["start_s"] - entries[idx - 1]["start_s"]
        gap_bonus = 0.15 if gap >= 15.0 else 0.0
        score = novelty + cue_bonus + gap_bonus
        threshold = 1.05 - sens * 0.55
        if score >= threshold:
            scored_breaks.append((score, idx))

    scored_breaks.sort(key=lambda pair: pair[0], reverse=True)
    selected_indices: list[int] = [0]
    min_gap = max(5.0, float(min_chapter_seconds))

    for _score, idx in scored_breaks:
        if len(selected_indices) >= max_chapters:
            break
        t = entries[idx]["start_s"]
        if all(abs(t - entries[s]["start_s"]) >= min_gap for s in selected_indices):
            selected_indices.append(idx)

    selected_indices.sort()
    total_end = entries[-1]["start_s"] + 30.0
    chapters: list[dict[str, Any]] = []
    for ci, start_idx in enumerate(selected_indices):
        end_idx = selected_indices[ci + 1] if ci + 1 < len(selected_indices) else len(entries)
        chunk = entries[start_idx:end_idx]
        start_s = 0.0 if ci == 0 else chunk[0]["start_s"]
        end_s = entries[end_idx]["start_s"] if end_idx < len(entries) else total_end
        chapters.append({
            "index": ci + 1,
            "start_s": round(start_s, 1),
            "end_s": round(end_s, 1),
            "timestamp": _format_ts(start_s),
            "title": _derive_title(chunk, is_first=(ci == 0)),
            "preview": chunk[0]["text"][:110],
            "line_count": len(chunk),
        })

    return {
        "entry_count": len(entries),
        "chapter_count": len(chapters),
        "duration_s": round(total_end, 1),
        "chapters": chapters,
    }


def generate_show_notes(
    title: str,
    transcript: Any,
    summary: str = "",
    min_chapter_seconds: float = 60.0,
    max_chapters: int = 12,
) -> dict[str, Any]:
    seg = segment_chapters(transcript, min_chapter_seconds=min_chapter_seconds, max_chapters=max_chapters)
    chapters = seg["chapters"]
    yt_lines = [f"{ch['timestamp']} {ch['title']}" for ch in chapters]
    youtube_block = "\n".join(yt_lines)
    takeaways = [f"- **{ch['title']}** ({ch['timestamp']}): {ch['preview']}" for ch in chapters]

    md_parts = [f"# {title.strip() or 'Podcast Episode'}"]
    if summary.strip():
        md_parts.extend(["", summary.strip()])
    md_parts.extend(["", "## Chapters", "", youtube_block or "00:00 Introduction"])
    if takeaways:
        md_parts.extend(["", "## Key Takeaways", "", "\n".join(takeaways)])
    markdown = "\n".join(md_parts) + "\n"

    return {
        "title": title.strip() or "Podcast Episode",
        "chapter_count": len(chapters),
        "youtube_compliant": len(chapters) >= 3 and chapters[0]["timestamp"] == "00:00",
        "youtube_chapters": youtube_block,
        "markdown": markdown,
        "chapters": chapters,
    }


def pick_clip_highlights(
    transcript: Any,
    target_duration_s: float = 45.0,
    max_clips: int = 3,
) -> dict[str, Any]:
    if max_clips < 1 or target_duration_s <= 0:
        raise ValueError("max_clips must be >= 1 and target_duration_s > 0")
    entries = _parse_transcript(transcript)
    if not entries:
        return {"clip_count": 0, "clips": []}

    candidates: list[dict[str, Any]] = []
    for i in range(len(entries)):
        start_s = entries[i]["start_s"]
        j = i
        texts: list[str] = []
        while j < len(entries) and (entries[j]["start_s"] - start_s) <= target_duration_s:
            texts.append(entries[j]["text"])
            j += 1
        end_s = start_s + min(target_duration_s, max(15.0, (entries[j - 1]["start_s"] - start_s) + 15.0))
        joined = " ".join(texts)
        low = joined.lower()
        hook_hits = [cue for cue in HOOK_CUES if cue in low]
        num_hits = len(re.findall(r"\b\d+(?:\.\d+)?%?\b", joined))
        q_hits = joined.count("?") + joined.count("？")
        score = round(len(hook_hits) * 2.0 + min(3, num_hits) * 1.4 + min(2, q_hits) * 1.2 + min(2.0, len(joined) / 220.0), 2)
        reasons = []
        if hook_hits:
            reasons.append(f"hook:{','.join(hook_hits[:2])}")
        if num_hits:
            reasons.append(f"stats:{num_hits}")
        if q_hits:
            reasons.append(f"questions:{q_hits}")
        candidates.append({
            "start_s": round(start_s, 1),
            "end_s": round(end_s, 1),
            "range": f"{_format_ts(start_s)} - {_format_ts(end_s)}",
            "score": score,
            "reasons": reasons or ["density"],
            "excerpt": joined[:200],
        })

    candidates.sort(key=lambda c: c["score"], reverse=True)
    picked: list[dict[str, Any]] = []
    for cand in candidates:
        if len(picked) >= max_clips:
            break
        overlaps = any(
            min(cand["end_s"], p["end_s"]) - max(cand["start_s"], p["start_s"]) > 10.0
            for p in picked
        )
        if not overlaps:
            picked.append(cand)
    return {"clip_count": len(picked), "clips": picked}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "segment_chapters":
            return {
                "ok": True,
                "result": segment_chapters(
                    transcript=args.get("transcript", ""),
                    min_chapter_seconds=float(args.get("min_chapter_seconds", 60.0)),
                    max_chapters=int(args.get("max_chapters", 12)),
                    sensitivity=float(args.get("sensitivity", 0.55)),
                ),
            }
        if tool_name == "generate_show_notes":
            return {
                "ok": True,
                "result": generate_show_notes(
                    title=str(args.get("title", "")),
                    transcript=args.get("transcript", ""),
                    summary=str(args.get("summary", "")),
                    min_chapter_seconds=float(args.get("min_chapter_seconds", 60.0)),
                    max_chapters=int(args.get("max_chapters", 12)),
                ),
            }
        if tool_name == "pick_clip_highlights":
            return {
                "ok": True,
                "result": pick_clip_highlights(
                    transcript=args.get("transcript", ""),
                    target_duration_s=float(args.get("target_duration_s", 45.0)),
                    max_clips=int(args.get("max_clips", 3)),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Podcast Chapter Cut CLI")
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
