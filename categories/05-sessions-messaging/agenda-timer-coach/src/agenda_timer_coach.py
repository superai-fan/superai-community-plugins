"""Agenda Timer Coach: meeting pacing, speaker Gini, overrun diagnostics, and recap QA."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-agenda-timer-coach"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_agenda_pacing",
        "description": "Compare planned vs actual durations across meeting agenda items and compute adherence score.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "description": "Agenda items with title, planned_min, actual_min."},
                "buffer_min": {"type": "number", "description": "Optional meeting buffer minutes."},
                "tolerance_ratio": {"type": "number", "description": "Relative variance tolerance before flagging overrun."},
            },
            "required": ["items"],
        },
    },
    {
        "name": "compute_speaker_gini",
        "description": "Compute speaker talk-time shares, Gini coefficient, normalized entropy, and silent attendee ratio.",
        "parameters": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "description": "Speaker turns with speaker and duration_sec/duration_min/text."},
                "invited_speakers": {"type": "array", "description": "Optional full list of invited participants."},
                "words_per_min": {"type": "number", "description": "Speech rate used when estimating duration from text."},
            },
            "required": ["turns"],
        },
    },
    {
        "name": "detect_overrun_causes",
        "description": "Correlate overrun agenda items with notes or transcript turns to identify likely root causes.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "description": "Agenda items with title, planned_min, actual_min, optional notes/turns."},
                "turns": {"type": "array", "description": "Optional flat list of transcript turns tagged with topic or speaker."},
                "late_start_min": {"type": "number", "description": "Optional minutes meeting started late."},
            },
            "required": ["items"],
        },
    },
    {
        "name": "score_recap_quality",
        "description": "Score a meeting recap against agenda items for coverage, decisions, action owners/deadlines, and pacing review.",
        "parameters": {
            "type": "object",
            "properties": {
                "recap_text": {"type": "string", "description": "Meeting recap or summary text (EN/ZH)."},
                "items": {"type": "array", "description": "Agenda items used to check topic coverage."},
                "has_overrun": {"type": "boolean", "description": "Whether the meeting experienced overruns."},
            },
            "required": ["recap_text"],
        },
    },
    {
        "name": "render_pacing_report",
        "description": "Generate a combined Markdown or JSON coaching report for meeting pacing, speaker balance, and recap quality.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "description": "Agenda items with planned_min and actual_min."},
                "turns": {"type": "array", "description": "Optional speaker turns."},
                "recap_text": {"type": "string", "description": "Optional meeting recap text."},
                "invited_speakers": {"type": "array", "description": "Optional invited participant names."},
                "late_start_min": {"type": "number", "description": "Optional late start minutes."},
                "buffer_min": {"type": "number", "description": "Optional buffer minutes."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["items"],
        },
    },
]

_WORD_RE = re.compile(r"[A-Za-z0-9]+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_DATE_RE = re.compile(
    r"(?:\b20\d{2}-\d{2}-\d{2}\b|\bby\s+(?:mon|tue|wed|thu|fri|sat|sun|monday|tuesday|wednesday|thursday|friday|eod|eow|tomorrow|next\s+\w+)\b|明天|下周[一二三四五六日天]?|周五|周[一二三四五]|月底|截止|\b\d{1,2}/\d{1,2}\b)",
    re.IGNORECASE,
)
_OWNER_RE = re.compile(
    r"(?:@[A-Za-z0-9_]+|owner\s*[:=]\s*[\w\u4e00-\u9fff]+|负责人\s*[:：]\s*[\w\u4e00-\u9fff]+|\b(?:[A-Z][a-z]+)\s+(?:will|to|owns)\b|由\s*[\u4e00-\u9fff]{2,4}\s*负责)",
    re.IGNORECASE,
)
_DECISION_RE = re.compile(
    r"(?:\b(?:decided|decision|approved|agreed|confirmed|aligned|resolved)\b|决定|决策|同意|确认|通过|敲定|达成一致)",
    re.IGNORECASE,
)
_NEXT_STEP_RE = re.compile(
    r"(?:\b(?:next\s+step|action\s+item|follow[\s-]?up|todo|task)\b|下一步|待办|行动项|跟进)",
    re.IGNORECASE,
)
_OVERRUN_ACK_RE = re.compile(
    r"(?:\b(?:overrun|ran\s+over|exceeded|timebox|pushed\s+to|parking\s+lot|deferred|reschedule)\b|超时|延后|推迟|顺延|停车场|下次讨论|未讨论完)",
    re.IGNORECASE,
)

_CAUSE_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "off_topic_tangent",
        re.compile(
            r"(?:\b(?:tangent|side\s+track|off[\s-]?topic|unrelated|by\s+the\s+way|while\s+we(?:'re|\s+are)\s+here)\b|跑题|题外话|顺便|扯远|无关)",
            re.IGNORECASE,
        ),
        "Use a parking lot note and redirect tangents to a follow-up thread.",
    ),
    (
        "unresolved_debate",
        re.compile(
            r"(?:\b(?:disagree|pushback|still\s+debating|back\s+and\s+forth|no\s+consensus|circle\s+back|open\s+question|depends\s+on)\b|分歧|争论|未达成一致|再议|待定|反复讨论|争议)",
            re.IGNORECASE,
        ),
        "Cap open debate at 5 minutes, assign an option owner, and schedule a decision memo.",
    ),
    (
        "scope_expansion",
        re.compile(
            r"(?:\b(?:add(?:ed|ing)\s+another|extra\s+item|also\s+cover|expanded\s+scope|new\s+requirement|bonus\s+topic|scope\s+creep)\b|临时加|新增议题|扩大范围|额外需求|加塞)",
            re.IGNORECASE,
        ),
        "Freeze the agenda 2 hours before start and swap lower-priority items when adding scope.",
    ),
    (
        "technical_blocker",
        re.compile(
            r"(?:\b(?:audio\s+issue|screen\s+share|can(?:'t|not)\s+hear|lagging|freeze|permission\s+denied|env\s+broken|blocked\s+by|demo\s+failed)\b|投屏|没声音|卡顿|掉线|演示失败|权限问题|环境挂了|阻塞)",
            re.IGNORECASE,
        ),
        "Run a 2-minute pre-flight check for screen sharing and demo artifacts before the meeting.",
    ),
    (
        "missing_prep",
        re.compile(
            r"(?:\b(?:haven(?:'t|t)\s+read|didn(?:'t|t)\s+review|missing\s+doc|no\s+data\s+yet|wait\s+while\s+i\s+find|let\s+me\s+pull\s+up)\b|没看文档|现场找|缺少数据|还没准备|先现查|等我打开)",
            re.IGNORECASE,
        ),
        "Require pre-read links and key metrics at least 12 hours ahead of the session.",
    ),
]


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _to_float(value: Any, default: float = 0.0) -> float:
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        num = float(value)
        return num if math.isfinite(num) else default
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return default
        try:
            num = float(stripped)
            return num if math.isfinite(num) else default
        except ValueError:
            return default
    return default


def _extract_tokens(text: str) -> set[str]:
    lowered = text.lower()
    words = {w for w in _WORD_RE.findall(lowered) if len(w) >= 2}
    cjk_chars = _CJK_RE.findall(text)
    if len(cjk_chars) >= 2:
        for idx in range(len(cjk_chars) - 1):
            words.add("".join(cjk_chars[idx : idx + 2]))
    else:
        words.update(cjk_chars)
    return words


def _estimate_duration_sec(turn: dict[str, Any], words_per_min: float) -> tuple[float, str]:
    if turn.get("duration_sec") is not None:
        return max(0.0, _to_float(turn.get("duration_sec"))), "explicit_sec"
    if turn.get("duration_min") is not None:
        return max(0.0, _to_float(turn.get("duration_min")) * 60.0), "explicit_min"
    text = str(turn.get("text") or "").strip()
    if not text:
        return 0.0, "empty"
    latin_words = len(_WORD_RE.findall(text))
    cjk_chars = len(_CJK_RE.findall(text))
    # Approximate speech rate: Latin ~wpm words/min, CJK ~1.4x chars/min equivalent
    rate = max(60.0, words_per_min)
    minutes = (latin_words / rate) + (cjk_chars / (rate * 1.4))
    return max(0.0, minutes * 60.0), "estimated_text"


def _compute_gini(values: list[float]) -> float:
    clean = sorted(max(0.0, v) for v in values)
    n = len(clean)
    if n <= 1:
        return 0.0
    total = sum(clean)
    if total <= 0.0:
        return 0.0
    weighted = sum((idx + 1) * val for idx, val in enumerate(clean))
    gini = (2.0 * weighted) / (n * total) - (n + 1.0) / n
    return max(0.0, min(1.0, gini))


def _grade_score(score: float) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "F"


def analyze_agenda_pacing(
    items: list[dict[str, Any]],
    buffer_min: float = 0.0,
    tolerance_ratio: float = 0.1,
) -> dict[str, Any]:
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list of agenda item objects.")
    buf = max(0.0, _to_float(buffer_min, 0.0))
    tol = max(0.0, min(1.0, _to_float(tolerance_ratio, 0.1)))

    rows: list[dict[str, Any]] = []
    total_planned = 0.0
    total_actual = 0.0
    cumulative_drift = 0.0
    overrun_count = 0
    underrun_count = 0
    on_time_count = 0
    skipped_count = 0
    penalty_sum = 0.0

    for idx, raw in enumerate(items, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"items[{idx - 1}] must be an object.")
        title = str(raw.get("title") or f"Item {idx}").strip()
        planned = max(0.0, _to_float(raw.get("planned_min"), 0.0))
        actual = max(0.0, _to_float(raw.get("actual_min"), 0.0))
        variance = actual - planned
        cumulative_drift += variance
        total_planned += planned
        total_actual += actual

        if planned > 0 and actual == 0:
            status = "skipped"
            skipped_count += 1
            variance_ratio = -1.0
            penalty_sum += 12.0
        elif planned == 0:
            status = "unplanned" if actual > 0 else "on_time"
            variance_ratio = 1.0 if actual > 0 else 0.0
            if actual > 0:
                overrun_count += 1
                penalty_sum += min(15.0, actual * 1.5)
            else:
                on_time_count += 1
        else:
            variance_ratio = variance / planned
            if variance_ratio > tol:
                status = "overrun"
                overrun_count += 1
                penalty_sum += min(25.0, variance_ratio * 22.0)
            elif variance_ratio < -tol:
                status = "underrun"
                underrun_count += 1
                penalty_sum += min(8.0, abs(variance_ratio) * 6.0)
            else:
                status = "on_time"
                on_time_count += 1

        rows.append(
            {
                "index": idx,
                "title": title,
                "planned_min": round(planned, 2),
                "actual_min": round(actual, 2),
                "variance_min": round(variance, 2),
                "variance_ratio": round(variance_ratio, 3),
                "cumulative_drift_min": round(cumulative_drift, 2),
                "status": status,
            }
        )

    total_variance = total_actual - total_planned
    buffer_used = max(0.0, min(buf, total_variance))
    net_overrun_after_buffer = max(0.0, total_variance - buf)
    buffer_utilization = (buffer_used / buf) if buf > 0 else (1.0 if total_variance > 0 else 0.0)
    adherence_score = _clamp(100.0 - (penalty_sum / max(1, len(rows)) * 1.8) - net_overrun_after_buffer * 1.2)
    if skipped_count > 0:
        adherence_score = _clamp(adherence_score - skipped_count * 4.0)

    worst_overrun = max(rows, key=lambda r: r["variance_min"])
    return {
        "item_count": len(rows),
        "total_planned_min": round(total_planned, 2),
        "total_actual_min": round(total_actual, 2),
        "total_variance_min": round(total_variance, 2),
        "buffer_min": round(buf, 2),
        "buffer_used_min": round(buffer_used, 2),
        "buffer_utilization": round(buffer_utilization, 3),
        "net_overrun_after_buffer_min": round(net_overrun_after_buffer, 2),
        "counts": {
            "on_time": on_time_count,
            "overrun": overrun_count,
            "underrun": underrun_count,
            "skipped": skipped_count,
        },
        "adherence_score": round(adherence_score, 1),
        "grade": _grade_score(adherence_score),
        "worst_overrun_item": worst_overrun["title"] if worst_overrun["variance_min"] > 0 else None,
        "items": rows,
    }


def compute_speaker_gini(
    turns: list[dict[str, Any]],
    invited_speakers: list[str] | None = None,
    words_per_min: float = 140.0,
) -> dict[str, Any]:
    if not isinstance(turns, list) or not turns:
        raise ValueError("turns must be a non-empty list of speaker turn objects.")

    totals: dict[str, float] = {}
    turn_counts: dict[str, int] = {}
    estimation_modes: set[str] = set()
    longest_turn: dict[str, Any] = {"speaker": None, "duration_sec": 0.0}

    for idx, raw in enumerate(turns):
        if not isinstance(raw, dict):
            raise ValueError(f"turns[{idx}] must be an object.")
        speaker = str(raw.get("speaker") or raw.get("role") or "Unknown").strip()
        if not speaker:
            speaker = "Unknown"
        dur_sec, mode = _estimate_duration_sec(raw, words_per_min)
        estimation_modes.add(mode)
        totals[speaker] = totals.get(speaker, 0.0) + dur_sec
        turn_counts[speaker] = turn_counts.get(speaker, 0) + 1
        if dur_sec > longest_turn["duration_sec"]:
            longest_turn = {"speaker": speaker, "duration_sec": round(dur_sec, 2)}

    silent_attendees: list[str] = []
    all_speakers = dict(totals)
    if isinstance(invited_speakers, list):
        for raw_name in invited_speakers:
            name = str(raw_name).strip()
            if name and name not in all_speakers:
                all_speakers[name] = 0.0
                silent_attendees.append(name)

    total_sec = sum(all_speakers.values())
    sorted_speakers = sorted(all_speakers.items(), key=lambda kv: (-kv[1], kv[0]))
    shares: list[dict[str, Any]] = []
    values_for_gini: list[float] = []
    entropy = 0.0

    for name, sec in sorted_speakers:
        values_for_gini.append(sec)
        share = (sec / total_sec) if total_sec > 0 else 0.0
        if share > 0:
            entropy -= share * math.log2(share)
        shares.append(
            {
                "speaker": name,
                "duration_sec": round(sec, 2),
                "share": round(share, 4),
                "turn_count": turn_counts.get(name, 0),
                "avg_turn_sec": round(sec / turn_counts[name], 2) if turn_counts.get(name) else 0.0,
            }
        )

    active_count = sum(1 for v in all_speakers.values() if v > 0)
    total_count = len(all_speakers)
    max_entropy = math.log2(active_count) if active_count > 1 else 0.0
    norm_entropy = (entropy / max_entropy) if max_entropy > 0 else 0.0
    gini = _compute_gini(values_for_gini)
    top_share = shares[0]["share"] if shares else 0.0
    top_speaker = shares[0]["speaker"] if shares else None
    silent_ratio = (len(silent_attendees) / total_count) if total_count > 0 else 0.0

    if gini >= 0.45 or top_share >= 0.65:
        balance_status = "dominated"
    elif gini >= 0.25 or top_share >= 0.45:
        balance_status = "moderately_skewed"
    else:
        balance_status = "balanced"

    return {
        "speaker_count_active": active_count,
        "speaker_count_total": total_count,
        "total_duration_sec": round(total_sec, 2),
        "gini": round(gini, 4),
        "normalized_entropy": round(norm_entropy, 4),
        "top_speaker": top_speaker,
        "top_share": round(top_share, 4),
        "silent_attendees": silent_attendees,
        "silent_ratio": round(silent_ratio, 4),
        "longest_turn": longest_turn,
        "balance_status": balance_status,
        "estimation_modes": sorted(estimation_modes),
        "speakers": shares,
    }


def _collect_item_turns(item: dict[str, Any], flat_turns: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    collected: list[dict[str, Any]] = []
    if isinstance(item.get("turns"), list):
        collected.extend(t for t in item["turns"] if isinstance(t, dict))
    if flat_turns:
        title_lower = str(item.get("title") or "").strip().lower()
        for t in flat_turns:
            if not isinstance(t, dict):
                continue
            topic = str(t.get("topic") or t.get("agenda_item") or "").strip().lower()
            if topic and title_lower and (topic == title_lower or topic in title_lower or title_lower in topic):
                collected.append(t)
    return collected


def detect_overrun_causes(
    items: list[dict[str, Any]],
    turns: list[dict[str, Any]] | None = None,
    late_start_min: float = 0.0,
) -> dict[str, Any]:
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list of agenda item objects.")
    late_min = max(0.0, _to_float(late_start_min, 0.0))

    findings: list[dict[str, Any]] = []
    cause_totals: dict[str, int] = {}

    if late_min >= 2.0:
        cause_totals["late_start"] = 1
        findings.append(
            {
                "item": "__meeting_start__",
                "variance_min": round(late_min, 2),
                "causes": [
                    {
                        "code": "late_start",
                        "evidence": f"Meeting started {round(late_min, 1)} min late.",
                        "coaching": "Start strictly at minute 0 with a quick written check-in for late joiners.",
                    }
                ],
            }
        )

    for idx, raw in enumerate(items, start=1):
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("title") or f"Item {idx}").strip()
        planned = max(0.0, _to_float(raw.get("planned_min"), 0.0))
        actual = max(0.0, _to_float(raw.get("actual_min"), 0.0))
        variance = actual - planned
        if variance <= 0.5 and not (planned == 0 and actual > 0):
            continue

        item_turns = _collect_item_turns(raw, turns)
        notes = str(raw.get("notes") or "")
        combined_texts = [notes] + [str(t.get("text") or "") for t in item_turns]
        corpus = "\n".join(part for part in combined_texts if part.strip())

        causes: list[dict[str, str]] = []
        seen_codes: set[str] = set()
        for code, pattern, coaching in _CAUSE_PATTERNS:
            match = pattern.search(corpus)
            if match:
                seen_codes.add(code)
                start = max(0, match.start() - 20)
                end = min(len(corpus), match.end() + 28)
                excerpt = corpus[start:end].replace("\n", " ").strip()
                causes.append({"code": code, "evidence": excerpt, "coaching": coaching})

        if item_turns:
            gini_info = compute_speaker_gini(item_turns)
            if gini_info["top_share"] >= 0.70 and gini_info["speaker_count_active"] >= 2:
                seen_codes.add("monologue_drift")
                causes.append(
                    {
                        "code": "monologue_drift",
                        "evidence": f"{gini_info['top_speaker']} held {round(gini_info['top_share'] * 100, 1)}% of talk time.",
                        "coaching": "Interrupt long monologues with a 60-second summary check and round-robin prompt.",
                    }
                )

        if not causes and planned > 0 and variance / planned >= 0.5:
            seen_codes.add("underestimated_timebox")
            causes.append(
                {
                    "code": "underestimated_timebox",
                    "evidence": f"Actual {round(actual, 1)}m exceeded planned {round(planned, 1)}m by {round(variance / planned * 100)}%.",
                    "coaching": "Split large items into bounded sub-questions or raise the baseline allocation next cycle.",
                }
            )
        elif not causes:
            seen_codes.add("missing_timebox_cue")
            causes.append(
                {
                    "code": "missing_timebox_cue",
                    "evidence": f"Overran by {round(variance, 1)}m without explicit cue keywords.",
                    "coaching": "Assign a dedicated timekeeper to post 2-minute warnings before each item ends.",
                }
            )

        for code in seen_codes:
            cause_totals[code] = cause_totals.get(code, 0) + 1

        findings.append(
            {
                "item": title,
                "planned_min": round(planned, 2),
                "actual_min": round(actual, 2),
                "variance_min": round(variance, 2),
                "causes": causes,
            }
        )

    top_cause = max(cause_totals.items(), key=lambda kv: kv[1])[0] if cause_totals else None
    return {
        "late_start_min": round(late_min, 2),
        "overrun_item_count": sum(1 for f in findings if f["item"] != "__meeting_start__"),
        "cause_counts": cause_totals,
        "dominant_cause": top_cause,
        "findings": findings,
    }


def score_recap_quality(
    recap_text: str,
    items: list[dict[str, Any]] | None = None,
    has_overrun: bool = False,
) -> dict[str, Any]:
    if not isinstance(recap_text, str):
        raise ValueError("recap_text must be a string.")
    text = recap_text.strip()
    if not text:
        return {
            "score": 0.0,
            "grade": "F",
            "dimensions": {
                "agenda_coverage": 0.0,
                "decisions": 0.0,
                "owners": 0.0,
                "deadlines": 0.0,
                "next_steps": 0.0,
                "overrun_acknowledgement": 0.0,
            },
            "covered_items": [],
            "uncovered_items": [str(i.get("title") or "").strip() for i in (items or []) if isinstance(i, dict)],
            "coaching": ["Publish a concise recap with decisions, owners, due dates, and deferred items."],
        }

    recap_tokens = _extract_tokens(text)
    covered: list[str] = []
    uncovered: list[str] = []
    if isinstance(items, list) and items:
        for raw in items:
            if not isinstance(raw, dict):
                continue
            title = str(raw.get("title") or "").strip()
            if not title:
                continue
            t_tokens = _extract_tokens(title)
            if title.lower() in text.lower() or (t_tokens and len(t_tokens & recap_tokens) / len(t_tokens) >= 0.4):
                covered.append(title)
            else:
                uncovered.append(title)
        coverage_score = (len(covered) / (len(covered) + len(uncovered)) * 100.0) if (covered or uncovered) else 100.0
    else:
        coverage_score = 75.0 if len(text) >= 80 else 40.0

    decision_hits = len(_DECISION_RE.findall(text))
    owner_hits = len(_OWNER_RE.findall(text))
    date_hits = len(_DATE_RE.findall(text))
    next_hits = len(_NEXT_STEP_RE.findall(text))
    overrun_ack = bool(_OVERRUN_ACK_RE.search(text))

    decision_score = 0.0 if decision_hits == 0 else (80.0 if decision_hits == 1 else 100.0)
    owner_score = 0.0 if owner_hits == 0 else (80.0 if owner_hits == 1 else 100.0)
    deadline_score = 0.0 if date_hits == 0 else (80.0 if date_hits == 1 else 100.0)
    next_score = 0.0 if next_hits == 0 else (80.0 if next_hits == 1 else 100.0)
    overrun_score = 100.0 if (not has_overrun or overrun_ack) else 25.0

    total_score = (
        coverage_score * 0.30
        + decision_score * 0.20
        + owner_score * 0.18
        + deadline_score * 0.14
        + next_score * 0.10
        + overrun_score * 0.08
    )

    coaching: list[str] = []
    if uncovered:
        coaching.append(f"Add recap notes for uncovered agenda items: {', '.join(uncovered[:4])}.")
    if decision_hits == 0:
        coaching.append("Explicitly list decisions made (or note why a decision was deferred).")
    if owner_hits == 0:
        coaching.append("Assign a single named owner to every action item.")
    if date_hits == 0:
        coaching.append("Attach concrete due dates to follow-up tasks.")
    if has_overrun and not overrun_ack:
        coaching.append("Acknowledge overrun topics and specify what moved to a parking lot or next meeting.")

    return {
        "score": round(_clamp(total_score), 1),
        "grade": _grade_score(total_score),
        "counts": {
            "decisions": decision_hits,
            "owners": owner_hits,
            "deadlines": date_hits,
            "next_steps": next_hits,
        },
        "overrun_acknowledged": overrun_ack,
        "dimensions": {
            "agenda_coverage": round(coverage_score, 1),
            "decisions": round(decision_score, 1),
            "owners": round(owner_score, 1),
            "deadlines": round(deadline_score, 1),
            "next_steps": round(next_score, 1),
            "overrun_acknowledgement": round(overrun_score, 1),
        },
        "covered_items": covered,
        "uncovered_items": uncovered,
        "coaching": coaching,
    }


def render_pacing_report(
    items: list[dict[str, Any]],
    turns: list[dict[str, Any]] | None = None,
    recap_text: str | None = None,
    invited_speakers: list[str] | None = None,
    late_start_min: float = 0.0,
    buffer_min: float = 0.0,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")

    pacing = analyze_agenda_pacing(items, buffer_min=buffer_min)
    speaker = compute_speaker_gini(turns, invited_speakers=invited_speakers) if turns else None
    has_overrun = pacing["counts"]["overrun"] > 0 or late_start_min >= 2.0
    overruns = detect_overrun_causes(items, turns=turns, late_start_min=late_start_min)
    recap = score_recap_quality(recap_text, items=items, has_overrun=has_overrun) if recap_text is not None else None

    payload: dict[str, Any] = {
        "pacing": pacing,
        "speaker_balance": speaker,
        "overrun_diagnostics": overruns,
        "recap_quality": recap,
    }
    if fmt == "json":
        return {"format": "json", "report": payload}

    lines = [
        "# Meeting Pacing Coaching Report",
        "",
        f"- **Adherence Score**: {pacing['adherence_score']} ({pacing['grade']})",
        f"- **Planned vs Actual**: {pacing['total_planned_min']}m planned / {pacing['total_actual_min']}m actual (variance {pacing['total_variance_min']:+.2f}m)",
        f"- **Buffer Used**: {pacing['buffer_used_min']}m / {pacing['buffer_min']}m",
        "",
        "## Agenda Timing",
        "",
        "| # | Title | Planned | Actual | Variance | Status |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in pacing["items"]:
        lines.append(
            f"| {row['index']} | {row['title']} | {row['planned_min']}m | {row['actual_min']}m | {row['variance_min']:+.2f}m | {row['status']} |"
        )

    if speaker:
        lines.extend(
            [
                "",
                "## Speaker Balance",
                "",
                f"- **Gini**: {speaker['gini']} ({speaker['balance_status']})",
                f"- **Top Speaker**: {speaker['top_speaker']} ({round(speaker['top_share'] * 100, 1)}%)",
                f"- **Normalized Entropy**: {speaker['normalized_entropy']}",
                f"- **Silent Attendees**: {len(speaker['silent_attendees'])}",
            ]
        )

    if overruns["findings"]:
        lines.extend(["", "## Overrun Causes", ""])
        for f in overruns["findings"]:
            cause_names = ", ".join(c["code"] for c in f["causes"])
            lines.append(f"- **{f['item']}** ({f['variance_min']:+.2f}m): {cause_names}")

    if recap:
        lines.extend(
            [
                "",
                "## Recap Quality",
                "",
                f"- **Score**: {recap['score']} ({recap['grade']})",
            ]
        )
        for tip in recap["coaching"]:
            lines.append(f"- Tip: {tip}")

    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "analyze_agenda_pacing":
            res = analyze_agenda_pacing(
                items=params.get("items", []),
                buffer_min=params.get("buffer_min", 0.0),
                tolerance_ratio=params.get("tolerance_ratio", 0.1),
            )
        elif name == "compute_speaker_gini":
            res = compute_speaker_gini(
                turns=params.get("turns", []),
                invited_speakers=params.get("invited_speakers"),
                words_per_min=params.get("words_per_min", 140.0),
            )
        elif name == "detect_overrun_causes":
            res = detect_overrun_causes(
                items=params.get("items", []),
                turns=params.get("turns"),
                late_start_min=params.get("late_start_min", 0.0),
            )
        elif name == "score_recap_quality":
            res = score_recap_quality(
                recap_text=params.get("recap_text", ""),
                items=params.get("items"),
                has_overrun=bool(params.get("has_overrun", False)),
            )
        elif name == "render_pacing_report":
            res = render_pacing_report(
                items=params.get("items", []),
                turns=params.get("turns"),
                recap_text=params.get("recap_text"),
                invited_speakers=params.get("invited_speakers"),
                late_start_min=params.get("late_start_min", 0.0),
                buffer_min=params.get("buffer_min", 0.0),
                output_format=params.get("format", "markdown"),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except ValueError as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agenda Timer Coach CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
