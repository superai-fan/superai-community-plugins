"""Pure Python 3.12 stdlib BPM delay/LFO table, tap-tempo analyzer, and polyrhythm lab."""

from __future__ import annotations

import argparse
import json
import math
import statistics
from typing import Any

PLUGIN_ID = "superai-music-tempo-tap"

NOTE_DIVISIONS: list[tuple[str, float]] = [
    ("1/1", 4.0),
    ("1/2", 2.0),
    ("1/4", 1.0),
    ("1/8", 0.5),
    ("1/16", 0.25),
    ("1/32", 0.125),
    ("1/64", 0.0625),
]

TEMPO_MARKINGS: list[tuple[float, str]] = [
    (40, "Grave"),
    (60, "Largo"),
    (66, "Larghetto"),
    (76, "Adagio"),
    (108, "Andante"),
    (120, "Moderato"),
    (156, "Allegro"),
    (176, "Vivace"),
    (200, "Presto"),
    (999, "Prestissimo"),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "tempo_delay_table",
        "description": "Calculate straight, dotted, and triplet note durations in ms and LFO rates in Hz from BPM.",
        "inputSchema": {
            "type": "object",
            "required": ["bpm"],
            "properties": {
                "bpm": {"type": "number", "minimum": 20, "maximum": 400},
                "beats_per_bar": {"type": "integer", "minimum": 1, "maximum": 16, "default": 4},
            },
        },
    },
    {
        "name": "analyze_tap_tempo",
        "description": "Analyze tap timestamps (seconds or ms) into BPM, median BPM, jitter CV, and tempo stability.",
        "inputSchema": {
            "type": "object",
            "required": ["timestamps"],
            "properties": {
                "timestamps": {"type": "array", "items": {"type": "number"}},
                "unit": {"type": "string", "enum": ["seconds", "ms"], "default": "seconds"},
            },
        },
    },
    {
        "name": "build_polyrhythm_grid",
        "description": "Generate an LCM step grid, ASCII view, and ms hit timestamps for an a:b polyrhythm.",
        "inputSchema": {
            "type": "object",
            "required": ["pulse_a", "pulse_b"],
            "properties": {
                "pulse_a": {"type": "integer", "minimum": 2, "maximum": 16},
                "pulse_b": {"type": "integer", "minimum": 2, "maximum": 16},
                "bpm": {"type": "number", "minimum": 20, "maximum": 400, "default": 120},
                "cycles": {"type": "integer", "minimum": 1, "maximum": 4, "default": 1},
            },
        },
    },
    {
        "name": "tempo_ratio_calc",
        "description": "Calculate metric modulations, time-stretch factor, and linked semitone pitch shift between two BPMs.",
        "inputSchema": {
            "type": "object",
            "required": ["src_bpm"],
            "properties": {
                "src_bpm": {"type": "number", "minimum": 20, "maximum": 400},
                "dst_bpm": {"type": "number", "minimum": 20, "maximum": 400},
            },
        },
    },
]


def _tempo_marking(bpm: float) -> str:
    for upper, name in TEMPO_MARKINGS:
        if bpm <= upper:
            return name
    return "Prestissimo"


