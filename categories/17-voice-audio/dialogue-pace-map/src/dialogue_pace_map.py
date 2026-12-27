"""Conversation Turn-Taking & Pacing Visualizer using pure Python stdlib."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-dialogue-pace-map"

PALETTE = ("#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#06b6d4", "#ec4899", "#84cc16")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_turn_taking",
        "description": "Compute turn switch count, alternation index, response gaps, overlaps, and speaker shares.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "turns": {
                    "type": "array",
                    "description": "List of {speaker, start_sec, end_sec, text?} dicts.",
                    "items": {"type": "object"},
                },
            },
            "required": ["turns"],
        },
    },
    {
        "name": "detect_monologue_spikes",
        "description": "Detect uninterrupted same-speaker runs exceeding max_monologue_sec.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "items": {"type": "object"}},
                "max_monologue_sec": {"type": "number", "default": 45.0},
                "merge_gap_sec": {"type": "number", "default": 3.0},
            },
            "required": ["turns"],
        },
    },
    {
        "name": "build_transition_matrix",
        "description": "Build a directed speaker-to-speaker turn transition count and probability matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "items": {"type": "object"}},
                "include_self_transitions": {"type": "boolean", "default": False},
            },
            "required": ["turns"],
        },
    },
    {
        "name": "render_timeline_svg",
        "description": "Render a standalone zero-CDN SVG horizontal swimlane conversation timeline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Conversation Timeline"},
                "width": {"type": "integer", "default": 900},
                "row_height": {"type": "integer", "default": 36},
                "max_monologue_sec": {"type": "number", "default": 45.0},
            },
            "required": ["turns"],
        },
    },
]


def _normalize_turns(turns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(turns, list) or not turns:
        raise ValueError("turns must be a non-empty list.")
    normalized: list[dict[str, Any]] = []
    for raw in turns:
        speaker = str(raw.get("speaker", "Unknown")).strip() or "Unknown"
        start = float(raw["start_sec"])
        end = float(raw["end_sec"])
        if end < start:
            end = start
        normalized.append(
            {
                "speaker": speaker,
                "start_sec": start,
                "end_sec": end,
                "duration_sec": max(0.0, end - start),
                "text": str(raw.get("text", "")).strip(),
            }
        )
    normalized.sort(key=lambda t: (t["start_sec"], t["end_sec"]))
    return normalized


def _median(vals: list[float]) -> float:
    if not vals:
        return 0.0
    ordered = sorted(vals)
    mid = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def analyze_turn_taking(turns: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyze conversation turn switches, response gaps, overlaps, and speaker shares."""
    norm = _normalize_turns(turns)
    speaker_dur: dict[str, float] = {}
    speaker_turns: dict[str, int] = {}
    gaps: list[float] = []
    switches = 0
    overlaps = 0

    prev: dict[str, Any] | None = None
    for t in norm:
        sp = t["speaker"]
        speaker_dur[sp] = speaker_dur.get(sp, 0.0) + t["duration_sec"]
        speaker_turns[sp] = speaker_turns.get(sp, 0) + 1
        if prev is not None and prev["speaker"] != sp:
            switches += 1
            gap = t["start_sec"] - prev["end_sec"]
            gaps.append(gap)
            if gap < 0.0:
                overlaps += 1
        prev = t

    total_speech = sum(speaker_dur.values())
    span = max(0.001, max(t["end_sec"] for t in norm) - min(t["start_sec"] for t in norm))
    alternation_index = (switches / max(1, len(norm) - 1)) if len(norm) > 1 else 0.0
    avg_gap = (sum(gaps) / len(gaps)) if gaps else 0.0
    pos_gaps = [g for g in gaps if g >= 0.0]

    shares = [
        {
            "speaker": sp,
            "turn_count": speaker_turns[sp],
            "duration_sec": round(dur, 2),
            "share_pct": round((dur / total_speech * 100.0) if total_speech > 0 else 0.0, 2),
        }
        for sp, dur in sorted(speaker_dur.items(), key=lambda kv: kv[1], reverse=True)
    ]

    return {
        "turn_count": len(norm),
        "speaker_count": len(speaker_dur),
        "timeline_span_sec": round(span, 2),
        "total_speech_sec": round(total_speech, 2),
        "turn_switches": switches,
        "switches_per_min": round(switches / (span / 60.0), 2),
        "alternation_index": round(alternation_index, 3),
        "overlap_count": overlaps,
        "avg_response_gap_sec": round(avg_gap, 3),
        "median_positive_gap_sec": round(_median(pos_gaps), 3),
        "speakers": shares,
    }


