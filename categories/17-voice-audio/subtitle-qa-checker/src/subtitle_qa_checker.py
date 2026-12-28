"""Subtitle QA Checker — SRT/WebVTT quality-assurance auditor & safe autofixer.

Pure Python 3.12 stdlib only. Zero external dependencies.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any
import unicodedata

PLUGIN_ID = "superai-subtitle-qa-checker"

TS_LINE_RE = re.compile(
    r"^\s*(-?)(?:(\d{1,2}):)?(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(-?)(?:(\d{1,2}):)?(\d{2}):(\d{2})[,.](\d{3})(.*)$"
)
HTML_TAG_RE = re.compile(r"<[^>]+>")
CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_subtitles",
        "description": "Audit SRT or WebVTT subtitles for CPS violations, overlapping/negative timestamps, line-length/line-count overflows, orphan words, and punctuation defects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "max_cps": {"type": "number", "description": "Max characters per second for Latin cues (default 20.0)."},
                "max_cjk_cps": {"type": "number", "description": "Max chars per second for CJK-dominant cues (default 12.0)."},
                "max_line_len": {"type": "integer", "description": "Max display width per line (default 42)."},
                "max_lines": {"type": "integer", "description": "Max lines per cue (default 2)."},
                "min_duration_ms": {"type": "integer", "description": "Minimum cue duration in ms (default 800)."},
                "max_duration_ms": {"type": "integer", "description": "Maximum cue duration in ms (default 7000)."},
            },
            "required": ["source"],
        },
    },
    {
        "name": "autofix_subtitles",
        "description": "Safely fix whitespace, ellipsis, dangling punctuation spacing, empty cues, micro-overlaps, orphan lines, and cue numbering; report before/after QA scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "max_line_len": {"type": "integer"},
                "min_gap_ms": {"type": "integer", "description": "Minimum gap enforced when trimming overlaps (default 40)."},
                "max_cps": {"type": "number"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "compare_qa_reports",
        "description": "Compare two QA audit report objects (before vs after) and report score delta and issue changes by rule.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object"},
                "after": {"type": "object"},
            },
            "required": ["before", "after"],
        },
    },
]


def _to_ms(sign: str, h: str | None, m: str, s: str, ms: str) -> int:
    hours = int(h) if h is not None else 0
    val = ((hours * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms)
    return -val if sign == "-" else val


def _format_ms(total_ms: int, sep: str) -> str:
    ms = max(0, int(round(total_ms)))
    hours, rem = divmod(ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{sep}{millis:03d}"


def _display_width(text: str) -> int:
    plain = HTML_TAG_RE.sub("", text)
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in plain)


def _parse_subtitles(source: str) -> tuple[list[dict[str, Any]], str]:
    raw = source.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not raw:
        return [], "srt"
    fmt = "vtt" if raw.startswith("WEBVTT") else "srt"
    blocks = re.split(r"\n{2,}", raw)
    cues: list[dict[str, Any]] = []
    for block in blocks:
        lines = block.split("\n")
        if fmt == "vtt" and lines[0].strip().startswith(("WEBVTT", "NOTE", "STYLE")):
            continue
        ts_idx = -1
        for i, ln in enumerate(lines[:2]):
            if TS_LINE_RE.match(ln):
                ts_idx = i
                break
        if ts_idx == -1:
            continue
        m = TS_LINE_RE.match(lines[ts_idx])
        assert m is not None
        start_ms = _to_ms(m.group(1), m.group(2), m.group(3), m.group(4), m.group(5))
        end_ms = _to_ms(m.group(6), m.group(7), m.group(8), m.group(9), m.group(10))
        cue_id = lines[0].strip() if ts_idx == 1 else str(len(cues) + 1)
        cues.append({
            "index": int(cue_id) if cue_id.isdigit() else len(cues) + 1,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "settings": m.group(11).strip(),
            "text": "\n".join(lines[ts_idx + 1 :]),
        })
    return cues, fmt


def _render_subtitles(cues: list[dict[str, Any]], fmt: str) -> str:
    if fmt == "vtt":
        blocks = ["WEBVTT"]
        for c in cues:
            suffix = f" {c['settings']}" if c.get("settings") else ""
            blocks.append(f"{_format_ms(c['start_ms'], '.')} --> {_format_ms(c['end_ms'], '.')}{suffix}\n{c['text']}")
        return "\n\n".join(blocks) + "\n"
    blocks = []
    for idx, c in enumerate(cues, start=1):
        blocks.append(f"{idx}\n{_format_ms(c['start_ms'], ',')} --> {_format_ms(c['end_ms'], ',')}\n{c['text']}")
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def _grade_for_score(score: int) -> str:
    if score >= 92:
        return "A"
    if score >= 82:
        return "B"
    if score >= 70:
        return "C"
    if score >= 55:
        return "D"
    return "F"


def audit_subtitles(
    source: str,
    max_cps: float = 20.0,
    max_cjk_cps: float = 12.0,
    max_line_len: int = 42,
    max_lines: int = 2,
    min_duration_ms: int = 800,
    max_duration_ms: int = 7000,
) -> dict[str, Any]:
    if max_cps <= 0 or max_cjk_cps <= 0:
        raise ValueError("CPS thresholds must be positive")
    cues, fmt = _parse_subtitles(source)
    issues: list[dict[str, Any]] = []
    rule_counts: Counter[str] = Counter()
    sev_counts: Counter[str] = Counter()

    def add(cue_idx: int, rule: str, severity: str, detail: str) -> None:
        issues.append({"cue": cue_idx, "rule": rule, "severity": severity, "detail": detail})
        rule_counts[rule] += 1
        sev_counts[severity] += 1

    prev_end: int | None = None
    for i, c in enumerate(cues):
        cid = i + 1
        s, e = c["start_ms"], c["end_ms"]
        dur = e - s
        if s < 0 or e < 0:
            add(cid, "negative_timestamp", "error", f"Negative timestamp: {s} -> {e}")
        if dur <= 0:
            add(cid, "invalid_duration", "error", f"Start >= end ({s} -> {e})")
        elif dur < min_duration_ms:
            add(cid, "too_short", "warning", f"Duration {dur}ms < {min_duration_ms}ms")
        elif dur > max_duration_ms:
            add(cid, "too_long", "warning", f"Duration {dur}ms > {max_duration_ms}ms")

        if prev_end is not None and s < prev_end:
            add(cid, "overlap", "error", f"Overlaps previous cue by {prev_end - s}ms")
        prev_end = e if prev_end is None else max(prev_end, e)

        text = c["text"]
        plain = HTML_TAG_RE.sub("", text).strip()
        if not plain:
            add(cid, "empty_cue", "error", "Cue text is empty")
            continue

        lines = [ln for ln in text.split("\n")]
        if len(lines) > max_lines:
            add(cid, "too_many_lines", "warning", f"{len(lines)} lines > max {max_lines}")

        for li, ln in enumerate(lines, start=1):
            w = _display_width(ln)
            if w > max_line_len:
                add(cid, "line_too_long", "warning", f"Line {li} width {w} > {max_line_len}")
            if "  " in ln:
                add(cid, "double_space", "info", f"Line {li} contains repeated spaces")
            if ln != ln.strip():
                add(cid, "edge_whitespace", "info", f"Line {li} has leading/trailing whitespace")

        if "..." in text and "…" not in text and re.search(r"\.\.\.\.+", text):
            add(cid, "bad_ellipsis", "info", "Non-standard ellipsis sequence")
        if re.search(r"\s+[,.;!?]", plain):
            add(cid, "space_before_punct", "info", "Whitespace before punctuation mark")

        if len(lines) == 2:
            second = lines[1].strip()
            if second and " " not in second and len(second) <= 10 and not CJK_CHAR_RE.search(second):
                add(cid, "orphan_word", "info", f"Single orphan word on line 2: {second!r}")

        if dur > 0:
            compact = re.sub(r"\s+", "", plain)
            cjk_cnt = len(CJK_CHAR_RE.findall(compact))
            is_cjk = cjk_cnt > max(1, len(compact) * 0.3)
            limit = max_cjk_cps if is_cjk else max_cps
            cps = len(compact) / (dur / 1000.0)
            if cps > limit:
                add(cid, "high_cps", "error" if cps > limit * 1.25 else "warning", f"CPS {cps:.1f} > {limit:.1f}")

    penalty = sev_counts["error"] * 12 + sev_counts["warning"] * 5 + sev_counts["info"] * 2
    score = max(0, 100 - penalty) if cues else 0
    return {
        "format": fmt,
        "cue_count": len(cues),
        "issue_count": len(issues),
        "qa_score": score,
        "grade": _grade_for_score(score),
        "severity_counts": dict(sev_counts),
        "rule_counts": dict(rule_counts),
        "issues": issues,
    }


def autofix_subtitles(
    source: str,
    max_line_len: int = 42,
    min_gap_ms: int = 40,
    max_cps: float = 20.0,
) -> dict[str, Any]:
    before = audit_subtitles(source, max_cps=max_cps, max_line_len=max_line_len)
    cues, fmt = _parse_subtitles(source)
    fixes: Counter[str] = Counter()
    cleaned: list[dict[str, Any]] = []

    for c in cues:
        s = c["start_ms"]
        e = c["end_ms"]
        if s < 0:
            s = 0
            fixes["clamp_negative"] += 1
        if e < s:
            e = s + 1000
            fixes["fix_inverted_duration"] += 1

        lines = []
        for raw_ln in c["text"].split("\n"):
            ln = raw_ln.strip()
            if ln != raw_ln:
                fixes["trim_whitespace"] += 1
            collapsed = re.sub(r"[ \t]{2,}", " ", ln)
            if collapsed != ln:
                fixes["collapse_spaces"] += 1
                ln = collapsed
            no_sp_punct = re.sub(r"\s+([,.;!?])", r"\1", ln)
            if no_sp_punct != ln:
                fixes["fix_punct_spacing"] += 1
                ln = no_sp_punct
            norm_ell = re.sub(r"\.{4,}", "…", ln)
            if norm_ell != ln:
                fixes["normalize_ellipsis"] += 1
                ln = norm_ell
            if ln:
                lines.append(ln)

        if not lines:
            fixes["drop_empty_cue"] += 1
            continue

        if len(lines) == 2 and " " not in lines[1] and len(lines[1]) <= 10 and not CJK_CHAR_RE.search(lines[1]):
            joined = f"{lines[0]} {lines[1]}"
            if _display_width(joined) <= max_line_len:
                lines = [joined]
                fixes["join_orphan_word"] += 1

        if cleaned and s < cleaned[-1]["end_ms"]:
            new_prev_end = max(cleaned[-1]["start_ms"] + 100, s - min_gap_ms)
            if new_prev_end < cleaned[-1]["end_ms"]:
                cleaned[-1]["end_ms"] = new_prev_end
                fixes["trim_overlap"] += 1

        cleaned.append({**c, "start_ms": s, "end_ms": e, "text": "\n".join(lines)})

    fixed_text = _render_subtitles(cleaned, fmt)
    after = audit_subtitles(fixed_text, max_cps=max_cps, max_line_len=max_line_len)
    return {
        "format": fmt,
        "fixes_applied": dict(fixes),
        "total_fixes": sum(fixes.values()),
        "before_score": before["qa_score"],
        "after_score": after["qa_score"],
        "score_delta": after["qa_score"] - before["qa_score"],
        "after_grade": after["grade"],
        "fixed_subtitles": fixed_text,
    }


def compare_qa_reports(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    b_rules = Counter(before.get("rule_counts", {}))
    a_rules = Counter(after.get("rule_counts", {}))
    all_rules = sorted(set(b_rules) | set(a_rules))
    rule_deltas = {r: a_rules[r] - b_rules[r] for r in all_rules if a_rules[r] != b_rules[r]}
    b_score = int(before.get("qa_score", 0))
    a_score = int(after.get("qa_score", 0))
    return {
        "score_before": b_score,
        "score_after": a_score,
        "score_delta": a_score - b_score,
        "issues_before": int(before.get("issue_count", 0)),
        "issues_after": int(after.get("issue_count", 0)),
        "issues_resolved": max(0, int(before.get("issue_count", 0)) - int(after.get("issue_count", 0))),
        "rule_deltas": rule_deltas,
        "improved": a_score > b_score or int(after.get("issue_count", 0)) < int(before.get("issue_count", 0)),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "audit_subtitles":
            return {
                "ok": True,
                "result": audit_subtitles(
                    source=str(args.get("source", "")),
                    max_cps=float(args.get("max_cps", 20.0)),
                    max_cjk_cps=float(args.get("max_cjk_cps", 12.0)),
                    max_line_len=int(args.get("max_line_len", 42)),
                    max_lines=int(args.get("max_lines", 2)),
                    min_duration_ms=int(args.get("min_duration_ms", 800)),
                    max_duration_ms=int(args.get("max_duration_ms", 7000)),
                ),
            }
        if tool_name == "autofix_subtitles":
            return {
                "ok": True,
                "result": autofix_subtitles(
                    source=str(args.get("source", "")),
                    max_line_len=int(args.get("max_line_len", 42)),
                    min_gap_ms=int(args.get("min_gap_ms", 40)),
                    max_cps=float(args.get("max_cps", 20.0)),
                ),
            }
        if tool_name == "compare_qa_reports":
            return {
                "ok": True,
                "result": compare_qa_reports(
                    before=dict(args.get("before", {})),
                    after=dict(args.get("after", {})),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Subtitle QA Checker CLI")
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
