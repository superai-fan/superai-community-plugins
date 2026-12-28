"""Pure-Python bilingual SRT/WebVTT line-count, expansion-ratio, and omission QA."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-subtitle-lang-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_bilingual_subtitles",
        "description": "Audit source vs translated SRT/WebVTT tracks for cue-count parity, timing drift, line count, expansion ratios, untranslated text, and punctuation parity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_sub": {"type": "string"},
                "target_sub": {"type": "string"},
                "pair_mode": {"type": "string", "enum": ["en_to_zh", "zh_to_en", "generic"], "default": "en_to_zh"},
                "min_ratio": {"type": "number"},
                "max_ratio": {"type": "number"},
                "max_time_drift_ms": {"type": "integer", "default": 250},
                "max_lines": {"type": "integer", "default": 2},
            },
            "required": ["source_sub", "target_sub"],
        },
    },
    {
        "name": "find_untranslated_cues",
        "description": "Detect identical source/target cues or missing target-script cues indicating untranslated lines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_sub": {"type": "string"},
                "target_sub": {"type": "string"},
                "expect_target_cjk": {"type": "boolean", "default": True},
            },
            "required": ["source_sub", "target_sub"],
        },
    },
    {
        "name": "compute_length_ratio_stats",
        "description": "Compute min/median/p95/max target-to-source length ratios and flag outlier cues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_sub": {"type": "string"},
                "target_sub": {"type": "string"},
                "pair_mode": {"type": "string", "enum": ["en_to_zh", "zh_to_en", "generic"], "default": "en_to_zh"},
            },
            "required": ["source_sub", "target_sub"],
        },
    },
    {
        "name": "build_bilingual_cue_report",
        "description": "Render a Markdown QA summary table highlighting flagged bilingual subtitle cues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_sub": {"type": "string"},
                "target_sub": {"type": "string"},
                "pair_mode": {"type": "string", "enum": ["en_to_zh", "zh_to_en", "generic"], "default": "en_to_zh"},
            },
            "required": ["source_sub", "target_sub"],
        },
    },
]


def _default_ratio_bounds(pair_mode: str) -> tuple[float, float]:
    if pair_mode == "en_to_zh":
        return 0.18, 0.75
    if pair_mode == "zh_to_en":
        return 1.35, 5.5
    return 0.45, 2.2


def _parse_ts_ms(ts: str) -> int:
    m = re.match(r"^(\d{1,2}):(\d{2}):(\d{2})[.,](\d{1,3})$", ts.strip())
    if not m:
        raise ValueError(f"Invalid subtitle timestamp: {ts}")
    h, mn, sec, frac = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4).ljust(3, "0"))
    return ((h * 3600) + (mn * 60) + sec) * 1000 + frac


def _parse_subtitles(content: str) -> list[dict[str, Any]]:
    if not isinstance(content, str):
        raise ValueError("Subtitle content must be a string.")
    text = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []
    blocks = re.split(r"\n\s*\n", text)
    cues: list[dict[str, Any]] = []
    for block in blocks:
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        if lines[0].startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            continue
        timing_idx = -1
        for i, ln in enumerate(lines[:2]):
            if "-->" in ln:
                timing_idx = i
                break
        if timing_idx < 0:
            continue
        left, right = lines[timing_idx].split("-->", 1)
        start_ms = _parse_ts_ms(left.strip())
        end_ms = _parse_ts_ms(right.strip().split(" ", 1)[0])
        body_lines = lines[timing_idx + 1 :]
        body_text = "\n".join(body_lines)
        cues.append(
            {
                "index": len(cues) + 1,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "lines": body_lines,
                "line_count": len(body_lines),
                "text": body_text,
                "flat_text": re.sub(r"\s+", " ", body_text).strip(),
            }
        )
    return cues


def _has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def _ends_question(text: str) -> bool:
    return text.rstrip().endswith(("?", "？"))


def _ends_exclaim(text: str) -> bool:
    return text.rstrip().endswith(("!", "！"))


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    lo = int(pos)
    hi = min(len(ordered) - 1, lo + 1)
    frac = pos - lo
    return round(ordered[lo] * (1.0 - frac) + ordered[hi] * frac, 4)


def audit_bilingual_subtitles(
    source_sub: str,
    target_sub: str,
    pair_mode: str = "en_to_zh",
    min_ratio: float | None = None,
    max_ratio: float | None = None,
    max_time_drift_ms: int = 250,
    max_lines: int = 2,
) -> dict[str, Any]:
    """Audit paired source and target subtitle tracks."""
    if pair_mode not in {"en_to_zh", "zh_to_en", "generic"}:
        raise ValueError(f"Unsupported pair_mode: {pair_mode}")
    src_cues = _parse_subtitles(source_sub)
    tgt_cues = _parse_subtitles(target_sub)
    lo_def, hi_def = _default_ratio_bounds(pair_mode)
    lo = lo_def if min_ratio is None else float(min_ratio)
    hi = hi_def if max_ratio is None else float(max_ratio)

    issues: list[dict[str, Any]] = []
    if len(src_cues) != len(tgt_cues):
        issues.append(
            {
                "index": 0,
                "severity": "error",
                "code": "cue_count_mismatch",
                "detail": f"source={len(src_cues)} vs target={len(tgt_cues)}",
            }
        )

    paired_len = min(len(src_cues), len(tgt_cues))
    ratios: list[float] = []
    for i in range(paired_len):
        s_cue = src_cues[i]
        t_cue = tgt_cues[i]
        idx = i + 1
        s_flat = s_cue["flat_text"]
        t_flat = t_cue["flat_text"]
        s_len = len(s_flat)
        t_len = len(t_flat)

        start_drift = abs(s_cue["start_ms"] - t_cue["start_ms"])
        end_drift = abs(s_cue["end_ms"] - t_cue["end_ms"])
        if start_drift > max_time_drift_ms or end_drift > max_time_drift_ms:
            issues.append(
                {
                    "index": idx,
                    "severity": "warning",
                    "code": "timing_drift",
                    "detail": f"start_drift={start_drift}ms, end_drift={end_drift}ms",
                }
            )

        if t_cue["line_count"] > max_lines:
            issues.append(
                {
                    "index": idx,
                    "severity": "warning",
                    "code": "target_too_many_lines",
                    "detail": f"lines={t_cue['line_count']} > {max_lines}",
                }
            )
        if s_cue["line_count"] != t_cue["line_count"]:
            issues.append(
                {
                    "index": idx,
                    "severity": "info",
                    "code": "line_count_diff",
                    "detail": f"source_lines={s_cue['line_count']}, target_lines={t_cue['line_count']}",
                }
            )

        if not t_flat:
            issues.append({"index": idx, "severity": "error", "code": "empty_translation", "detail": s_flat})
            continue
        if s_flat and s_flat.lower() == t_flat.lower():
            issues.append({"index": idx, "severity": "error", "code": "untranslated_identical", "detail": t_flat})
        elif pair_mode == "en_to_zh" and re.search(r"[A-Za-z]{4,}", s_flat) and not _has_cjk(t_flat):
            issues.append({"index": idx, "severity": "warning", "code": "missing_cjk_translation", "detail": t_flat})

        if s_len >= 8:
            ratio = round(t_len / float(s_len), 4)
            ratios.append(ratio)
            if ratio < lo:
                issues.append({"index": idx, "severity": "warning", "code": "ratio_too_short", "detail": f"ratio={ratio} < {lo}"})
            elif ratio > hi:
                issues.append({"index": idx, "severity": "warning", "code": "ratio_too_long", "detail": f"ratio={ratio} > {hi}"})

        if _ends_question(s_flat) != _ends_question(t_flat):
            issues.append({"index": idx, "severity": "info", "code": "question_punct_mismatch", "detail": f"{s_flat} || {t_flat}"})
        if _ends_exclaim(s_flat) != _ends_exclaim(t_flat):
            issues.append({"index": idx, "severity": "info", "code": "exclaim_punct_mismatch", "detail": f"{s_flat} || {t_flat}"})

    err_count = sum(1 for item in issues if item["severity"] == "error")
    warn_count = sum(1 for item in issues if item["severity"] == "warning")
    return {
        "pair_mode": pair_mode,
        "source_cue_count": len(src_cues),
        "target_cue_count": len(tgt_cues),
        "paired_count": paired_len,
        "error_count": err_count,
        "warning_count": warn_count,
        "median_length_ratio": _percentile(ratios, 0.5),
        "passed": err_count == 0,
        "issues": issues,
    }


def find_untranslated_cues(
    source_sub: str,
    target_sub: str,
    expect_target_cjk: bool = True,
) -> dict[str, Any]:
    """Identify untranslated, empty, or identical source/target subtitle cues."""
    src_cues = _parse_subtitles(source_sub)
    tgt_cues = _parse_subtitles(target_sub)
    flagged: list[dict[str, Any]] = []
    for i in range(min(len(src_cues), len(tgt_cues))):
        s_txt = src_cues[i]["flat_text"]
        t_txt = tgt_cues[i]["flat_text"]
        reason = ""
        if not t_txt:
            reason = "empty_translation"
        elif s_txt and s_txt.lower() == t_txt.lower():
            reason = "identical_to_source"
        elif expect_target_cjk and re.search(r"[A-Za-z]{4,}", s_txt) and not _has_cjk(t_txt):
            reason = "no_cjk_characters"
        if reason:
            flagged.append({"index": i + 1, "reason": reason, "source": s_txt, "target": t_txt})
    return {
        "checked_count": min(len(src_cues), len(tgt_cues)),
        "untranslated_count": len(flagged),
        "items": flagged,
    }


def compute_length_ratio_stats(
    source_sub: str,
    target_sub: str,
    pair_mode: str = "en_to_zh",
) -> dict[str, Any]:
    """Summarize target/source length ratios across aligned subtitle cues."""
    if pair_mode not in {"en_to_zh", "zh_to_en", "generic"}:
        raise ValueError(f"Unsupported pair_mode: {pair_mode}")
    lo, hi = _default_ratio_bounds(pair_mode)
    src_cues = _parse_subtitles(source_sub)
    tgt_cues = _parse_subtitles(target_sub)
    ratios: list[float] = []
    outliers: list[dict[str, Any]] = []
    for i in range(min(len(src_cues), len(tgt_cues))):
        s_txt = src_cues[i]["flat_text"]
        t_txt = tgt_cues[i]["flat_text"]
        if len(s_txt) < 1:
            continue
        r = round(len(t_txt) / float(len(s_txt)), 4)
        ratios.append(r)
        if r < lo or r > hi:
            outliers.append({"index": i + 1, "ratio": r, "source_len": len(s_txt), "target_len": len(t_txt)})
    return {
        "pair_mode": pair_mode,
        "cue_count": len(ratios),
        "min_ratio": round(min(ratios), 4) if ratios else 0.0,
        "median_ratio": _percentile(ratios, 0.5),
        "p95_ratio": _percentile(ratios, 0.95),
        "max_ratio": round(max(ratios), 4) if ratios else 0.0,
        "expected_range": [lo, hi],
        "outlier_count": len(outliers),
        "outliers": outliers,
    }


def build_bilingual_cue_report(
    source_sub: str,
    target_sub: str,
    pair_mode: str = "en_to_zh",
) -> dict[str, Any]:
    """Generate a compact Markdown table summarizing bilingual subtitle QA issues."""
    audit = audit_bilingual_subtitles(source_sub, target_sub, pair_mode=pair_mode)
    lines = [
        f"# Bilingual Subtitle QA ({pair_mode})",
        "",
        f"- Source cues: {audit['source_cue_count']} | Target cues: {audit['target_cue_count']}",
        f"- Errors: {audit['error_count']} | Warnings: {audit['warning_count']} | Median ratio: {audit['median_length_ratio']}",
        "",
        "| Cue | Severity | Code | Detail |",
        "| --- | --- | --- | --- |",
    ]
    for item in audit["issues"]:
        safe_detail = str(item["detail"]).replace("|", "/")
        lines.append(f"| {item['index']} | {item['severity']} | {item['code']} | {safe_detail} |")
    if not audit["issues"]:
        lines.append("| - | ok | clean | No issues detected |")
    return {
        "passed": audit["passed"],
        "issue_count": len(audit["issues"]),
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "audit_bilingual_subtitles":
        return audit_bilingual_subtitles(**args)
    if name == "find_untranslated_cues":
        return find_untranslated_cues(**args)
    if name == "compute_length_ratio_stats":
        return compute_length_ratio_stats(**args)
    if name == "build_bilingual_cue_report":
        return build_bilingual_cue_report(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bilingual Subtitle Line-Count & Ratio QA CLI")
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