def tempo_delay_table(bpm: float, beats_per_bar: int = 4) -> dict[str, Any]:
    """Compute straight, dotted, and triplet note durations in ms and Hz LFO rates."""
    if not (20 <= bpm <= 400):
        raise ValueError("bpm must be between 20 and 400.")
    if not (1 <= beats_per_bar <= 16):
        raise ValueError("beats_per_bar must be between 1 and 16.")
    quarter_ms = 60000.0 / bpm
    rows: list[dict[str, Any]] = []
    for label, mult in NOTE_DIVISIONS:
        straight_ms = quarter_ms * mult
        dotted_ms = straight_ms * 1.5
        triplet_ms = straight_ms * (2.0 / 3.0)
        rows.append({
            "note": label,
            "straight_ms": round(straight_ms, 2),
            "dotted_ms": round(dotted_ms, 2),
            "triplet_ms": round(triplet_ms, 2),
            "straight_hz": round(1000.0 / straight_ms, 4),
            "dotted_hz": round(1000.0 / dotted_ms, 4),
            "triplet_hz": round(1000.0 / triplet_ms, 4),
        })
    return {
        "bpm": round(float(bpm), 3),
        "beats_per_bar": beats_per_bar,
        "marking": _tempo_marking(bpm),
        "bar_duration_ms": round(quarter_ms * beats_per_bar, 2),
        "beats_per_second": round(bpm / 60.0, 4),
        "suggested_predelay_ms": {
            "tight_room_1_128": round(quarter_ms / 32.0, 2),
            "vocal_plate_1_64": round(quarter_ms / 16.0, 2),
            "hall_1_32": round(quarter_ms / 8.0, 2),
            "slapback_1_16": round(quarter_ms / 4.0, 2),
        },
        "divisions": rows,
    }


def analyze_tap_tempo(timestamps: list[float], unit: str = "seconds") -> dict[str, Any]:
    """Compute BPM, median BPM, trimmed interval stats, and jitter from tap timestamps."""
    if not isinstance(timestamps, list) or len(timestamps) < 2:
        raise ValueError("timestamps must contain at least 2 numeric values.")
    if unit not in {"seconds", "ms"}:
        raise ValueError("unit must be 'seconds' or 'ms'.")
    scale = 1000.0 if unit == "seconds" else 1.0
    ms_vals = [float(t) * scale for t in timestamps]
    intervals = [ms_vals[i] - ms_vals[i - 1] for i in range(1, len(ms_vals))]
    if any(dt <= 0 for dt in intervals):
        raise ValueError("timestamps must be strictly increasing.")

    mean_ioi = statistics.mean(intervals)
    med_ioi = statistics.median(intervals)
    std_ioi = statistics.stdev(intervals) if len(intervals) >= 2 else 0.0
    cv = (std_ioi / mean_ioi) if mean_ioi else 0.0

    # Outlier-resistant trimmed mean dropping intervals beyond 25% of median
    trimmed = [dt for dt in intervals if 0.75 * med_ioi <= dt <= 1.25 * med_ioi] or intervals
    trimmed_ioi = statistics.mean(trimmed)
    trimmed_bpm = 60000.0 / trimmed_ioi

    if cv < 0.03:
        stability = "locked"
    elif cv < 0.07:
        stability = "steady"
    elif cv < 0.14:
        stability = "moderate_drift"
    else:
        stability = "loose"

    return {
        "tap_count": len(timestamps),
        "interval_count": len(intervals),
        "mean_bpm": round(60000.0 / mean_ioi, 2),
        "median_bpm": round(60000.0 / med_ioi, 2),
        "trimmed_bpm": round(trimmed_bpm, 2),
        "marking": _tempo_marking(trimmed_bpm),
        "mean_interval_ms": round(mean_ioi, 2),
        "std_dev_ms": round(std_ioi, 2),
        "jitter_cv": round(cv, 4),
        "outliers_dropped": len(intervals) - len(trimmed),
        "stability": stability,
        "intervals_ms": [round(dt, 2) for dt in intervals],
    }


