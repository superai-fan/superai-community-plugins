"""Podcast Mid-Roll & Natural Pause Marker using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-podcast-ad-marker"

TRANSITION_CUES = (
    "next up", "moving on", "let's switch", "another topic", "speaking of",
    "coming up", "before we", "take a quick break", "right after",
    "接下来", "下一个话题", "聊完这个", "顺便说", "先休息", "我们来看", "进入下一部分",
)

STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "you", "your", "are", "was",
    "have", "has", "not", "but", "from", "about", "what", "when", "will", "just",
    "like", "they", "our", "all", "one", "can", "into", "very", "more", "some",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "find_ad_markers",
        "description": "Locate optimal pre-roll, mid-roll, and post-roll podcast ad markers avoiding mid-sentence cuts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "silence_intervals": {"type": "array", "items": {"type": "object"}},
                "total_duration_sec": {"type": "number"},
                "target_midrolls": {"type": "integer", "default": 2},
                "edge_buffer_sec": {"type": "number", "default": 90.0},
                "min_spacing_sec": {"type": "number", "default": 180.0},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "score_candidate_breaks",
        "description": "Score every utterance boundary by pause length, sentence finality, speaker change, and topic shift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "silence_intervals": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "audit_ad_placement",
        "description": "Audit manually proposed ad cue timestamps for mid-sentence breaks, edge safety, and spacing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "marker_timestamps_sec": {"type": "array", "items": {"type": "number"}},
                "total_duration_sec": {"type": "number"},
                "edge_buffer_sec": {"type": "number", "default": 60.0},
                "min_spacing_sec": {"type": "number", "default": 120.0},
            },
            "required": ["transcript", "marker_timestamps_sec"],
        },
    },
    {
        "name": "export_ad_cue_sheet",
        "description": "Render recommended ad markers as a Markdown cue sheet with context previews.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "title": {"type": "string", "default": "Episode Ad Cue Sheet"},
                "silence_intervals": {"type": "array", "items": {"type": "object"}},
                "target_midrolls": {"type": "integer", "default": 2},
                "edge_buffer_sec": {"type": "number", "default": 90.0},
                "min_spacing_sec": {"type": "number", "default": 180.0},
            },
            "required": ["transcript"],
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


def _format_ts(seconds: float) -> str:
    safe = max(0, int(round(seconds)))
    h, rem = divmod(safe, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


def _parse_transcript(transcript: str) -> list[dict[str, Any]]:
    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("transcript must be a non-empty string.")
    ts_tok = r"\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?"
    range_pat = rf"^\s*\[?(?P<s>{ts_tok})\s*(?:-|-->|~)\s*(?P<e>{ts_tok})\]?\s+(?P<sp>[^:\uff1a\n]{{1,32}})[:\uff1a][ \t]*(?P<txt>.+)$"
    single_pat = rf"^\s*\[?(?P<s>{ts_tok})\]?\s+(?P<sp>[^:\uff1a\n]{{1,32}})[:\uff1a][ \t]*(?P<txt>.+)$"
    segs: list[dict[str, Any]] = []
    for raw in transcript.splitlines():
        line = raw.strip()
        if not line:
            continue
        hit = re.match(range_pat, line)
        if hit:
            s = _parse_ts(hit.group("s"))
            e = max(s, _parse_ts(hit.group("e")))
            segs.append({"start_sec": s, "end_sec": e, "speaker": hit.group("sp").strip(), "text": hit.group("txt").strip()})
            continue
        hit = re.match(single_pat, line)
        if hit:
            s = _parse_ts(hit.group("s"))
            segs.append({"start_sec": s, "end_sec": s + 2.0, "speaker": hit.group("sp").strip(), "text": hit.group("txt").strip()})
    if len(segs) < 2:
        raise ValueError("Transcript must contain at least 2 timestamped segments.")
    segs.sort(key=lambda x: x["start_sec"])
    for idx in range(len(segs) - 1):
        if segs[idx]["end_sec"] <= segs[idx]["start_sec"] + 2.0 and segs[idx + 1]["start_sec"] > segs[idx]["end_sec"]:
            # Preserve explicit ranges; leave single-timestamp heuristic end alone.
            continue
    return segs


def _keywords(text: str) -> set[str]:
    words = {w.lower() for w in re.findall(r"[A-Za-z]{3,}", text) if w.lower() not in STOPWORDS}
    cjk = set(re.findall(r"[\u4e00-\u9fff]{2,3}", text))
    return words | cjk


def _silence_at(pos_sec: float, silences: list[dict[str, Any]] | None) -> float:
    if not silences:
        return 0.0
    best = 0.0
    for iv in silences:
        s = float(iv.get("start_sec", 0.0))
        e = float(iv.get("end_sec", s))
        if s - 0.5 <= pos_sec <= e + 0.5:
            best = max(best, max(0.0, e - s))
    return best


def score_candidate_breaks(
    transcript: str,
    silence_intervals: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Score every segment boundary as a candidate ad insertion break."""
    segs = _parse_transcript(transcript)
    candidates: list[dict[str, Any]] = []

    for idx in range(len(segs) - 1):
        cur, nxt = segs[idx], segs[idx + 1]
        gap = max(0.0, nxt["start_sec"] - cur["end_sec"])
        sil_dur = max(gap, _silence_at(cur["end_sec"], silence_intervals))
        break_ts = round((cur["end_sec"] + nxt["start_sec"]) / 2.0 if gap > 0 else nxt["start_sec"], 2)

        reasons: list[str] = []
        score = 0.0

        # Sentence finality
        stripped = cur["text"].rstrip()
        if stripped.endswith((".", "!", "?", "。", "！", "？")):
            score += 3.0
            reasons.append("sentence_end")
        elif stripped.endswith((",", ";", "，", "；", "—", "...")):
            score -= 1.5
            reasons.append("mid_sentence_risk")
        else:
            score -= 2.5
            reasons.append("incomplete_clause")

        # Silence pause bonus
        if sil_dur >= 2.0:
            score += 4.0
            reasons.append(f"long_pause_{sil_dur:.1f}s")
        elif sil_dur >= 0.8:
            score += 2.2
            reasons.append(f"natural_pause_{sil_dur:.1f}s")

        # Speaker change
        if cur["speaker"] != nxt["speaker"]:
            score += 1.0
            reasons.append("speaker_change")

        # Lexical topic shift between adjacent text windows
        prev_kw = _keywords(cur["text"])
        next_kw = _keywords(nxt["text"])
        if prev_kw and next_kw:
            jaccard = len(prev_kw & next_kw) / len(prev_kw | next_kw)
            shift = 1.0 - jaccard
            score += round(shift * 2.5, 2)
            if shift >= 0.8:
                reasons.append("topic_shift")

        # Transition phrase cue
        nxt_low = nxt["text"].lower()
        cur_low = cur["text"].lower()
        if any(cue in nxt_low or cue in cur_low for cue in TRANSITION_CUES):
            score += 2.5
            reasons.append("transition_phrase")

        candidates.append(
            {
                "timestamp_sec": break_ts,
                "timestamp": _format_ts(break_ts),
                "pause_sec": round(sil_dur, 2),
                "score": round(score, 2),
                "reasons": reasons,
                "before_tail": cur["text"][-48:],
                "after_head": nxt["text"][:48],
            }
        )

    candidates.sort(key=lambda c: c["score"], reverse=True)
    return {
        "segment_count": len(segs),
        "candidate_count": len(candidates),
        "candidates": candidates,
    }


