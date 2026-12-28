"""Pure-Python SRT/WebVTT multi-speaker talk-time, turn-matrix, and Gini balance analytics."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-srt-speaker-stat"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_speaker_talk_time",
        "description": "Extract speaker turns from SRT/WebVTT cues and compute talk-time seconds, share %, WPM pace, and Gini imbalance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "default_speaker": {"type": "string", "default": "Unknown"},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "build_turn_matrix",
        "description": "Build a directed speaker transition matrix and count rapid-switch/overlap interruptions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "rapid_switch_ms": {"type": "integer", "default": 250},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "find_longest_monologues",
        "description": "Merge consecutive same-speaker cues and return the longest uninterrupted monologues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "top_n": {"type": "integer", "default": 5},
                "max_gap_ms": {"type": "integer", "default": 1500},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "render_speaker_report_md",
        "description": "Render speaker talk-time statistics and balance verdict as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
            },
            "required": ["subtitle"],
        },
    },
]


def _parse_ts_ms(ts: str) -> int:
    m = re.match(r"^(\d{1,2}):(\d{2}):(\d{2})[.,](\d{1,3})$", ts.strip())
    if not m:
        raise ValueError(f"Invalid timestamp: {ts}")
    h, mn, sec, frac = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4).ljust(3, "0"))
    return ((h * 3600) + (mn * 60) + sec) * 1000 + frac


def _extract_speaker_and_text(line: str, fallback: str) -> tuple[str, str]:
    clean = re.sub(r"<[^>]+>", "", line).strip()
    clean = re.sub(r"^[-\u2013\u2014]\s*", "", clean)
    m_br = re.match(r"^\[([A-Za-z0-9\u4e00-\u9fff .'\-]{1,24})\]\s*(.*)$", clean)
    if m_br:
        return m_br.group(1).strip(), m_br.group(2).strip()
    m_col = re.match(r"^([A-Za-z0-9\u4e00-\u9fff .'\-]{1,24})[:：]\s*(.*)$", clean)
    if m_col:
        return m_col.group(1).strip(), m_col.group(2).strip()
    return fallback, clean


def _count_units(text: str) -> int:
    latin = len(re.findall(r"[A-Za-z0-9']+", text))
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    return latin + cjk


def _parse_speaker_turns(subtitle: str, default_speaker: str = "Unknown") -> list[dict[str, Any]]:
    if not isinstance(subtitle, str):
        raise ValueError("subtitle must be a string.")
    text = subtitle.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []
    turns: list[dict[str, Any]] = []
    for block in re.split(r"\n\s*\n", text):
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not lines or lines[0].startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            continue
        t_idx = -1
        for i, ln in enumerate(lines[:2]):
            if "-->" in ln:
                t_idx = i
                break
        if t_idx < 0:
            continue
        left, right = lines[t_idx].split("-->", 1)
        s_ms = _parse_ts_ms(left.strip())
        e_ms = _parse_ts_ms(right.strip().split(" ", 1)[0])
        dur_ms = max(1, e_ms - s_ms)
        body_lines = lines[t_idx + 1 :]
        if not body_lines:
            continue
        detected: list[tuple[str, str]] = []
        for ln in body_lines:
            sp, rest = _extract_speaker_and_text(ln, "")
            if sp:
                detected.append((sp, rest))
            elif detected:
                detected[-1] = (detected[-1][0], (detected[-1][1] + " " + rest).strip())
            else:
                detected.append((default_speaker, rest))
        slice_ms = max(1, dur_ms // len(detected))
        for idx, (sp, body) in enumerate(detected):
            ts = s_ms + idx * slice_ms
            te = e_ms if idx == len(detected) - 1 else min(e_ms, ts + slice_ms)
            turns.append(
                {
                    "speaker": sp,
                    "start_ms": ts,
                    "end_ms": te,
                    "duration_ms": max(1, te - ts),
                    "units": _count_units(body),
                    "text": body,
                }
            )
    return turns


def _gini(values: list[float]) -> float:
    if len(values) <= 1:
        return 0.0
    total = sum(values)
    if total <= 0.0:
        return 0.0
    ordered = sorted(values)
    n = len(ordered)
    weighted = sum((i + 1) * val for i, val in enumerate(ordered))
    return round((2.0 * weighted) / (n * total) - (n + 1.0) / n, 4)


def analyze_speaker_talk_time(
    subtitle: str,
    default_speaker: str = "Unknown",
) -> dict[str, Any]:
    """Compute per-speaker duration, share %, WPM, and Gini balance score."""
    turns = _parse_speaker_turns(subtitle, default_speaker=default_speaker)
    if not turns:
        return {
            "turn_count": 0,
            "speaker_count": 0,
            "total_talk_sec": 0.0,
            "gini_imbalance": 0.0,
            "balance_label": "empty",
            "speakers": [],
        }

    agg: dict[str, dict[str, Any]] = {}
    for t in turns:
        key = t["speaker"].lower()
        entry = agg.setdefault(key, {"speaker": t["speaker"], "duration_ms": 0, "turn_count": 0, "units": 0})
        entry["duration_ms"] += t["duration_ms"]
        entry["turn_count"] += 1
        entry["units"] += t["units"]

    total_ms = sum(e["duration_ms"] for e in agg.values())
    rows: list[dict[str, Any]] = []
    for entry in agg.values():
        sec = entry["duration_ms"] / 1000.0
        share = (entry["duration_ms"] / total_ms) * 100.0 if total_ms else 0.0
        wpm = (entry["units"] / (sec / 60.0)) if sec > 0 else 0.0
        rows.append(
            {
                "speaker": entry["speaker"],
                "talk_sec": round(sec, 2),
                "share_percent": round(share, 2),
                "turn_count": entry["turn_count"],
                "units_spoken": entry["units"],
                "avg_turn_sec": round(sec / entry["turn_count"], 2),
                "rate_per_min": round(wpm, 1),
            }
        )
    rows.sort(key=lambda r: r["talk_sec"], reverse=True)
    gini = _gini([r["talk_sec"] for r in rows])
    if len(rows) == 1:
        label = "solo"
    elif gini <= 0.15:
        label = "balanced"
    elif gini <= 0.35:
        label = "moderate_skew"
    else:
        label = "dominated"

    return {
        "turn_count": len(turns),
        "speaker_count": len(rows),
        "total_talk_sec": round(total_ms / 1000.0, 2),
        "gini_imbalance": gini,
        "balance_label": label,
        "speakers": rows,
    }


def build_turn_matrix(
    subtitle: str,
    rapid_switch_ms: int = 250,
) -> dict[str, Any]:
    """Count speaker-to-speaker transitions and rapid-switch interruptions."""
    turns = _parse_speaker_turns(subtitle)
    transitions: dict[str, int] = {}
    rapid_switches = 0
    overlaps = 0
    thr = max(0, int(rapid_switch_ms))

    for i in range(1, len(turns)):
        prev = turns[i - 1]
        curr = turns[i]
        if prev["speaker"].lower() == curr["speaker"].lower():
            continue
        edge = f"{prev['speaker']} -> {curr['speaker']}"
        transitions[edge] = transitions.get(edge, 0) + 1
        gap = curr["start_ms"] - prev["end_ms"]
        if gap < 0:
            overlaps += 1
            rapid_switches += 1
        elif gap <= thr:
            rapid_switches += 1

    ranked = sorted(transitions.items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "turn_count": len(turns),
        "total_handoffs": sum(transitions.values()),
        "rapid_switch_count": rapid_switches,
        "overlap_handoff_count": overlaps,
        "transitions": [{"pair": k, "count": v} for k, v in ranked],
    }


def find_longest_monologues(
    subtitle: str,
    top_n: int = 5,
    max_gap_ms: int = 1500,
) -> dict[str, Any]:
    """Merge consecutive cues from the same speaker and return top monologues."""
    turns = _parse_speaker_turns(subtitle)
    if not turns:
        return {"monologue_count": 0, "monologues": []}
    blocks: list[dict[str, Any]] = [
        {
            "speaker": turns[0]["speaker"],
            "start_sec": round(turns[0]["start_ms"] / 1000.0, 2),
            "end_sec": round(turns[0]["end_ms"] / 1000.0, 2),
            "end_ms": turns[0]["end_ms"],
            "start_ms": turns[0]["start_ms"],
            "cue_count": 1,
            "units": turns[0]["units"],
        }
    ]
    for t in turns[1:]:
        prev = blocks[-1]
        gap = t["start_ms"] - prev["end_ms"]
        if t["speaker"].lower() == prev["speaker"].lower() and gap <= int(max_gap_ms):
            prev["end_ms"] = max(prev["end_ms"], t["end_ms"])
            prev["end_sec"] = round(prev["end_ms"] / 1000.0, 2)
            prev["cue_count"] += 1
            prev["units"] += t["units"]
        else:
            blocks.append(
                {
                    "speaker": t["speaker"],
                    "start_sec": round(t["start_ms"] / 1000.0, 2),
                    "end_sec": round(t["end_ms"] / 1000.0, 2),
                    "end_ms": t["end_ms"],
                    "start_ms": t["start_ms"],
                    "cue_count": 1,
                    "units": t["units"],
                }
            )
    results = [
        {
            "speaker": b["speaker"],
            "start_sec": b["start_sec"],
            "end_sec": b["end_sec"],
            "duration_sec": round((b["end_ms"] - b["start_ms"]) / 1000.0, 2),
            "cue_count": b["cue_count"],
            "units": b["units"],
        }
        for b in blocks
    ]
    results.sort(key=lambda r: r["duration_sec"], reverse=True)
    return {"monologue_count": len(results), "monologues": results[: max(1, int(top_n))]}


def render_speaker_report_md(subtitle: str) -> dict[str, Any]:
    """Render speaker talk-time breakdown and Gini balance verdict as Markdown."""
    stats = analyze_speaker_talk_time(subtitle)
    lines = [
        f"# Speaker Talk-Time Analytics — {stats['balance_label']}",
        "",
        f"- Speakers: {stats['speaker_count']} | Total talk: {stats['total_talk_sec']}s | Gini: {stats['gini_imbalance']}",
        "",
        "| Speaker | Talk (s) | Share (%) | Turns | Avg Turn (s) | Rate/min |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for sp in stats["speakers"]:
        lines.append(
            f"| {sp['speaker']} | {sp['talk_sec']} | {sp['share_percent']}% | {sp['turn_count']} | {sp['avg_turn_sec']} | {sp['rate_per_min']} |"
        )
    if not stats["speakers"]:
        lines.append("| - | 0 | 0% | 0 | 0 | 0 |")
    return {"speaker_count": stats["speaker_count"], "markdown": "\n".join(lines) + "\n"}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "analyze_speaker_talk_time":
        return analyze_speaker_talk_time(**args)
    if name == "build_turn_matrix":
        return build_turn_matrix(**args)
    if name == "find_longest_monologues":
        return find_longest_monologues(**args)
    if name == "render_speaker_report_md":
        return render_speaker_report_md(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SRT/VTT Multi-Speaker Talk-Time Analytics CLI")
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