def build_polyrhythm_grid(
    pulse_a: int,
    pulse_b: int,
    bpm: float = 120.0,
    cycles: int = 1,
) -> dict[str, Any]:
    """Generate an LCM-based polyrhythm step grid with ASCII view and ms hit times."""
    if not (2 <= pulse_a <= 16 and 2 <= pulse_b <= 16):
        raise ValueError("pulse_a and pulse_b must be integers between 2 and 16.")
    if not (20 <= bpm <= 400):
        raise ValueError("bpm must be between 20 and 400.")
    if not (1 <= cycles <= 4):
        raise ValueError("cycles must be between 1 and 4.")
    cycle_steps = math.lcm(pulse_a, pulse_b)
    step_a = cycle_steps // pulse_a
    step_b = cycle_steps // pulse_b
    total_steps = cycle_steps * cycles
    # One full cycle spans pulse_a beats at the given BPM
    cycle_ms = (60000.0 / bpm) * pulse_a
    step_ms = cycle_ms / cycle_steps

    track_a = [1 if (i % step_a == 0) else 0 for i in range(total_steps)]
    track_b = [1 if (i % step_b == 0) else 0 for i in range(total_steps)]
    coincidences = [i for i in range(total_steps) if track_a[i] and track_b[i]]
    events = [
        {
            "step": i,
            "time_ms": round(i * step_ms, 2),
            "hit_a": bool(track_a[i]),
            "hit_b": bool(track_b[i]),
        }
        for i in range(total_steps)
        if track_a[i] or track_b[i]
    ]
    ascii_lines = [
        f"Ratio {pulse_a}:{pulse_b} (LCM={cycle_steps} steps/cycle, {round(cycle_ms, 1)} ms/cycle)",
        f"A({pulse_a:2d}): " + " ".join("X" if v else "." for v in track_a),
        f"B({pulse_b:2d}): " + " ".join("O" if v else "." for v in track_b),
        "Both : " + " ".join("*" if (a and b) else "." for a, b in zip(track_a, track_b)),
    ]
    return {
        "ratio": f"{pulse_a}:{pulse_b}",
        "gcd": math.gcd(pulse_a, pulse_b),
        "steps_per_cycle": cycle_steps,
        "total_steps": total_steps,
        "cycle_ms": round(cycle_ms, 2),
        "step_ms": round(step_ms, 2),
        "coincidence_steps": coincidences,
        "track_a": track_a,
        "track_b": track_b,
        "events": events,
        "ascii": "\n".join(ascii_lines),
    }


def tempo_ratio_calc(src_bpm: float, dst_bpm: float | None = None) -> dict[str, Any]:
    """Compute metric-modulation target tempos and optional time-stretch/pitch-shift ratios."""
    if not (20 <= src_bpm <= 400):
        raise ValueError("src_bpm must be between 20 and 400.")
    out: dict[str, Any] = {
        "src_bpm": round(float(src_bpm), 3),
        "marking": _tempo_marking(src_bpm),
        "modulations": {
            "half_time": round(src_bpm * 0.5, 2),
            "double_time": round(src_bpm * 2.0, 2),
            "triplet_feel_2_3": round(src_bpm * (2.0 / 3.0), 2),
            "triplet_accel_3_2": round(src_bpm * 1.5, 2),
            "dotted_quarter_3_4": round(src_bpm * 0.75, 2),
            "dotted_accel_4_3": round(src_bpm * (4.0 / 3.0), 2),
        },
    }
    if dst_bpm is not None:
        if not (20 <= dst_bpm <= 400):
            raise ValueError("dst_bpm must be between 20 and 400.")
        speed_ratio = dst_bpm / src_bpm
        duration_stretch = src_bpm / dst_bpm
        semitones = 12.0 * math.log2(speed_ratio)
        out["comparison"] = {
            "dst_bpm": round(float(dst_bpm), 3),
            "speed_ratio": round(speed_ratio, 5),
            "percent_change": round((speed_ratio - 1.0) * 100.0, 2),
            "duration_stretch_factor": round(duration_stretch, 5),
            "varispeed_pitch_semitones": round(semitones, 3),
            "varispeed_pitch_cents": round(semitones * 100.0, 1),
        }
    return out


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "tempo_delay_table":
        return tempo_delay_table(**args)
    if name == "analyze_tap_tempo":
        return analyze_tap_tempo(**args)
    if name == "build_polyrhythm_grid":
        return build_polyrhythm_grid(**args)
    if name == "tempo_ratio_calc":
        return tempo_ratio_calc(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="BPM, Delay-Time & Polyrhythm Calculator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    parsed = parser.parse_args()
    if parsed.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