def find_ad_markers(
    transcript: str,
    silence_intervals: list[dict[str, Any]] | None = None,
    total_duration_sec: float | None = None,
    target_midrolls: int = 2,
    edge_buffer_sec: float = 90.0,
    min_spacing_sec: float = 180.0,
) -> dict[str, Any]:
    """Select optimal pre-roll, mid-roll, and post-roll podcast ad markers."""
    segs = _parse_transcript(transcript)
    total_dur = float(total_duration_sec) if total_duration_sec is not None else max(s["end_sec"] for s in segs)
    scored = score_candidate_breaks(transcript, silence_intervals=silence_intervals)["candidates"]

    eligible = [
        c for c in scored
        if edge_buffer_sec <= c["timestamp_sec"] <= max(edge_buffer_sec, total_dur - edge_buffer_sec)
        and "incomplete_clause" not in c["reasons"]
    ]
    chosen: list[dict[str, Any]] = []
    for cand in eligible:
        if len(chosen) >= max(0, int(target_midrolls)):
            break
        if all(abs(cand["timestamp_sec"] - prev["timestamp_sec"]) >= min_spacing_sec for prev in chosen):
            chosen.append({**cand, "slot": "mid-roll"})
    chosen.sort(key=lambda c: c["timestamp_sec"])

    markers = [
        {"slot": "pre-roll", "timestamp_sec": 0.0, "timestamp": "00:00", "score": 10.0, "reasons": ["episode_start"]}
    ]
    markers.extend(chosen)
    markers.append(
        {
            "slot": "post-roll",
            "timestamp_sec": round(total_dur, 2),
            "timestamp": _format_ts(total_dur),
            "score": 10.0,
            "reasons": ["episode_end"],
        }
    )

    return {
        "total_duration_sec": round(total_dur, 2),
        "midroll_count": len(chosen),
        "marker_count": len(markers),
        "markers": markers,
    }


