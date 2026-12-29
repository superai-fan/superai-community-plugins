"""Pure-stdlib bilingual transcript miner for actions, owners, deadlines, decisions, and blockers."""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-thread-action-miner"

_WEEKDAY_EN: dict[str, int] = {
    "monday": 0, "mon": 0,
    "tuesday": 1, "tue": 1, "tues": 1,
    "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3,
    "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}

_WEEKDAY_ZH: dict[str, int] = {
    "一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6,
}

_SPEAKER_RE = re.compile(
    r"^\s*(?:\[(?P<ts>[^\]]+)\]\s*)?(?:\*\*)?(?P<speaker>[A-Za-z\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff.\- ]{0,24})(?:\*\*)?\s*[:：]\s*(?P<text>.+?)\s*$"
)
_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_SLASH_DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")
_ZH_DATE_RE = re.compile(r"(?:(\d{4})年)?(\d{1,2})月(\d{1,2})[日号]")
_IN_N_EN_RE = re.compile(r"\bin\s+(\d{1,3})\s*(day|days|week|weeks|month|months)\b", re.IGNORECASE)
_IN_N_ZH_RE = re.compile(r"(\d{1,3})\s*(天|个?工作日|周|个?星期|个?月)(?:后|内|之内)")
_NEXT_WD_EN_RE = re.compile(
    r"\b(?:(?P<qual>next|this|on|by)\s+)?(?P<wd>monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tues?|wed|thurs?|fri|sat|sun)\b",
    re.IGNORECASE,
)
_ZH_WD_RE = re.compile(r"(下下?|这|本)?(?:周|星期)([一二三四五六日天])")
_OWNER_EN_RE = re.compile(
    r"(?:@(?P<mention>[A-Za-z][A-Za-z0-9_.-]{1,24})|\b(?P<name>[A-Z][a-zA-Z0-9_-]{1,20})\s+(?:will|to|should|needs?\s+to|must|can|is\s+going\s+to|owns?)\b)"
)
_OWNER_SELF_EN_RE = re.compile(r"\b(?:I'll|I\s+will|I\s+can|I\s+should|I\s+need\s+to|I'm\s+going\s+to)\b", re.IGNORECASE)
_OWNER_ZH_RE = re.compile(
    r"(?:@(?P<mention>[\u4e00-\u9fffA-Za-z0-9_-]{1,16})|(?:请|由|让|安排)\s*(?P<name>[\u4e00-\u9fff]{2,4}?|[A-Z][a-zA-Z0-9_-]{1,16})(?=\s*(?:今天|明天|后天|本周|下周|月底|在|于|尽快|立刻|先|帮忙)?\s*(?:负责|来|去|跟进|完成|处理|确认|提交|推进|整理|输出|更新|修复|排查|发布|同步|准备|验收|发送))|(?P<name2>[\u4e00-\u9fff]{2,4}?|[A-Z][a-zA-Z0-9_-]{1,16})\s*(?:负责|需要|会|将)(?=\S))"
)
_OWNER_SELF_ZH_RE = re.compile(r"(?:我来|我会|我负责|我这边|我去|我将)")
_DUE_SNIPPET_RE = re.compile(
    r"(?:by|before|due(?:\s+on|\s+by)?|on|until|deadline[: ]*)\s+([^,.;；，。]{2,36})|(?:截止(?:到|日期)?|最晚|在)\s*([^,.;；，。]{2,20})(?:前|之前|完成|提交)?",
    re.IGNORECASE,
)

_ACTION_SIGNALS_EN = (
    "action item", "todo", "to-do", "follow up", "follow-up", "will ", "need to", "needs to",
    "should ", "must ", "please ", "assign ", "send ", "prepare ", "draft ", "review ",
    "update ", "fix ", "ship ", "deploy ", "schedule ", "share ", "investigate ", "verify ",
    "owner:", "deliver ", "complete ", "create ", "finalize ", "submit ", "check ",
)
_ACTION_SIGNALS_ZH = (
    "待办", "行动项", "负责", "跟进", "需要", "请", "安排", "完成", "提交", "准备", "更新",
    "修复", "发布", "确认并", "同步", "整理", "输出", "补充", "排查", "验收", "发送", "推进",
)
_DECISION_SIGNALS = (
    "decided", "decision:", "agreed", "approved", "confirmed", "let's go with", "we will adopt",
    "aligned on", "settled on", "greenlit", "finalized choice",
    "决定", "同意", "拍板", "达成一致", "确认采用", "通过方案", "结论", "已定", "敲定",
)
_BLOCKER_SIGNALS = (
    "blocked by", "blocker", "waiting on", "waiting for", "cannot proceed", "can't proceed",
    "stuck on", "dependency on", "pending approval", "halted", "at risk",
    "阻塞", "卡住", "卡在", "等待", "依赖", "无法推进", "暂停", "障碍", "受阻",
)
_QUESTION_SIGNALS = (
    "open question", "tbd", "to be decided", "to be confirmed", "clarify", "whether ",
    "待确认", "待定", "请问", "是否需要", "能不能", "怎么处理", "还没确定",
)
_HIGH_PRIORITY_TERMS = (
    "urgent", "asap", "p0", "critical", "immediately", "sev1", "blocker", "today",
    "紧急", "尽快", "立刻", "马上", "今天", "高优", "p0",
)
_LOW_PRIORITY_TERMS = (
    "nice to have", "eventually", "someday", "low priority", "p3", "when possible",
    "有空", "后续再看", "低优", "不急", "择机",
)
_NON_OWNER_WORDS = {
    "we", "they", "it", "this", "that", "there", "here", "everyone", "team", "someone",
    "anyone", "all", "nobody", "action", "todo", "note", "please", "update", "next",
    "today", "tomorrow", "friday", "monday", "tuesday", "wednesday", "thursday", "saturday",
    "sunday", "sprint", "release", "system", "api", "service",
    "need", "needs", "must", "should", "can", "will", "would", "could", "make", "send",
    "prepare", "draft", "review", "fix", "ship", "deploy", "schedule", "share", "check",
    "verify", "create", "complete", "follow", "let", "remember", "ensure", "ask", "tell",
    "keep", "run", "test", "add", "remove", "investigate", "finalize", "submit", "deliver",
    "大家", "我们", "他们", "团队", "这边", "那边", "本周", "下周", "今天", "明天", "后续", "目前",
}

_STOP_EN = {
    "the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "by", "with", "at",
    "is", "are", "be", "will", "should", "need", "needs", "must", "please", "this", "that",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "mine_thread_items",
        "description": "Extract action items, owners, deadlines, decisions, open questions, and blockers from a transcript.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string", "description": "Raw multi-line meeting or chat transcript."},
                "reference_date": {"type": "string", "description": "Optional YYYY-MM-DD base date for relative due phrases."},
                "include_low_confidence": {"type": "boolean", "description": "Include items below 0.5 confidence."},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "normalize_due_date",
        "description": "Normalize relative or explicit EN/ZH due date expressions against a reference date.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "phrase": {"type": "string", "description": "Due date phrase such as 'next Friday' or '明天'."},
                "reference_date": {"type": "string", "description": "Reference date in YYYY-MM-DD format."},
            },
            "required": ["phrase", "reference_date"],
        },
    },
    {
        "name": "find_unassigned_actions",
        "description": "Detect unassigned action items with risk flags and suggested owner candidates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "reference_date": {"type": "string"},
                "min_confidence": {"type": "number"},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "deduplicate_actions",
        "description": "Merge duplicate action items using bilingual token and CJK bigram Jaccard similarity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "actions": {"type": "array", "items": {"type": "object"}},
                "similarity_threshold": {"type": "number"},
            },
            "required": ["actions"],
        },
    },
    {
        "name": "render_checklist",
        "description": "Render extracted action items, decisions, blockers, and open questions as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "mined": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "reference_date": {"type": "string"},
                "title": {"type": "string"},
            },
        },
    },
]


