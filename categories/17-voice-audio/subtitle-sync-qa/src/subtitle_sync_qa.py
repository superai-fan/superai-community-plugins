"""Multi-Language Subtitle Sync & Gap Auditor using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-subtitle-sync-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compare_track_sync",
        "description": "Compare a target SRT/VTT track against a reference track for drift, missing cues, and duration anomalies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reference": {"type": "string"},
                "target": {"type": "string"},
                "match_tolerance_ms": {"type": "integer", "default": 1500},
                "max_offset_ms": {"type": "integer", "default": 400},
                "min_dur_ratio": {"type": "number", "default": 0.5},
                "max_dur_ratio": {"type": "number", "default": 2.0},
            },
            "required": ["reference", "target"],
        },
    },
    {
        "name": "audit_multilang_pack",
        "description": "Audit a multi-language dictionary of SRT/VTT tracks against a reference language.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tracks": {"type": "object", "description": "Mapping of lang_code -> SRT/VTT string."},
                "reference_lang": {"type": "string"},
                "match_tolerance_ms": {"type": "integer", "default": 1500},
                "max_offset_ms": {"type": "integer", "default": 400},
            },
            "required": ["tracks", "reference_lang"],
        },
    },
    {
        "name": "detect_orphan_flashes",
        "description": "Detect ultra-short micro-flash cues and tiny inter-cue flicker gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "min_flash_ms": {"type": "integer", "default": 500},
                "min_gap_ms": {"type": "integer", "default": 40},
            },
            "required": ["content"],
        },
    },
    {
        "name": "estimate_track_drift",
        "description": "Fit linear timing drift t_target = a * t_ref + b between paired reference and target cues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reference": {"type": "string"},
                "target": {"type": "string"},
                "match_tolerance_ms": {"type": "integer", "default": 3000},
            },
            "required": ["reference", "target"],
        },
    },
]


def _ts_to_ms(raw: str) -> int:
    parts = raw.strip().replace(",", ".").split(":")
    if len(parts) == 3:
        h, m, s = int(parts[0]), int(parts[1]), float(parts[2])
    elif len(parts) == 2:
        h, m, s = 0, int(parts[0]), float(parts[1])
    else:
        raise ValueError(f"Invalid subtitle timestamp: {raw}")
    return int(round((h * 3600.0 + m * 60.0 + s) * 1000.0))


def _parse_cues(content: str) -> list[dict[str, Any]]:
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Subtitle content must be a non-empty string.")
    normalized = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n\s*\n+", normalized.strip())
    ts_pat = r"^(?P<s>\d{1,2}:\d{2}(?::\d{2})?[.,]\d{1,3})\s*-->\s*(?P<e>\d{1,2}:\d{2}(?::\d{2})?[.,]\d{1,3})(?:\s+.*)?$"
    cues: list[dict[str, Any]] = []
    for block in blocks:
        lines = [ln.rstrip() for ln in block.splitlines()]
        if not lines or lines[0].strip().startswith(("WEBVTT", "NOTE", "STYLE")):
            continue
        hit = None
        ts_idx = -1
        for i, ln in enumerate(lines[:3]):
            m = re.match(ts_pat, ln.strip())
            if m:
                hit = m
                ts_idx = i
                break
        if hit is None:
            continue
        text = " ".join(ln.strip() for ln in lines[ts_idx + 1 :] if ln.strip()).strip()
        if not text:
            continue
        s_ms, e_ms = _ts_to_ms(hit.group("s")), _ts_to_ms(hit.group("e"))
        cues.append({"index": len(cues) + 1, "start_ms": s_ms, "end_ms": e_ms, "dur_ms": max(1, e_ms - s_ms), "text": text})
    if not cues:
        raise ValueError("No valid SRT/VTT cues found.")
    return cues


def _median(vals: list[float]) -> float:
    if not vals:
        return 0.0
    ordered = sorted(vals)
    mid = len(ordered) // 2
    return ordered[mid] if len(ordered) % 2 == 1 else (ordered[mid - 1] + ordered[mid]) / 2.0


def _pair_cues(ref: list[dict[str, Any]], tgt: list[dict[str, Any]], tolerance_ms: int) -> tuple[list[tuple[dict[str, Any], dict[str, Any]]], list[int], list[int]]:
    used_tgt: set[int] = set()
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    missing_ref: list[int] = []

    for r_cue in ref:
        r_mid = (r_cue["start_ms"] + r_cue["end_ms"]) / 2.0
        best_j = -1
        best_dist = tolerance_ms + 1
        for j, t_cue in enumerate(tgt):
            if j in used_tgt:
                continue
            t_mid = (t_cue["start_ms"] + t_cue["end_ms"]) / 2.0
            dist = abs(r_mid - t_mid)
            if dist <= tolerance_ms and dist < best_dist:
                best_dist = dist
                best_j = j
        if best_j >= 0:
            used_tgt.add(best_j)
            pairs.append((r_cue, tgt[best_j]))
        else:
            missing_ref.append(r_cue["index"])

    extra_tgt = [tgt[j]["index"] for j in range(len(tgt)) if j not in used_tgt]
    return pairs, missing_ref, extra_tgt


def compare_track_sync(
    reference: str,
    target: str,
    match_tolerance_ms: int = 1500,
    max_offset_ms: int = 400,
    min_dur_ratio: float = 0.5,
    max_dur_ratio: float = 2.0,
) -> dict[str, Any]:
    """Compare a localized track against a reference track for drift and cue parity."""
    ref_cues = _parse_cues(reference)
    tgt_cues = _parse_cues(target)
    pairs, missing_ref, extra_tgt = _pair_cues(ref_cues, tgt_cues, match_tolerance_ms)

    offsets = [t["start_ms"] - r["start_ms"] for r, t in pairs]
    abs_offsets = [abs(o) for o in offsets]
    dur_anomalies: list[dict[str, Any]] = []
    drift_violations: list[dict[str, Any]] = []

    for r, t in pairs:
        off = t["start_ms"] - r["start_ms"]
        if abs(off) > max_offset_ms:
            drift_violations.append({"ref_cue": r["index"], "tgt_cue": t["index"], "offset_ms": off})
        ratio = t["dur_ms"] / max(1, r["dur_ms"])
        if ratio < min_dur_ratio or ratio > max_dur_ratio:
            dur_anomalies.append({"ref_cue": r["index"], "tgt_cue": t["index"], "dur_ratio": round(ratio, 2)})

    med_off = _median([float(o) for o in offsets])
    max_abs = max(abs_offsets) if abs_offsets else 0
    score = max(
        0,
        min(
            100,
            int(
                round(
                    100
                    - len(missing_ref) * 12
                    - len(extra_tgt) * 8
                    - len(drift_violations) * 6
                    - len(dur_anomalies) * 4
                )
            ),
        ),
    )
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 55 else "D"))
    return {
        "reference_count": len(ref_cues),
        "target_count": len(tgt_cues),
        "matched_count": len(pairs),
        "missing_ref_cues": missing_ref,
        "extra_target_cues": extra_tgt,
        "median_offset_ms": round(med_off, 1),
        "max_abs_offset_ms": max_abs,
        "drift_violation_count": len(drift_violations),
        "drift_violations": drift_violations,
        "duration_anomaly_count": len(dur_anomalies),
        "duration_anomalies": dur_anomalies,
        "sync_score": score,
        "grade": grade,
        "passed": len(missing_ref) == 0 and len(drift_violations) == 0,
    }


def detect_orphan_flashes(
    content: str,
    min_flash_ms: int = 500,
    min_gap_ms: int = 40,
) -> dict[str, Any]:
    """Detect ultra-short micro-flash cues and narrow flicker gaps."""
    cues = _parse_cues(content)
    flashes: list[dict[str, Any]] = []
    flicker_gaps: list[dict[str, Any]] = []

    for idx, cue in enumerate(cues):
        if cue["dur_ms"] < min_flash_ms:
            flashes.append({"cue": cue["index"], "duration_ms": cue["dur_ms"], "text": cue["text"][:40]})
        if idx > 0:
            gap = cue["start_ms"] - cues[idx - 1]["end_ms"]
            if 0 <= gap < min_gap_ms:
                flicker_gaps.append({"before_cue": cues[idx - 1]["index"], "after_cue": cue["index"], "gap_ms": gap})

    return {
        "cue_count": len(cues),
        "flash_count": len(flashes),
        "flicker_gap_count": len(flicker_gaps),
        "flashes": flashes,
        "flicker_gaps": flicker_gaps,
        "passed": len(flashes) == 0,
    }


def estimate_track_drift(
    reference: str,
    target: str,
    match_tolerance_ms: int = 3000,
) -> dict[str, Any]:
    """Fit linear drift t_target = slope * t_ref + intercept_ms between paired cues."""
    ref_cues = _parse_cues(reference)
    tgt_cues = _parse_cues(target)
    pairs, _, _ = _pair_cues(ref_cues, tgt_cues, match_tolerance_ms)
    if len(pairs) < 2:
        raise ValueError("At least 2 matched cue pairs are required to estimate linear drift.")

    xs = [float(r["start_ms"]) for r, _ in pairs]
    ys = [float(t["start_ms"]) for _, t in pairs]
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    denom = sum((x - mx) ** 2 for x in xs)
    slope = (sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom) if denom > 0.0 else 1.0
    intercept = my - slope * mx
    residuals = [abs(y - (slope * x + intercept)) for x, y in zip(xs, ys)]

    if abs(slope - 1.0) > 0.002:
        diagnosis = "linear_speed_drift"
    elif abs(intercept) > 250.0:
        diagnosis = "constant_offset"
    else:
        diagnosis = "in_sync"

    return {
        "matched_pairs": len(pairs),
        "slope_a": round(slope, 6),
        "intercept_b_ms": round(intercept, 1),
        "mean_residual_ms": round(sum(residuals) / len(residuals), 1),
        "diagnosis": diagnosis,
    }


def audit_multilang_pack(
    tracks: dict[str, str],
    reference_lang: str,
    match_tolerance_ms: int = 1500,
    max_offset_ms: int = 400,
) -> dict[str, Any]:
    """Audit a dictionary of localized SRT/VTT tracks against reference_lang."""
    if reference_lang not in tracks:
        raise ValueError(f"reference_lang '{reference_lang}' not found in tracks.")
    ref_content = tracks[reference_lang]
    results: dict[str, dict[str, Any]] = {}
    failing_langs: list[str] = []

    for lang, content in sorted(tracks.items()):
        if lang == reference_lang:
            continue
        rep = compare_track_sync(
            ref_content,
            content,
            match_tolerance_ms=match_tolerance_ms,
            max_offset_ms=max_offset_ms,
        )
        results[lang] = rep
        if not rep["passed"]:
            failing_langs.append(lang)

    avg_score = round(sum(r["sync_score"] for r in results.values()) / max(1, len(results)), 1)
    return {
        "reference_lang": reference_lang,
        "language_count": len(results),
        "avg_sync_score": avg_score,
        "failing_languages": failing_langs,
        "passed": len(failing_langs) == 0,
        "reports": results,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for subtitle-sync-qa."""
    args = arguments or {}
    if name == "compare_track_sync":
        return compare_track_sync(**args)
    if name == "audit_multilang_pack":
        return audit_multilang_pack(**args)
    if name == "detect_orphan_flashes":
        return detect_orphan_flashes(**args)
    if name == "estimate_track_drift":
        return estimate_track_drift(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Language Subtitle Sync & Gap Auditor CLI")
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