def audit_ad_placement(
    transcript: str,
    marker_timestamps_sec: list[float],
    total_duration_sec: float | None = None,
    edge_buffer_sec: float = 60.0,
    min_spacing_sec: float = 120.0,
) -> dict[str, Any]:
    """Audit manually chosen ad timestamps against utterance boundaries and spacing rules."""
    segs = _parse_transcript(transcript)
    total_dur = float(total_duration_sec) if total_duration_sec is not None else max(s["end_sec"] for s in segs)
    ordered = sorted(float(t) for t in marker_timestamps_sec)
    issues: list[dict[str, Any]] = []

    prev: float | None = None
    for ts in ordered:
        if ts < 0.0 or ts > total_dur:
            issues.append({"timestamp_sec": ts, "severity": "error", "code": "out_of_bounds", "detail": f"0..{total_dur:.1f}s"})
            continue
        if 0.0 < ts < edge_buffer_sec or (total_dur - edge_buffer_sec < ts < total_dur):
            issues.append({"timestamp_sec": ts, "severity": "warning", "code": "edge_buffer_violation", "detail": f"ts={ts:.1f}s"})
        if prev is not None and (ts - prev) < min_spacing_sec:
            issues.append({"timestamp_sec": ts, "severity": "warning", "code": "spacing_too_tight", "detail": f"gap={ts - prev:.1f}s"})
        for seg in segs:
            if seg["start_sec"] + 0.5 < ts < seg["end_sec"] - 0.5:
                issues.append({"timestamp_sec": ts, "severity": "error", "code": "mid_sentence_cut", "detail": seg["text"][:40]})
                break
        prev = ts

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "marker_count": len(ordered),
        "error_count": err_count,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "passed": err_count == 0,
        "issues": issues,
    }


def export_ad_cue_sheet(
    transcript: str,
    title: str = "Episode Ad Cue Sheet",
    silence_intervals: list[dict[str, Any]] | None = None,
    target_midrolls: int = 2,
    edge_buffer_sec: float = 90.0,
    min_spacing_sec: float = 180.0,
) -> dict[str, Any]:
    """Export recommended ad insertion markers as a Markdown cue sheet."""
    plan = find_ad_markers(
        transcript,
        silence_intervals=silence_intervals,
        target_midrolls=target_midrolls,
        edge_buffer_sec=edge_buffer_sec,
        min_spacing_sec=min_spacing_sec,
    )
    rows = [
        f"# {title}",
        "",
        f"- Total Duration: `{_format_ts(plan['total_duration_sec'])}`",
        f"- Mid-rolls selected: **{plan['midroll_count']}**",
        "",
        "| Slot | Time | Score | Notes |",
        "| --- | --- | --- | --- |",
    ]
    for m in plan["markers"]:
        reasons = ", ".join(m.get("reasons", []))
        rows.append(f"| {m['slot']} | `{m['timestamp']}` | {m['score']} | {reasons} |")
    return {
        "marker_count": plan["marker_count"],
        "markdown": "\n".join(rows) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for podcast-ad-marker."""
    args = arguments or {}
    if name == "find_ad_markers":
        return find_ad_markers(**args)
    if name == "score_candidate_breaks":
        return score_candidate_breaks(**args)
    if name == "audit_ad_placement":
        return audit_ad_placement(**args)
    if name == "export_ad_cue_sheet":
        return export_ad_cue_sheet(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Podcast Mid-Roll & Natural Pause Marker CLI")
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