def _parse_ref_date(reference_date: str | None) -> dt.date | None:
    if not reference_date:
        return None
    if not isinstance(reference_date, str):
        raise ValueError("reference_date must be a YYYY-MM-DD string")
    try:
        return dt.date.fromisoformat(reference_date.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid reference_date '{reference_date}'; expected YYYY-MM-DD") from exc


def _add_months(base: dt.date, months: int) -> dt.date:
    year = base.year + (base.month - 1 + months) // 12
    month = (base.month - 1 + months) % 12 + 1
    day = min(base.day, calendar.monthrange(year, month)[1])
    return dt.date(year, month, day)


def _add_business_days(base: dt.date, count: int) -> dt.date:
    current = base
    added = 0
    while added < count:
        current += dt.timedelta(days=1)
        if current.weekday() < 5:
            added += 1
    return current


def normalize_due_date(phrase: str, reference_date: str) -> dict[str, Any]:
    """Normalize a relative or explicit EN/ZH due phrase to ISO YYYY-MM-DD."""
    if not isinstance(phrase, str) or not phrase.strip():
        raise ValueError("phrase must be a non-empty string")
    ref = _parse_ref_date(reference_date)
    if ref is None:
        raise ValueError("reference_date is required in YYYY-MM-DD format")
    text = phrase.strip()
    low = text.lower()

    m_iso = _ISO_DATE_RE.search(text)
    if m_iso:
        y, mo, d = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        try:
            iso = dt.date(y, mo, d).isoformat()
            return {"raw": text, "reference_date": ref.isoformat(), "due_date": iso, "rule": "iso_date", "confidence": 0.98}
        except ValueError:
            pass

    m_zh_date = _ZH_DATE_RE.search(text)
    if m_zh_date:
        y = int(m_zh_date.group(1)) if m_zh_date.group(1) else ref.year
        mo, d = int(m_zh_date.group(2)), int(m_zh_date.group(3))
        try:
            target = dt.date(y, mo, d)
            if not m_zh_date.group(1) and target < ref:
                target = dt.date(y + 1, mo, d)
            return {"raw": text, "reference_date": ref.isoformat(), "due_date": target.isoformat(), "rule": "zh_explicit_date", "confidence": 0.95}
        except ValueError:
            pass

    m_slash = _SLASH_DATE_RE.search(text)
    if m_slash:
        mo, d = int(m_slash.group(1)), int(m_slash.group(2))
        y_raw = m_slash.group(3)
        y = int(y_raw) + 2000 if (y_raw and len(y_raw) == 2) else (int(y_raw) if y_raw else ref.year)
        try:
            target = dt.date(y, mo, d)
            if not y_raw and target < ref:
                target = dt.date(y + 1, mo, d)
            return {"raw": text, "reference_date": ref.isoformat(), "due_date": target.isoformat(), "rule": "slash_date", "confidence": 0.9}
        except ValueError:
            pass

    if any(tok in low for tok in ("day after tomorrow",)) or "后天" in text:
        return {"raw": text, "reference_date": ref.isoformat(), "due_date": (ref + dt.timedelta(days=2)).isoformat(), "rule": "day_after_tomorrow", "confidence": 0.95}
    if any(tok in low for tok in ("tomorrow", "tmr", "tmrw")) or "明天" in text or "明日" in text:
        return {"raw": text, "reference_date": ref.isoformat(), "due_date": (ref + dt.timedelta(days=1)).isoformat(), "rule": "tomorrow", "confidence": 0.95}
    if any(tok in low for tok in ("today", "eod", "end of day")) or "今天" in text or "今日" in text or "当天" in text:
        return {"raw": text, "reference_date": ref.isoformat(), "due_date": ref.isoformat(), "rule": "today_or_eod", "confidence": 0.92}
    if any(tok in low for tok in ("end of week", "eow")) or "本周内" in text or "本周末" in text or "周五前" in text:
        days_to_fri = (4 - ref.weekday()) % 7
        return {"raw": text, "reference_date": ref.isoformat(), "due_date": (ref + dt.timedelta(days=days_to_fri)).isoformat(), "rule": "end_of_week", "confidence": 0.85}
    if any(tok in low for tok in ("end of month", "eom")) or "月底" in text or "本月底" in text:
        last_day = calendar.monthrange(ref.year, ref.month)[1]
        return {"raw": text, "reference_date": ref.isoformat(), "due_date": dt.date(ref.year, ref.month, last_day).isoformat(), "rule": "end_of_month", "confidence": 0.85}
    if "next week" in low or "下周" in text and not _ZH_WD_RE.search(text):
        days_to_next_mon = (7 - ref.weekday())
        return {"raw": text, "reference_date": ref.isoformat(), "due_date": (ref + dt.timedelta(days=days_to_next_mon)).isoformat(), "rule": "next_week", "confidence": 0.78}

    m_in_en = _IN_N_EN_RE.search(text)
    if m_in_en:
        qty = int(m_in_en.group(1))
        unit = m_in_en.group(2).lower()
        if unit.startswith("day"):
            target = ref + dt.timedelta(days=qty)
        elif unit.startswith("week"):
            target = ref + dt.timedelta(weeks=qty)
        else:
            target = _add_months(ref, qty)
        return {"raw": text, "reference_date": ref.isoformat(), "due_date": target.isoformat(), "rule": "relative_offset_en", "confidence": 0.9}

    m_in_zh = _IN_N_ZH_RE.search(text)
    if m_in_zh:
        qty = int(m_in_zh.group(1))
        unit = m_in_zh.group(2)
        if "工作日" in unit:
            target = _add_business_days(ref, qty)
        elif unit == "天":
            target = ref + dt.timedelta(days=qty)
        elif "周" in unit or "星期" in unit:
            target = ref + dt.timedelta(weeks=qty)
        else:
            target = _add_months(ref, qty)
        return {"raw": text, "reference_date": ref.isoformat(), "due_date": target.isoformat(), "rule": "relative_offset_zh", "confidence": 0.9}

    m_wd_zh = _ZH_WD_RE.search(text)
    if m_wd_zh:
        qual = m_wd_zh.group(1) or ""
        wd = _WEEKDAY_ZH[m_wd_zh.group(2)]
        week_start = ref - dt.timedelta(days=ref.weekday())
        if qual == "下下":
            target = week_start + dt.timedelta(days=14 + wd)
        elif qual == "下":
            target = week_start + dt.timedelta(days=7 + wd)
        else:
            target = week_start + dt.timedelta(days=wd)
            if target < ref:
                target += dt.timedelta(days=7)
        return {"raw": text, "reference_date": ref.isoformat(), "due_date": target.isoformat(), "rule": "weekday_zh", "confidence": 0.88}

    m_wd_en = _NEXT_WD_EN_RE.search(text)
    if m_wd_en:
        qual = (m_wd_en.group("qual") or "").lower()
        wd = _WEEKDAY_EN[m_wd_en.group("wd").lower()]
        week_start = ref - dt.timedelta(days=ref.weekday())
        if qual == "next":
            target = week_start + dt.timedelta(days=7 + wd)
        else:
            target = week_start + dt.timedelta(days=wd)
            if target < ref:
                target += dt.timedelta(days=7)
        return {"raw": text, "reference_date": ref.isoformat(), "due_date": target.isoformat(), "rule": "weekday_en", "confidence": 0.88}

    return {"raw": text, "reference_date": ref.isoformat(), "due_date": None, "rule": "unmatched", "confidence": 0.0}


def _parse_transcript_lines(transcript: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    current_speaker = "Unknown"
    current_ts = ""
    for line_no, raw in enumerate(transcript.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped:
            continue
        cleaned = re.sub(r"^[-*•]\s+", "", stripped)
        m = _SPEAKER_RE.match(cleaned)
        if m and not m.group("speaker").lower().startswith(("http", "action item", "todo", "note", "decision", "blocker")):
            current_speaker = m.group("speaker").strip()
            current_ts = (m.group("ts") or "").strip()
            body = m.group("text").strip()
        else:
            body = cleaned
        for seg in re.split(r"(?<=[。！？!?])\s*|(?<=\.)\s+(?=[A-Z])", body):
            text = seg.strip()
            if text:
                entries.append({
                    "line": line_no,
                    "speaker": current_speaker,
                    "timestamp": current_ts,
                    "text": text,
                })
    return entries


def _extract_owner(text: str, speaker: str) -> tuple[str | None, str]:
    m_en = _OWNER_EN_RE.search(text)
    if m_en:
        cand = (m_en.group("mention") or m_en.group("name") or "").strip()
        if cand and cand.lower() not in _NON_OWNER_WORDS:
            return cand, "explicit_en"
    m_zh = _OWNER_ZH_RE.search(text)
    if m_zh:
        cand = (m_zh.group("mention") or m_zh.group("name") or m_zh.group("name2") or "").strip()
        if cand and cand not in _NON_OWNER_WORDS and cand.lower() not in _NON_OWNER_WORDS:
            return cand, "explicit_zh"
    if speaker and speaker != "Unknown" and speaker.lower() not in _NON_OWNER_WORDS:
        if _OWNER_SELF_EN_RE.search(text) or _OWNER_SELF_ZH_RE.search(text):
            return speaker, "self_commitment"
    return None, "unassigned"


def _extract_due(text: str, ref_date: dt.date | None) -> tuple[str | None, str | None, str]:
    raw_phrase: str | None = None
    m = _DUE_SNIPPET_RE.search(text)
    if m:
        raw_phrase = (m.group(1) or m.group(2) or "").strip()
    if raw_phrase is None:
        for pat in (_ISO_DATE_RE, _ZH_DATE_RE, _SLASH_DATE_RE, _IN_N_EN_RE, _IN_N_ZH_RE, _ZH_WD_RE, _NEXT_WD_EN_RE):
            hit = pat.search(text)
            if hit:
                raw_phrase = hit.group(0).strip()
                break
    if raw_phrase is None:
        low = text.lower()
        for kw in ("day after tomorrow", "tomorrow", "today", "eod", "eow", "end of week", "eom", "end of month", "next week", "后天", "明天", "今天", "本周内", "月底", "下周"):
            if kw in low or kw in text:
                raw_phrase = kw
                break
    if raw_phrase and ref_date is not None:
        norm = normalize_due_date(raw_phrase, ref_date.isoformat())
        return raw_phrase, norm["due_date"], norm["rule"]
    return raw_phrase, None, "no_reference_date" if raw_phrase else "none"


def _infer_priority(text: str) -> str:
    low = text.lower()
    if any(t in low or t in text for t in _HIGH_PRIORITY_TERMS):
        return "high"
    if any(t in low or t in text for t in _LOW_PRIORITY_TERMS):
        return "low"
    return "medium"


def _tokenize_bilingual(text: str) -> set[str]:
    lowered = text.lower()
    tokens: set[str] = set()
    for word in re.findall(r"[a-z0-9_]+", lowered):
        if word not in _STOP_EN and len(word) > 1:
            tokens.add(word)
    cjk_runs = re.findall(r"[\u4e00-\u9fff]+", text)
    for run in cjk_runs:
        if len(run) == 1:
            tokens.add(run)
        else:
            for idx in range(len(run) - 1):
                tokens.add(run[idx : idx + 2])
    return tokens


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def mine_thread_items(
    transcript: str,
    reference_date: str | None = None,
    include_low_confidence: bool = True,
) -> dict[str, Any]:
    """Extract structured actions, decisions, open questions, and blockers from a transcript."""
    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("transcript must be a non-empty string")
    ref = _parse_ref_date(reference_date)
    entries = _parse_transcript_lines(transcript)

    participants: list[str] = []
    seen_speakers: set[str] = set()
    actions: list[dict[str, Any]] = []
    decisions: list[dict[str, Any]] = []
    questions: list[dict[str, Any]] = []
    blockers: list[dict[str, Any]] = []

    for entry in entries:
        text = entry["text"]
        low = text.lower()
        speaker = entry["speaker"]
        if speaker != "Unknown" and speaker not in seen_speakers:
            seen_speakers.add(speaker)
            participants.append(speaker)

        is_question = text.endswith("?") or text.endswith("？") or any(q in low or q in text for q in _QUESTION_SIGNALS)
        is_decision = any(d in low or d in text for d in _DECISION_SIGNALS)
        is_blocker = any(b in low or b in text for b in _BLOCKER_SIGNALS)
        is_action = any(a in low or a in text for a in _ACTION_SIGNALS_EN) or any(a in text for a in _ACTION_SIGNALS_ZH)

        if is_decision:
            decisions.append({
                "text": text,
                "speaker": speaker,
                "line": entry["line"],
                "timestamp": entry["timestamp"],
            })
        if is_blocker:
            blockers.append({
                "text": text,
                "speaker": speaker,
                "line": entry["line"],
                "timestamp": entry["timestamp"],
                "severity": "high" if any(t in low or t in text for t in _HIGH_PRIORITY_TERMS) else "medium",
            })
        if is_question:
            questions.append({
                "text": text,
                "speaker": speaker,
                "line": entry["line"],
                "timestamp": entry["timestamp"],
            })
        if is_action and not (text.endswith("?") or text.endswith("？")):
            owner, owner_source = _extract_owner(text, speaker)
            raw_due, iso_due, due_rule = _extract_due(text, ref)
            conf = 0.35
            if owner is not None:
                conf += 0.25 if owner_source.startswith("explicit") else 0.18
            if raw_due is not None:
                conf += 0.20 if iso_due is not None else 0.12
            if any(k in low or k in text for k in ("action item", "todo", "to-do", "owner:", "待办", "行动项", "负责", "will ", "must ")):
                conf += 0.18
            conf = round(min(0.99, conf), 2)
            if not include_low_confidence and conf < 0.5:
                continue
            actions.append({
                "id": f"ACT-{len(actions) + 1:03d}",
                "text": text,
                "owner": owner,
                "owner_source": owner_source,
                "unassigned": owner is None,
                "raw_due": raw_due,
                "due_date": iso_due,
                "due_rule": due_rule,
                "priority": _infer_priority(text),
                "confidence": conf,
                "speaker": speaker,
                "line": entry["line"],
                "timestamp": entry["timestamp"],
            })

    unassigned_count = sum(1 for item in actions if item["unassigned"])
    return {
        "reference_date": ref.isoformat() if ref else None,
        "participants": participants,
        "counts": {
            "actions": len(actions),
            "unassigned_actions": unassigned_count,
            "decisions": len(decisions),
            "open_questions": len(questions),
            "blockers": len(blockers),
        },
        "action_items": actions,
        "decisions": decisions,
        "open_questions": questions,
        "blockers": blockers,
    }


def find_unassigned_actions(
    transcript: str,
    reference_date: str | None = None,
    min_confidence: float = 0.3,
) -> dict[str, Any]:
    """Identify action items missing an explicit or self-committed owner."""
    mined = mine_thread_items(transcript, reference_date=reference_date, include_low_confidence=True)
    participants = mined["participants"]
    flagged: list[dict[str, Any]] = []
    for item in mined["action_items"]:
        if not item["unassigned"] or item["confidence"] < min_confidence:
            continue
        risks = ["missing_owner"]
        if not item["raw_due"]:
            risks.append("missing_due_date")
        if item["priority"] == "high":
            risks.append("high_priority_unassigned")
        suggested = item["speaker"] if item["speaker"] != "Unknown" else (participants[0] if participants else None)
        flagged.append({
            **item,
            "risk_flags": risks,
            "suggested_owner": suggested,
        })
    return {
        "total_actions": len(mined["action_items"]),
        "unassigned_count": len(flagged),
        "participants": participants,
        "items": flagged,
    }


def deduplicate_actions(
    actions: list[dict[str, Any]],
    similarity_threshold: float = 0.72,
) -> dict[str, Any]:
    """Merge duplicate action items using bilingual token/CJK-bigram Jaccard similarity."""
    if not isinstance(actions, list):
        raise ValueError("actions must be a list of objects")
    if not (0.1 <= similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be between 0.1 and 1.0")

    clusters: list[dict[str, Any]] = []
    for raw in actions:
        if not isinstance(raw, dict) or not str(raw.get("text", "")).strip():
            continue
        tokens = _tokenize_bilingual(str(raw["text"]))
        best_idx = -1
        best_sim = 0.0
        for idx, cluster in enumerate(clusters):
            sim = _jaccard(tokens, cluster["_tokens"])
            if sim >= similarity_threshold and sim > best_sim:
                best_sim = sim
                best_idx = idx
        if best_idx == -1:
            copy = dict(raw)
            copy["merged_count"] = 1
            copy["source_lines"] = [raw["line"]] if "line" in raw else []
            clusters.append({"item": copy, "_tokens": tokens})
        else:
            existing = clusters[best_idx]["item"]
            existing["merged_count"] += 1
            if "line" in raw and raw["line"] not in existing["source_lines"]:
                existing["source_lines"].append(raw["line"])
            if float(raw.get("confidence", 0.0)) > float(existing.get("confidence", 0.0)):
                for key in ("text", "confidence"):
                    if key in raw:
                        existing[key] = raw[key]
            if not existing.get("owner") and raw.get("owner"):
                existing["owner"] = raw["owner"]
                existing["unassigned"] = False
            if not existing.get("due_date") and raw.get("due_date"):
                existing["due_date"] = raw["due_date"]
                existing["raw_due"] = raw.get("raw_due")
            clusters[best_idx]["_tokens"] |= tokens

    merged = [c["item"] for c in clusters]
    return {
        "input_count": len(actions),
        "output_count": len(merged),
        "duplicates_removed": len(actions) - len(merged),
        "similarity_threshold": similarity_threshold,
        "actions": merged,
    }


def render_checklist(
    transcript: str | None = None,
    mined: dict[str, Any] | None = None,
    fmt: str = "markdown",
    reference_date: str | None = None,
    title: str = "Action Item Checklist",
) -> dict[str, Any]:
    """Render mined conversation items as a Markdown checklist or structured JSON."""
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if mined is None:
        if transcript is None:
            raise ValueError("Provide either transcript or mined data")
        data = mine_thread_items(transcript, reference_date=reference_date)
    else:
        if not isinstance(mined, dict):
            raise ValueError("mined must be an object")
        data = mined

    if fmt == "json":
        payload = {
            "title": title,
            "reference_date": data.get("reference_date"),
            "counts": data.get("counts", {}),
            "action_items": data.get("action_items", []),
            "decisions": data.get("decisions", []),
            "blockers": data.get("blockers", []),
            "open_questions": data.get("open_questions", []),
        }
        return {"format": "json", "rendered": json.dumps(payload, ensure_ascii=False, indent=2), "checklist": payload}

    lines = [f"# {title}"]
    if data.get("reference_date"):
        lines.append(f"_Reference date: {data['reference_date']}_")
    lines.append("")
    lines.append("## Action Items")
    actions = data.get("action_items", [])
    if not actions:
        lines.append("- _No action items detected._")
    else:
        for item in actions:
            owner = f"@{item['owner']}" if item.get("owner") else "**Unassigned**"
            due = f" | due: {item['due_date']}" if item.get("due_date") else (f" | due: {item['raw_due']}" if item.get("raw_due") else "")
            prio = item.get("priority", "medium")
            conf = item.get("confidence", 0.0)
            lines.append(f"- [ ] [{item.get('id', 'ACT')}] ({prio}) {item['text']} — {owner}{due} (conf: {conf:.2f})")

    for heading, key in (("Decisions", "decisions"), ("Blockers", "blockers"), ("Open Questions", "open_questions")):
        lines.append("")
        lines.append(f"## {heading}")
        group = data.get(key, [])
        if not group:
            lines.append(f"- _No {heading.lower()} detected._")
        else:
            for entry in group:
                spk = f" ({entry['speaker']})" if entry.get("speaker") and entry["speaker"] != "Unknown" else ""
                lines.append(f"- {entry['text']}{spk}")

    return {"format": "markdown", "rendered": "\n".join(lines), "counts": data.get("counts", {})}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "mine_thread_items":
            result = mine_thread_items(
                payload["transcript"],
                payload.get("reference_date"),
                bool(payload.get("include_low_confidence", True)),
            )
        elif name == "normalize_due_date":
            result = normalize_due_date(payload["phrase"], payload["reference_date"])
        elif name == "find_unassigned_actions":
            result = find_unassigned_actions(
                payload["transcript"],
                payload.get("reference_date"),
                float(payload.get("min_confidence", 0.3)),
            )
        elif name == "deduplicate_actions":
            result = deduplicate_actions(
                payload["actions"],
                float(payload.get("similarity_threshold", 0.72)),
            )
        elif name == "render_checklist":
            result = render_checklist(
                transcript=payload.get("transcript"),
                mined=payload.get("mined"),
                fmt=str(payload.get("fmt", "markdown")),
                reference_date=payload.get("reference_date"),
                title=str(payload.get("title", "Action Item Checklist")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Bilingual transcript action item miner")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to call")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
