"""Transcript Viral-Clip & Quote Extractor using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-podcast-clip-pick"

HOOK_TERMS = (
    "why ", "how ", "secret", "mistake", "lesson", "never ", "always ",
    "surprising", "truth", "actually", "instead", "most people", "nobody",
    "为什么", "关键", "核心", "本质", "秘密", "误区", "绝对", "千万", "真相", "其实",
)

INSIGHT_TERMS = (
    "because", "means", "saves", "improves", "doubled", "reduced", "framework",
    "rule", "principle", "strategy", "habit", "data", "proof", "result",
    "因为", "意味着", "节省", "提升", "翻倍", "原则", "框架", "策略", "结论", "经验",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "pick_highlight_clips",
        "description": "Select top non-overlapping viral-ready podcast clips (30-90s) from a timestamped transcript.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "min_clip_sec": {"type": "number", "default": 25.0},
                "max_clip_sec": {"type": "number", "default": 90.0},
                "top_k": {"type": "integer", "default": 3},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "score_clip_window",
        "description": "Score a specific clip window for hook strength, insight density, and clean closure.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "start_sec": {"type": "number"},
                "end_sec": {"type": "number"},
            },
            "required": ["transcript", "start_sec", "end_sec"],
        },
    },
    {
        "name": "export_clip_edl",
        "description": "Export top highlight clips as a Markdown edit plan and timecode summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "title": {"type": "string", "default": "Highlight Clip Plan"},
                "min_clip_sec": {"type": "number", "default": 25.0},
                "max_clip_sec": {"type": "number", "default": 90.0},
                "top_k": {"type": "integer", "default": 3},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "generate_clip_captions",
        "description": "Generate zero-rebased SRT or WebVTT captions for a chosen highlight clip range.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "start_sec": {"type": "number"},
                "end_sec": {"type": "number"},
                "output_format": {"type": "string", "enum": ["srt", "vtt"], "default": "srt"},
                "include_speaker": {"type": "boolean", "default": True},
            },
            "required": ["transcript", "start_sec", "end_sec"],
        },
    },
]


def _parse_ts(raw: str) -> float:
    parts = raw.strip().replace(",", ".").split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600.0 + int(parts[1]) * 60.0 + float(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60.0 + float(parts[1])
    return float(raw)


def _format_mmss(sec: float) -> str:
    safe = max(0, int(round(sec)))
    h, rem = divmod(safe, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


def _format_sub_ts(sec: float, vtt: bool = False) -> str:
    ms_total = max(0, int(round(sec * 1000.0)))
    h, rem = divmod(ms_total, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    sep = "." if vtt else ","
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def _parse_transcript(transcript: str) -> list[dict[str, Any]]:
    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("transcript must be a non-empty string.")
    ts_tok = r"\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?"
    range_pat = rf"^\s*\[?(?P<s>{ts_tok})\s*(?:-|-->|~)\s*(?P<e>{ts_tok})\]?\s+(?P<sp>[^:\uff1a\n]{{1,30}})[:\uff1a][ \t]*(?P<txt>.+)$"
    single_pat = rf"^\s*\[?(?P<s>{ts_tok})\]?\s+(?P<sp>[^:\uff1a\n]{{1,30}})[:\uff1a][ \t]*(?P<txt>.+)$"
    segs: list[dict[str, Any]] = []
    for raw in transcript.splitlines():
        line = raw.strip()
        if not line:
            continue
        hit = re.match(range_pat, line)
        if hit:
            s = _parse_ts(hit.group("s"))
            e = max(s + 1.0, _parse_ts(hit.group("e")))
            segs.append({"start_sec": s, "end_sec": e, "speaker": hit.group("sp").strip(), "text": hit.group("txt").strip()})
            continue
        hit = re.match(single_pat, line)
        if hit:
            s = _parse_ts(hit.group("s"))
            segs.append({"start_sec": s, "end_sec": s + 6.0, "speaker": hit.group("sp").strip(), "text": hit.group("txt").strip()})
    if not segs:
        raise ValueError("No timestamped transcript lines found.")
    segs.sort(key=lambda x: x["start_sec"])
    return segs


def _score_segments(window: list[dict[str, Any]]) -> dict[str, Any]:
    joined = " ".join(s["text"] for s in window)
    low = joined.lower()
    opening = window[0]["text"].lower()
    closing = window[-1]["text"].rstrip()
    dur = max(1.0, window[-1]["end_sec"] - window[0]["start_sec"])

    hook_score = 0.0
    if any(t in opening for t in HOOK_TERMS):
        hook_score += 28.0
    if opening.rstrip().endswith(("?", "？", "!", "！")):
        hook_score += 12.0

    insight_hits = sum(1 for t in INSIGHT_TERMS if t in low)
    insight_score = min(28.0, insight_hits * 7.0)
    num_hits = len(re.findall(r"\b\d+(?:%|x|ms|s|min)?\b", low))
    numeric_score = min(14.0, num_hits * 4.5)

    closure_score = 12.0 if closing.endswith((".", "!", "?", "。", "！", "？")) else 2.0
    pacing_bonus = 6.0 if 30.0 <= dur <= 75.0 else 2.0
    speaker_bonus = 4.0 if len({s["speaker"] for s in window}) >= 2 else 2.0
    total = min(100.0, hook_score + insight_score + numeric_score + closure_score + pacing_bonus + speaker_bonus)

    hook_line = window[0]["text"].strip()
    title = hook_line[:52].rstrip(" ,;.") + ("..." if len(hook_line) > 52 else "")
    return {
        "score": round(total, 1),
        "hook_score": round(hook_score, 1),
        "insight_score": round(insight_score, 1),
        "numeric_score": round(numeric_score, 1),
        "closure_score": round(closure_score, 1),
        "suggested_title": title,
        "hook_preview": hook_line[:80],
    }


def score_clip_window(transcript: str, start_sec: float, end_sec: float) -> dict[str, Any]:
    """Score a specified transcript window for clip appeal and closure."""
    if end_sec <= start_sec:
        raise ValueError("end_sec must be greater than start_sec.")
    segs = _parse_transcript(transcript)
    window = [s for s in segs if s["end_sec"] > start_sec and s["start_sec"] < end_sec]
    if not window:
        raise ValueError("No transcript segments overlap the requested window.")
    scored = _score_segments(window)
    return {
        "start_sec": round(float(start_sec), 2),
        "end_sec": round(float(end_sec), 2),
        "duration_sec": round(float(end_sec) - float(start_sec), 2),
        "segment_count": len(window),
        **scored,
    }


def pick_highlight_clips(
    transcript: str,
    min_clip_sec: float = 25.0,
    max_clip_sec: float = 90.0,
    top_k: int = 3,
) -> dict[str, Any]:
    """Select top non-overlapping highlight clips from a timestamped transcript."""
    if min_clip_sec <= 0.0 or max_clip_sec < min_clip_sec:
        raise ValueError("Invalid min_clip_sec / max_clip_sec bounds.")
    segs = _parse_transcript(transcript)
    candidates: list[dict[str, Any]] = []

    for i in range(len(segs)):
        for j in range(i, len(segs)):
            dur = segs[j]["end_sec"] - segs[i]["start_sec"]
            if dur < min_clip_sec:
                continue
            if dur > max_clip_sec:
                break
            window = segs[i : j + 1]
            info = _score_segments(window)
            candidates.append(
                {
                    "start_sec": round(window[0]["start_sec"], 2),
                    "end_sec": round(window[-1]["end_sec"], 2),
                    "start_label": _format_mmss(window[0]["start_sec"]),
                    "end_label": _format_mmss(window[-1]["end_sec"]),
                    "duration_sec": round(dur, 2),
                    "segment_count": len(window),
                    **info,
                }
            )

    candidates.sort(key=lambda c: c["score"], reverse=True)
    selected: list[dict[str, Any]] = []
    for cand in candidates:
        if len(selected) >= max(1, int(top_k)):
            break
        if any(not (cand["end_sec"] <= prev["start_sec"] or cand["start_sec"] >= prev["end_sec"]) for prev in selected):
            continue
        selected.append(cand)
    selected.sort(key=lambda c: c["start_sec"])

    return {
        "candidate_count": len(candidates),
        "clip_count": len(selected),
        "clips": selected,
    }


def export_clip_edl(
    transcript: str,
    title: str = "Highlight Clip Plan",
    min_clip_sec: float = 25.0,
    max_clip_sec: float = 90.0,
    top_k: int = 3,
) -> dict[str, Any]:
    """Export picked highlight clips as a Markdown EDL cut plan."""
    picked = pick_highlight_clips(transcript, min_clip_sec=min_clip_sec, max_clip_sec=max_clip_sec, top_k=top_k)
    rows = [
        f"# {title}",
        "",
        f"- Selected Clips: **{picked['clip_count']}** (from {picked['candidate_count']} windows)",
        "",
        "| # | Range | Dur | Score | Hook Title |",
        "| --- | --- | --- | --- | --- |",
    ]
    for idx, clip in enumerate(picked["clips"], start=1):
        rows.append(
            f"| {idx} | `{clip['start_label']} - {clip['end_label']}` | {clip['duration_sec']}s | {clip['score']} | {clip['suggested_title']} |"
        )
    return {
        "clip_count": picked["clip_count"],
        "markdown": "\n".join(rows) + "\n",
    }


def generate_clip_captions(
    transcript: str,
    start_sec: float,
    end_sec: float,
    output_format: str = "srt",
    include_speaker: bool = True,
) -> dict[str, Any]:
    """Export zero-rebased SRT or WebVTT captions for a clip range."""
    if output_format not in ("srt", "vtt"):
        raise ValueError(f"Unsupported output_format: {output_format}")
    if end_sec <= start_sec:
        raise ValueError("end_sec must be greater than start_sec.")
    segs = _parse_transcript(transcript)
    selected = [s for s in segs if s["end_sec"] > start_sec and s["start_sec"] < end_sec]
    if not selected:
        raise ValueError("No segments found inside requested clip range.")

    is_vtt = output_format == "vtt"
    blocks: list[str] = ["WEBVTT"] if is_vtt else []
    for idx, seg in enumerate(selected, start=1):
        rs = max(0.0, seg["start_sec"] - start_sec)
        re_end = max(rs + 0.5, min(end_sec, seg["end_sec"]) - start_sec)
        line_text = f"{seg['speaker']}: {seg['text']}" if include_speaker else seg["text"]
        ts_line = f"{_format_sub_ts(rs, vtt=is_vtt)} --> {_format_sub_ts(re_end, vtt=is_vtt)}"
        blocks.append(f"{ts_line}\n{line_text}" if is_vtt else f"{idx}\n{ts_line}\n{line_text}")

    return {
        "output_format": output_format,
        "cue_count": len(selected),
        "content": "\n\n".join(blocks) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for podcast-clip-pick."""
    args = arguments or {}
    if name == "pick_highlight_clips":
        return pick_highlight_clips(**args)
    if name == "score_clip_window":
        return score_clip_window(**args)
    if name == "export_clip_edl":
        return export_clip_edl(**args)
    if name == "generate_clip_captions":
        return generate_clip_captions(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Transcript Viral-Clip & Quote Extractor CLI")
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
