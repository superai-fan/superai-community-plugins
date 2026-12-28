"""Subtitle CPS/WPM Readability & Semantic Line Breaker using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-subtitle-read-qa"

DANGLING_WORDS = {
    "a", "an", "the", "to", "of", "in", "on", "at", "by", "for", "with",
    "and", "or", "but", "is", "are", "was", "were", "that", "this", "from",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_subtitle_readability",
        "description": "Audit SRT/VTT cues for CPS, WPM, CJK-aware line width, balance, and shot-boundary clearance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "max_cps": {"type": "number", "default": 20.0},
                "max_wpm": {"type": "number", "default": 180.0},
                "max_line_width": {"type": "number", "default": 42.0},
                "max_lines": {"type": "integer", "default": 2},
                "shot_cuts_ms": {"type": "array", "items": {"type": "integer"}},
                "shot_clearance_ms": {"type": "integer", "default": 80},
            },
            "required": ["content"],
        },
    },
    {
        "name": "rebalance_subtitle_lines",
        "description": "Reflow SRT/VTT cues into semantically balanced two-line blocks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "max_line_width": {"type": "number", "default": 42.0},
                "output_format": {"type": "string", "enum": ["srt", "vtt"], "default": "srt"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "snap_to_shot_boundaries",
        "description": "Snap SRT/VTT cue edges to nearby shot cuts with configurable clearance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "shot_cuts_ms": {"type": "array", "items": {"type": "integer"}},
                "snap_window_ms": {"type": "integer", "default": 250},
                "clearance_ms": {"type": "integer", "default": 80},
                "output_format": {"type": "string", "enum": ["srt", "vtt"], "default": "srt"},
            },
            "required": ["content", "shot_cuts_ms"],
        },
    },
    {
        "name": "summarize_reading_profile",
        "description": "Summarize subtitle CPS/WPM/duration percentiles and compute an overall A-D readability grade.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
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


def _ms_to_srt(ms: int) -> str:
    safe = max(0, int(round(ms)))
    h, rem = divmod(safe, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, millis = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{millis:03d}"


def _ms_to_vtt(ms: int) -> str:
    return _ms_to_srt(ms).replace(",", ".")


def _visual_width(text: str) -> float:
    width = 0.0
    for ch in text:
        if "\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f" or "\uff00" <= ch <= "\uffef":
            width += 2.0
        else:
            width += 1.0
    return width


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
        text_lines = [re.sub(r"<[^>]+>", "", ln).strip() for ln in lines[ts_idx + 1 :] if ln.strip()]
        if not text_lines:
            continue
        cues.append(
            {
                "index": len(cues) + 1,
                "start_ms": _ts_to_ms(hit.group("s")),
                "end_ms": _ts_to_ms(hit.group("e")),
                "text": "\n".join(text_lines),
            }
        )
    if not cues:
        raise ValueError("No valid SRT/VTT cues found.")
    return cues


def _format_cues(cues: list[dict[str, Any]], output_format: str) -> str:
    if output_format == "srt":
        return "\n\n".join(
            f"{i}\n{_ms_to_srt(c['start_ms'])} --> {_ms_to_srt(c['end_ms'])}\n{c['text']}"
            for i, c in enumerate(cues, start=1)
        ) + "\n"
    if output_format == "vtt":
        rows = ["WEBVTT"]
        rows.extend(f"{_ms_to_vtt(c['start_ms'])} --> {_ms_to_vtt(c['end_ms'])}\n{c['text']}" for c in cues)
        return "\n\n".join(rows) + "\n"
    raise ValueError(f"Unsupported output_format: {output_format}")


def _cue_reading_metrics(cue: dict[str, Any]) -> dict[str, Any]:
    dur_sec = max(0.001, (cue["end_ms"] - cue["start_ms"]) / 1000.0)
    lines = cue["text"].splitlines()
    flat = " ".join(lines)
    non_space_chars = len(re.sub(r"\s+", "", flat))
    latin_words = len(re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?", flat))
    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", flat))
    est_words = latin_words + cjk_chars / 1.8
    widths = [_visual_width(ln) for ln in lines]
    balance_ratio = (min(widths) / max(widths)) if len(widths) >= 2 and max(widths) > 0 else 1.0
    return {
        "duration_sec": round(dur_sec, 3),
        "cps": round(non_space_chars / dur_sec, 2),
        "wpm": round(est_words / (dur_sec / 60.0), 1),
        "line_count": len(lines),
        "max_line_width": round(max(widths) if widths else 0.0, 1),
        "balance_ratio": round(balance_ratio, 3),
    }


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * pct
    lo = int(math.floor(idx))
    hi = min(len(ordered) - 1, lo + 1)
    frac = idx - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def _semantic_two_line_split(text: str, max_line_width: float) -> str:
    flat = re.sub(r"\s+", " ", text.replace("\n", " ")).strip()
    if _visual_width(flat) <= max_line_width:
        return flat

    has_cjk = bool(re.search(r"[\u4e00-\u9fff]", flat))
    if has_cjk and " " not in flat:
        best_pos = len(flat) // 2
        best_score = 1e9
        for idx in range(1, len(flat)):
            left, right = flat[:idx], flat[idx:]
            lw, rw = _visual_width(left), _visual_width(right)
            score = abs(lw - rw)
            if left[-1] in "，。；：、！？,.!?;:":
                score -= 10.0
            if lw > max_line_width or rw > max_line_width:
                score += 20.0
            if score < best_score:
                best_score = score
                best_pos = idx
        return f"{flat[:best_pos].strip()}\n{flat[best_pos:].strip()}"

    words = flat.split(" ")
    if len(words) < 2:
        return flat
    best_split = 1
    best_cost = 1e9
    for idx in range(1, len(words)):
        left = " ".join(words[:idx])
        right = " ".join(words[idx:])
        lw, rw = _visual_width(left), _visual_width(right)
        cost = abs(lw - rw)
        last_word = words[idx - 1]
        if last_word[-1] in ",.;:!?":
            cost -= 8.0
        clean_last = re.sub(r"[^a-zA-Z]", "", last_word).lower()
        if clean_last in DANGLING_WORDS:
            cost += 12.0
        if lw > max_line_width:
            cost += (lw - max_line_width) * 5.0
        if rw > max_line_width:
            cost += (rw - max_line_width) * 5.0
        if cost < best_cost:
            best_cost = cost
            best_split = idx
    return f"{' '.join(words[:best_split])}\n{' '.join(words[best_split:])}"


def audit_subtitle_readability(
    content: str,
    max_cps: float = 20.0,
    max_wpm: float = 180.0,
    max_line_width: float = 42.0,
    max_lines: int = 2,
    shot_cuts_ms: list[int] | None = None,
    shot_clearance_ms: int = 80,
) -> dict[str, Any]:
    """Audit SRT/VTT cues for readability speed, width, balance, and shot-cut clearance."""
    cues = _parse_cues(content)
    cuts = sorted(int(c) for c in (shot_cuts_ms or []))
    issues: list[dict[str, Any]] = []
    cue_reports: list[dict[str, Any]] = []

    for cue in cues:
        m = _cue_reading_metrics(cue)
        cue_reports.append({"index": cue["index"], **m})
        idx = cue["index"]
        if m["cps"] > max_cps:
            issues.append({"cue": idx, "severity": "warning", "code": "high_cps", "detail": f"cps={m['cps']}>{max_cps}"})
        if m["wpm"] > max_wpm:
            issues.append({"cue": idx, "severity": "warning", "code": "high_wpm", "detail": f"wpm={m['wpm']}>{max_wpm}"})
        if m["line_count"] > max_lines:
            issues.append({"cue": idx, "severity": "error", "code": "too_many_lines", "detail": f"lines={m['line_count']}"})
        if m["max_line_width"] > max_line_width:
            issues.append(
                {"cue": idx, "severity": "warning", "code": "line_too_wide", "detail": f"width={m['max_line_width']}>{max_line_width}"}
            )
        if m["line_count"] == 2 and m["balance_ratio"] < 0.45:
            issues.append(
                {"cue": idx, "severity": "info", "code": "unbalanced_lines", "detail": f"ratio={m['balance_ratio']}"}
            )
        for cut in cuts:
            if cue["start_ms"] < cut < cue["end_ms"]:
                if min(cut - cue["start_ms"], cue["end_ms"] - cut) < shot_clearance_ms * 3:
                    issues.append(
                        {"cue": idx, "severity": "warning", "code": "shot_cut_violation", "detail": f"crosses cut={cut}ms"}
                    )
            elif 0 < abs(cue["start_ms"] - cut) < shot_clearance_ms or 0 < abs(cue["end_ms"] - cut) < shot_clearance_ms:
                issues.append(
                    {"cue": idx, "severity": "info", "code": "tight_shot_clearance", "detail": f"near cut={cut}ms"}
                )

    error_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "cue_count": len(cues),
        "issue_count": len(issues),
        "error_count": error_count,
        "passed": error_count == 0,
        "issues": issues,
        "cue_metrics": cue_reports,
    }


def rebalance_subtitle_lines(
    content: str,
    max_line_width: float = 42.0,
    output_format: str = "srt",
) -> dict[str, Any]:
    """Reflow SRT/VTT cue text into semantically balanced two-line blocks."""
    cues = _parse_cues(content)
    changed = 0
    out_cues: list[dict[str, Any]] = []
    for cue in cues:
        new_text = _semantic_two_line_split(cue["text"], max_line_width=max_line_width)
        if new_text != cue["text"]:
            changed += 1
        out_cues.append({**cue, "text": new_text})
    return {
        "cue_count": len(out_cues),
        "rebalanced_count": changed,
        "output_format": output_format,
        "content": _format_cues(out_cues, output_format),
    }


def snap_to_shot_boundaries(
    content: str,
    shot_cuts_ms: list[int],
    snap_window_ms: int = 250,
    clearance_ms: int = 80,
    output_format: str = "srt",
) -> dict[str, Any]:
    """Snap subtitle cue boundaries to nearby video shot cuts respecting clearance."""
    cues = _parse_cues(content)
    cuts = sorted(int(c) for c in shot_cuts_ms)
    adjustments = 0
    out_cues: list[dict[str, Any]] = []

    for cue in cues:
        s_ms, e_ms = cue["start_ms"], cue["end_ms"]
        for cut in cuts:
            if abs(s_ms - cut) <= snap_window_ms:
                candidate = cut + clearance_ms
                if candidate < e_ms - 300:
                    s_ms = candidate
                    adjustments += 1
                    break
        for cut in cuts:
            if abs(e_ms - cut) <= snap_window_ms:
                candidate = max(s_ms + 300, cut - clearance_ms)
                e_ms = candidate
                adjustments += 1
                break
        out_cues.append({**cue, "start_ms": s_ms, "end_ms": e_ms})

    return {
        "cue_count": len(out_cues),
        "adjustments": adjustments,
        "output_format": output_format,
        "content": _format_cues(out_cues, output_format),
    }


def summarize_reading_profile(content: str) -> dict[str, Any]:
    """Compute CPS/WPM/duration percentiles and an overall readability grade."""
    cues = _parse_cues(content)
    metrics = [_cue_reading_metrics(c) for c in cues]
    cps_vals = [m["cps"] for m in metrics]
    wpm_vals = [m["wpm"] for m in metrics]
    dur_vals = [m["duration_sec"] for m in metrics]
    width_vals = [m["max_line_width"] for m in metrics]

    p95_cps = _percentile(cps_vals, 0.95)
    p95_wpm = _percentile(wpm_vals, 0.95)
    if p95_cps <= 17.0 and p95_wpm <= 165.0:
        grade = "A"
    elif p95_cps <= 20.0 and p95_wpm <= 185.0:
        grade = "B"
    elif p95_cps <= 24.0:
        grade = "C"
    else:
        grade = "D"

    return {
        "cue_count": len(cues),
        "grade": grade,
        "avg_cps": round(sum(cps_vals) / len(cps_vals), 2),
        "p95_cps": round(p95_cps, 2),
        "max_cps": round(max(cps_vals), 2),
        "avg_wpm": round(sum(wpm_vals) / len(wpm_vals), 1),
        "p95_wpm": round(p95_wpm, 1),
        "avg_duration_sec": round(sum(dur_vals) / len(dur_vals), 2),
        "max_line_width": round(max(width_vals), 1),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for subtitle-read-qa."""
    args = arguments or {}
    if name == "audit_subtitle_readability":
        return audit_subtitle_readability(**args)
    if name == "rebalance_subtitle_lines":
        return rebalance_subtitle_lines(**args)
    if name == "snap_to_shot_boundaries":
        return snap_to_shot_boundaries(**args)
    if name == "summarize_reading_profile":
        return summarize_reading_profile(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Subtitle CPS/WPM Readability & Line Breaker CLI")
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