def detect_monologue_spikes(
    turns: list[dict[str, Any]],
    max_monologue_sec: float = 45.0,
    merge_gap_sec: float = 3.0,
) -> dict[str, Any]:
    """Merge consecutive same-speaker turns and flag uninterrupted monologue spikes."""
    norm = _normalize_turns(turns)
    runs: list[dict[str, Any]] = []
    for t in norm:
        if (
            runs
            and runs[-1]["speaker"] == t["speaker"]
            and (t["start_sec"] - runs[-1]["end_sec"]) <= merge_gap_sec
        ):
            runs[-1]["end_sec"] = max(runs[-1]["end_sec"], t["end_sec"])
            runs[-1]["duration_sec"] = round(runs[-1]["end_sec"] - runs[-1]["start_sec"], 2)
            runs[-1]["turn_count"] += 1
        else:
            runs.append(
                {
                    "speaker": t["speaker"],
                    "start_sec": t["start_sec"],
                    "end_sec": t["end_sec"],
                    "duration_sec": round(t["duration_sec"], 2),
                    "turn_count": 1,
                }
            )

    spikes = [r for r in runs if r["duration_sec"] > max_monologue_sec]
    longest = max(runs, key=lambda r: r["duration_sec"])
    return {
        "run_count": len(runs),
        "spike_count": len(spikes),
        "max_monologue_threshold_sec": float(max_monologue_sec),
        "longest_run": longest,
        "spikes": spikes,
    }


def build_transition_matrix(
    turns: list[dict[str, Any]],
    include_self_transitions: bool = False,
) -> dict[str, Any]:
    """Build directed speaker_A -> speaker_B transition count and probability matrix."""
    norm = _normalize_turns(turns)
    speakers = sorted({t["speaker"] for t in norm})
    counts: dict[str, dict[str, int]] = {s: {t: 0 for t in speakers} for s in speakers}

    for i in range(len(norm) - 1):
        src = norm[i]["speaker"]
        dst = norm[i + 1]["speaker"]
        if src == dst and not include_self_transitions:
            continue
        counts[src][dst] += 1

    probs: dict[str, dict[str, float]] = {}
    total_edges = 0
    for src in speakers:
        row_sum = sum(counts[src].values())
        total_edges += row_sum
        probs[src] = {
            dst: round((counts[src][dst] / row_sum) if row_sum > 0 else 0.0, 3)
            for dst in speakers
        }

    return {
        "speakers": speakers,
        "total_transitions": total_edges,
        "counts": counts,
        "probabilities": probs,
    }


def render_timeline_svg(
    turns: list[dict[str, Any]],
    title: str = "Conversation Timeline",
    width: int = 900,
    row_height: int = 36,
    max_monologue_sec: float = 45.0,
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG horizontal swimlane timeline."""
    norm = _normalize_turns(turns)
    speakers = sorted({t["speaker"] for t in norm})
    color_map = {sp: PALETTE[i % len(PALETTE)] for i, sp in enumerate(speakers)}

    min_t = min(t["start_sec"] for t in norm)
    max_t = max(t["end_sec"] for t in norm)
    span = max(1.0, max_t - min_t)
    label_pad = 140
    top_pad = 44
    bottom_pad = 28
    plot_w = max(200, int(width) - label_pad - 24)
    height = top_pad + len(speakers) * row_height + bottom_pad

    elements: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#0f172a"/>',
        f'<text x="16" y="26" fill="#f8fafc" font-family="system-ui,sans-serif" font-size="16" font-weight="600">{html.escape(title)}</text>',
    ]

    row_y: dict[str, int] = {}
    for idx, sp in enumerate(speakers):
        y = top_pad + idx * row_height
        row_y[sp] = y
        bg = "#1e293b" if idx % 2 == 0 else "#172033"
        elements.append(f'<rect x="{label_pad}" y="{y}" width="{plot_w}" height="{row_height - 4}" fill="{bg}" rx="4"/>')
        elements.append(
            f'<text x="16" y="{y + row_height // 2 + 1}" fill="#e2e8f0" font-family="system-ui,sans-serif" font-size="13">{html.escape(sp[:16])}</text>'
        )

    for t in norm:
        x = label_pad + (t["start_sec"] - min_t) / span * plot_w
        w = max(2.0, t["duration_sec"] / span * plot_w)
        y = row_y[t["speaker"]] + 4
        h = max(8, row_height - 12)
        fill = color_map[t["speaker"]]
        stroke = ' stroke="#facc15" stroke-width="2"' if t["duration_sec"] > max_monologue_sec else ""
        elements.append(
            f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{h}" fill="{fill}" rx="3"{stroke}>'
            f'<title>{html.escape(t["speaker"])}: {t["start_sec"]:.1f}s - {t["end_sec"]:.1f}s</title></rect>'
        )

    elements.append(
        f'<text x="{label_pad}" y="{height - 8}" fill="#94a3b8" font-family="system-ui,sans-serif" font-size="11">{min_t:.0f}s</text>'
    )
    elements.append(
        f'<text x="{label_pad + plot_w}" y="{height - 8}" text-anchor="end" fill="#94a3b8" font-family="system-ui,sans-serif" font-size="11">{max_t:.0f}s</text>'
    )
    elements.append("</svg>")

    return {
        "width": int(width),
        "height": height,
        "speaker_count": len(speakers),
        "turn_count": len(norm),
        "svg": "\n".join(elements),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for dialogue-pace-map."""
    args = arguments or {}
    if name == "analyze_turn_taking":
        return analyze_turn_taking(**args)
    if name == "detect_monologue_spikes":
        return detect_monologue_spikes(**args)
    if name == "build_transition_matrix":
        return build_transition_matrix(**args)
    if name == "render_timeline_svg":
        return render_timeline_svg(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Conversation Turn-Taking & Pacing Visualizer CLI")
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
