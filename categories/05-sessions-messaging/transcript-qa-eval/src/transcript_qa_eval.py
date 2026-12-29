"""Pure-stdlib multi-turn conversation QA rubric evaluator and coaching report generator."""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-transcript-qa-eval"

_HEDGING_EN: tuple[str, ...] = (
    "maybe", "perhaps", "might", "possibly", "i think", "i guess", "not sure",
    "sort of", "kind of", "somewhat", "probably", "it seems", "could be",
    "presumably", "apparently", "arguably",
)
_HEDGING_ZH: tuple[str, ...] = (
    "可能", "也许", "大概", "不确定", "似乎", "好像", "或许", "应该吧", "差不多", "未必",
)
_QUESTION_RE = re.compile(
    r"[?？]|\b(?:how|what|why|when|where|which|who|can you|could you|is it possible|would you)\b|请问|怎么|如何|为什么|是否|能不能|可不可以|哪里|什么时候",
    re.IGNORECASE,
)
_EVASIVE_RE = re.compile(
    r"^\s*(?:ok|okay|sure|thanks|noted|got it|hi|hello|好的|收到|嗯|明白)[.!。！\s]*$|not sure|don't know|cannot answer|无法回答|不清楚",
    re.IGNORECASE,
)
_STEP_HINT_RE = re.compile(
    r"(?:\bstep\s*\d+|\b\d+\.\s+|\[\d+\]|source:|reference:|steps?:|步骤|第[一二三四五1-5]步|参考)",
    re.IGNORECASE,
)
_ESCALATION_RULES: tuple[tuple[str, str, str], ...] = (
    ("legal_threat", "critical", r"\b(?:lawsuit|legal action|attorney|lawyer|regulator|sue you)\b|法务|律师|起诉|监管投诉"),
    ("manager_request", "high", r"\b(?:speak to (?:a )?manager|supervisor|escalate|human agent|real person)\b|转人工|找主管|经理|升级处理"),
    ("refund_or_churn", "high", r"\b(?:full refund|cancel my account|chargeback|switch provider)\b|退款|退订|注销账号|换平台"),
    ("strong_frustration", "medium", r"\b(?:unacceptable|ridiculous|terrible|furious|worst support|formal complaint|still broken)\b|太差了|无法接受|投诉|反复出现|多次反馈"),
    ("mild_friction", "low", r"\b(?:frustrated|annoyed|disappointed|confused|already asked)\b|失望|烦躁|已经问过|不满意"),
)
_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_WORD_RE = re.compile(r"[a-z0-9]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_transcript",
        "description": "Score a multi-turn conversation transcript across 7 QA dimensions and emit coaching items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "expected_guidelines": {"type": "object"},
                "pass_threshold": {"type": "number"},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "detect_repetition_loops",
        "description": "Detect repeated n-grams and near-duplicate assistant/user turn loops.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "ngram_size": {"type": "integer"},
                "similarity_threshold": {"type": "number"},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "analyze_latency",
        "description": "Compute response latency percentiles (p50/p90/p95/p99) and SLA breaches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "detect_escalations",
        "description": "Scan conversation turns for EN/ZH escalation, frustration, and compliance risk signals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "generate_coaching_report",
        "description": "Render an actionable Markdown or JSON coaching report from a scorecard or raw messages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scorecard": {"type": "object"},
                "messages": {"type": "array", "items": {"type": "object"}},
                "format": {"type": "string", "enum": ["markdown", "json"]},
            },
        },
    },
]


def _validate_messages(messages: Any) -> list[dict[str, Any]]:
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list of objects")
    normalized: list[dict[str, Any]] = []
    for idx, msg in enumerate(messages):
        if not isinstance(msg, dict) or "role" not in msg:
            raise ValueError(f"message at index {idx} must be an object with 'role'")
        normalized.append(msg)
    return normalized


def _msg_text(msg: dict[str, Any]) -> str:
    content = msg.get("content", "")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return " ".join(str(p.get("text", p)) if isinstance(p, dict) else str(p) for p in content).strip()
    return str(content).strip()


def _tokenize_mixed(text: str) -> list[str]:
    low = text.lower()
    tokens: list[str] = []
    for chunk in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", low):
        if _CJK_CHAR_RE.match(chunk):
            tokens.extend(list(chunk))
        else:
            tokens.append(chunk)
    return tokens


def _word_units(text: str) -> int:
    latin_words = len(_LATIN_WORD_RE.findall(text.lower()))
    cjk_chars = len(_CJK_CHAR_RE.findall(text))
    return latin_words + max(0, round(cjk_chars / 2))


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return round(sorted_vals[lo], 2)
    frac = rank - lo
    return round(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * frac, 2)


def _parse_ts(value: Any) -> dt.datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(raw)
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None


def analyze_latency(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute response latency distribution from latency_ms or ISO timestamp deltas."""
    msgs = _validate_messages(messages)
    samples: list[float] = []
    last_user_ts: dt.datetime | None = None

    for msg in msgs:
        role = str(msg.get("role")).lower()
        ts = _parse_ts(msg.get("timestamp"))
        if role == "user":
            last_user_ts = ts
            continue
        if role == "assistant":
            if msg.get("latency_ms") is not None:
                val = float(msg["latency_ms"])
                if val >= 0:
                    samples.append(val)
            elif ts is not None and last_user_ts is not None:
                delta_ms = (ts - last_user_ts).total_seconds() * 1000.0
                if delta_ms >= 0:
                    samples.append(round(delta_ms, 2))
            last_user_ts = None

    sorted_s = sorted(samples)
    if not sorted_s:
        return {
            "count": 0,
            "min_ms": 0.0,
            "mean_ms": 0.0,
            "p50_ms": 0.0,
            "p90_ms": 0.0,
            "p95_ms": 0.0,
            "p99_ms": 0.0,
            "max_ms": 0.0,
            "sla_breaches_over_5s": 0,
            "sla_breaches_over_15s": 0,
        }
    return {
        "count": len(sorted_s),
        "min_ms": round(sorted_s[0], 2),
        "mean_ms": round(sum(sorted_s) / len(sorted_s), 2),
        "p50_ms": _percentile(sorted_s, 50),
        "p90_ms": _percentile(sorted_s, 90),
        "p95_ms": _percentile(sorted_s, 95),
        "p99_ms": _percentile(sorted_s, 99),
        "max_ms": round(sorted_s[-1], 2),
        "sla_breaches_over_5s": sum(1 for v in sorted_s if v > 5000.0),
        "sla_breaches_over_15s": sum(1 for v in sorted_s if v > 15000.0),
    }


def detect_repetition_loops(
    messages: list[dict[str, Any]],
    ngram_size: int = 3,
    similarity_threshold: float = 0.65,
) -> dict[str, Any]:
    """Detect repeated n-grams and near-duplicate turn loops across a transcript."""
    msgs = _validate_messages(messages)
    if ngram_size < 2 or ngram_size > 8:
        raise ValueError("ngram_size must be between 2 and 8")
    if not (0.2 <= similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be between 0.2 and 1.0")

    ngram_counts: collections.Counter[str] = collections.Counter()
    total_ngrams = 0
    assistant_tokens: list[tuple[int, set[str]]] = []

    for idx, msg in enumerate(msgs):
        role = str(msg.get("role")).lower()
        if role == "system":
            continue
        text = _msg_text(msg)
        toks = _tokenize_mixed(text)
        if role == "assistant":
            assistant_tokens.append((idx, set(toks)))
            if len(toks) >= ngram_size:
                for pos in range(len(toks) - ngram_size + 1):
                    gram = " ".join(toks[pos : pos + ngram_size])
                    ngram_counts[gram] += 1
                    total_ngrams += 1

    repeated_ngrams = [
        {"ngram": gram, "count": cnt}
        for gram, cnt in ngram_counts.most_common(12)
        if cnt >= 2
    ]
    repeated_hits = sum(cnt - 1 for cnt in ngram_counts.values() if cnt >= 2)
    repetition_ratio = round(repeated_hits / total_ngrams, 4) if total_ngrams else 0.0

    similar_pairs: list[dict[str, Any]] = []
    for i in range(len(assistant_tokens)):
        idx_a, set_a = assistant_tokens[i]
        if not set_a:
            continue
        for j in range(i + 1, len(assistant_tokens)):
            idx_b, set_b = assistant_tokens[j]
            if not set_b:
                continue
            union = len(set_a | set_b)
            sim = len(set_a & set_b) / union if union else 0.0
            if sim >= similarity_threshold:
                similar_pairs.append({
                    "turn_a": idx_a,
                    "turn_b": idx_b,
                    "similarity": round(sim, 3),
                })

    loop_detected = bool(similar_pairs) or repetition_ratio >= 0.18
    return {
        "ngram_size": ngram_size,
        "total_ngrams": total_ngrams,
        "repetition_ratio": repetition_ratio,
        "repeated_ngrams": repeated_ngrams,
        "similar_turn_pairs": similar_pairs,
        "loop_detected": loop_detected,
    }


def detect_escalations(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect EN/ZH escalation, frustration, refund, and legal threat signals."""
    msgs = _validate_messages(messages)
    signals: list[dict[str, Any]] = []
    severity_rank = {"none": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
    highest = "none"

    for idx, msg in enumerate(msgs):
        if str(msg.get("role")).lower() != "user":
            continue
        text = _msg_text(msg)
        for category, severity, pattern in _ESCALATION_RULES:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                signals.append({
                    "turn_index": idx,
                    "category": category,
                    "severity": severity,
                    "matched": match.group(0),
                    "excerpt": text[:120],
                })
                if severity_rank[severity] > severity_rank[highest]:
                    highest = severity

    return {
        "escalation_detected": len(signals) > 0,
        "signal_count": len(signals),
        "highest_severity": highest,
        "signals": signals,
    }


def _compute_turn_balance(msgs: list[dict[str, Any]]) -> dict[str, Any]:
    user_turns = 0
    asst_turns = 0
    user_words = 0
    asst_words = 0
    max_streak = 0
    cur_streak = 0
    prev_role = ""
    for msg in msgs:
        role = str(msg.get("role")).lower()
        if role == "system":
            continue
        units = _word_units(_msg_text(msg))
        if role == "user":
            user_turns += 1
            user_words += units
        elif role == "assistant":
            asst_turns += 1
            asst_words += units
        if role == prev_role and role in ("user", "assistant"):
            cur_streak += 1
        else:
            cur_streak = 1
            prev_role = role
        max_streak = max(max_streak, cur_streak)

    total_words = user_words + asst_words
    asst_share = round(asst_words / total_words, 4) if total_words else 0.0
    if total_words == 0 or asst_turns == 0:
        score = 40.0
    elif 0.35 <= asst_share <= 0.78:
        score = 100.0
    elif 0.25 <= asst_share <= 0.88:
        score = 78.0
    else:
        score = 52.0
    if max_streak >= 3:
        score -= min(20.0, (max_streak - 2) * 8.0)
    return {
        "user_turns": user_turns,
        "assistant_turns": asst_turns,
        "user_words": user_words,
        "assistant_words": asst_words,
        "assistant_share": asst_share,
        "max_monologue_streak": max_streak,
        "score": round(max(0.0, score), 1),
    }


def _compute_unresolved_questions(msgs: list[dict[str, Any]]) -> dict[str, Any]:
    unresolved: list[dict[str, Any]] = []
    total_questions = 0
    for idx, msg in enumerate(msgs):
        if str(msg.get("role")).lower() != "user":
            continue
        text = _msg_text(msg)
        if not _QUESTION_RE.search(text):
            continue
        total_questions += 1
        next_asst = None
        for probe in range(idx + 1, len(msgs)):
            role = str(msgs[probe].get("role")).lower()
            if role == "assistant":
                next_asst = _msg_text(msgs[probe])
                break
            if role == "user":
                break
        if next_asst is None:
            unresolved.append({"turn_index": idx, "question": text[:120], "reason": "no_assistant_reply"})
        elif len(next_asst) < 12 or _EVASIVE_RE.search(next_asst):
            unresolved.append({"turn_index": idx, "question": text[:120], "reason": "evasive_or_too_brief"})
    ratio = len(unresolved) / total_questions if total_questions else 0.0
    score = round(max(0.0, 100.0 - ratio * 85.0), 1)
    return {
        "total_questions": total_questions,
        "unresolved_count": len(unresolved),
        "unresolved": unresolved,
        "score": score,
    }


def _compute_hedging(msgs: list[dict[str, Any]]) -> dict[str, Any]:
    combined = " ".join(_msg_text(m) for m in msgs if str(m.get("role")).lower() == "assistant")
    low = combined.lower()
    hits: list[str] = []
    for phrase in _HEDGING_EN:
        hits.extend([phrase] * len(re.findall(r"\b" + re.escape(phrase) + r"\b", low)))
    for phrase in _HEDGING_ZH:
        hits.extend([phrase] * combined.count(phrase))
    units = max(1, _word_units(combined))
    density_per_100 = round((len(hits) / units) * 100.0, 2)
    score = 100.0 if density_per_100 <= 2.0 else max(25.0, 100.0 - (density_per_100 - 2.0) * 6.5)
    return {
        "hedge_count": len(hits),
        "assistant_units": units,
        "density_per_100": density_per_100,
        "matched_phrases": sorted(set(hits)),
        "score": round(score, 1),
    }


def _compute_adherence(msgs: list[dict[str, Any]], guidelines: dict[str, Any] | None) -> dict[str, Any]:
    if not guidelines:
        return {"checked": False, "passed_checks": 0, "total_checks": 0, "violations": [], "score": 90.0}
    if not isinstance(guidelines, dict):
        raise ValueError("expected_guidelines must be an object")
    asst_texts = [_msg_text(m) for m in msgs if str(m.get("role")).lower() == "assistant"]
    combined = "\n".join(asst_texts)
    low = combined.lower()
    violations: list[str] = []
    total = 0

    for kw in guidelines.get("required_keywords", []):
        total += 1
        if str(kw).lower() not in low:
            violations.append(f"missing_required_keyword:{kw}")
    for kw in guidelines.get("forbidden_keywords", []):
        total += 1
        if str(kw).lower() in low:
            violations.append(f"found_forbidden_keyword:{kw}")
    if "max_assistant_chars" in guidelines:
        total += 1
        limit = int(guidelines["max_assistant_chars"])
        if any(len(t) > limit for t in asst_texts):
            violations.append(f"assistant_turn_exceeds_max_chars:{limit}")
    if guidelines.get("require_citation_or_step"):
        total += 1
        if not _STEP_HINT_RE.search(combined):
            violations.append("missing_citation_or_step_structure")
    if guidelines.get("language") in ("en", "zh"):
        total += 1
        cjk_n = len(_CJK_CHAR_RE.findall(combined))
        latin_n = len(_LATIN_WORD_RE.findall(low))
        if guidelines["language"] == "zh" and cjk_n == 0:
            violations.append("expected_chinese_response")
        elif guidelines["language"] == "en" and cjk_n > latin_n * 2 and cjk_n > 0:
            violations.append("expected_english_response")

    passed = total - len(violations)
    score = round((passed / total) * 100.0, 1) if total else 100.0
    return {
        "checked": True,
        "passed_checks": passed,
        "total_checks": total,
        "violations": violations,
        "score": score,
    }


def _build_coaching_items(
    balance: dict[str, Any],
    questions: dict[str, Any],
    repetition: dict[str, Any],
    hedging: dict[str, Any],
    adherence: dict[str, Any],
    escalation: dict[str, Any],
    latency: dict[str, Any],
) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    if escalation["highest_severity"] in ("critical", "high"):
        items.append({"priority": "high", "dimension": "escalation", "action": "Route immediately to a human lead and acknowledge customer frustration."})
    elif escalation["signal_count"] > 0:
        items.append({"priority": "medium", "dimension": "escalation", "action": "Add empathetic de-escalation phrasing before troubleshooting steps."})
    if questions["unresolved_count"] > 0:
        items.append({"priority": "high", "dimension": "unresolved_questions", "action": f"Answer all {questions['unresolved_count']} unresolved user question(s) directly before closing."})
    if repetition["loop_detected"]:
        items.append({"priority": "high", "dimension": "repetition", "action": "Break repetition loops by summarizing progress and introducing concrete next actions."})
    if hedging["density_per_100"] > 5.0:
        items.append({"priority": "medium", "dimension": "hedging", "action": "Replace excessive hedging words with verified facts or explicit uncertainty scopes."})
    if adherence["violations"]:
        items.append({"priority": "high", "dimension": "instruction_adherence", "action": f"Resolve guideline violations: {', '.join(adherence['violations'][:4])}."})
    if balance["score"] < 75.0:
        items.append({"priority": "medium", "dimension": "turn_balance", "action": "Rebalance turn length and avoid long single-party monologue streaks."})
    if latency["count"] > 0 and latency["p95_ms"] > 5000.0:
        items.append({"priority": "medium", "dimension": "latency", "action": f"Reduce p95 response latency ({latency['p95_ms']} ms) below the 5000 ms target."})
    if not items:
        items.append({"priority": "low", "dimension": "overall", "action": "Conversation meets QA rubric targets; keep clear step-by-step responses."})
    return items


def evaluate_transcript(
    messages: list[dict[str, Any]],
    expected_guidelines: dict[str, Any] | None = None,
    pass_threshold: float = 70.0,
) -> dict[str, Any]:
    """Run full 7-dimension QA evaluation on a multi-turn conversation."""
    msgs = _validate_messages(messages)
    balance = _compute_turn_balance(msgs)
    questions = _compute_unresolved_questions(msgs)
    repetition = detect_repetition_loops(msgs)
    hedging = _compute_hedging(msgs)
    adherence = _compute_adherence(msgs, expected_guidelines)
    escalation = detect_escalations(msgs)
    latency = analyze_latency(msgs)

    rep_score = round(max(0.0, 100.0 - repetition["repetition_ratio"] * 220.0 - len(repetition["similar_turn_pairs"]) * 20.0), 1)
    esc_penalty = {"none": 0.0, "low": 10.0, "medium": 25.0, "high": 45.0, "critical": 65.0}[escalation["highest_severity"]]
    esc_score = round(max(0.0, 100.0 - esc_penalty), 1)
    lat_score = 90.0 if latency["count"] == 0 else (100.0 if latency["p95_ms"] <= 3000 else (80.0 if latency["p95_ms"] <= 5000 else 55.0))

    dimension_scores = {
        "turn_balance": balance["score"],
        "unresolved_questions": questions["score"],
        "repetition": rep_score,
        "hedging": hedging["score"],
        "instruction_adherence": adherence["score"],
        "escalation": esc_score,
        "latency": lat_score,
    }
    weights = {
        "turn_balance": 0.12,
        "unresolved_questions": 0.22,
        "repetition": 0.16,
        "hedging": 0.10,
        "instruction_adherence": 0.20,
        "escalation": 0.12,
        "latency": 0.08,
    }
    overall = round(sum(dimension_scores[k] * weights[k] for k in weights), 1)
    grade = "A" if overall >= 90 else "B" if overall >= 80 else "C" if overall >= 70 else "D" if overall >= 60 else "F"
    coaching = _build_coaching_items(balance, questions, repetition, hedging, adherence, escalation, latency)

    return {
        "overall_score": overall,
        "grade": grade,
        "pass_threshold": pass_threshold,
        "passed": overall >= pass_threshold,
        "dimension_scores": dimension_scores,
        "turn_balance": balance,
        "unresolved_questions": questions,
        "repetition": repetition,
        "hedging": hedging,
        "instruction_adherence": adherence,
        "escalation": escalation,
        "latency": latency,
        "coaching_items": coaching,
    }


def generate_coaching_report(
    scorecard: dict[str, Any] | None = None,
    messages: list[dict[str, Any]] | None = None,
    fmt: str = "markdown",
) -> dict[str, Any]:
    """Generate a prioritized Markdown or JSON coaching report."""
    if fmt not in ("markdown", "json"):
        raise ValueError("format must be 'markdown' or 'json'")
    if scorecard is None:
        if messages is None:
            raise ValueError("Provide either scorecard or messages")
        card = evaluate_transcript(messages)
    else:
        if not isinstance(scorecard, dict):
            raise ValueError("scorecard must be an object")
        card = scorecard

    if fmt == "json":
        report_obj = {
            "overall_score": card.get("overall_score"),
            "grade": card.get("grade"),
            "passed": card.get("passed"),
            "dimension_scores": card.get("dimension_scores", {}),
            "coaching_items": card.get("coaching_items", []),
        }
        return {"format": "json", "rendered": json.dumps(report_obj, ensure_ascii=False, indent=2), "report": report_obj}

    lines = [
        "# Conversation QA Coaching Report",
        f"- **Overall Score**: {card.get('overall_score', 0)} / 100 (Grade **{card.get('grade', 'N/A')}**)",
        f"- **Passed**: {'Yes' if card.get('passed') else 'No'}",
        "",
        "## Dimension Scores",
        "| Dimension | Score |",
        "| --- | --- |",
    ]
    for dim, val in card.get("dimension_scores", {}).items():
        lines.append(f"| {dim} | {val} |")
    lines.append("")
    lines.append("## Actionable Coaching Items")
    for item in card.get("coaching_items", []):
        lines.append(f"- **[{item.get('priority', 'medium').upper()}]** ({item.get('dimension', 'general')}) {item.get('action', '')}")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "evaluate_transcript":
            result = evaluate_transcript(
                payload["messages"],
                payload.get("expected_guidelines"),
                float(payload.get("pass_threshold", 70.0)),
            )
        elif name == "detect_repetition_loops":
            result = detect_repetition_loops(
                payload["messages"],
                int(payload.get("ngram_size", 3)),
                float(payload.get("similarity_threshold", 0.65)),
            )
        elif name == "analyze_latency":
            result = analyze_latency(payload["messages"])
        elif name == "detect_escalations":
            result = detect_escalations(payload["messages"])
        elif name == "generate_coaching_report":
            result = generate_coaching_report(
                scorecard=payload.get("scorecard"),
                messages=payload.get("messages"),
                fmt=str(payload.get("format", "markdown")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Conversation transcript QA rubric evaluator")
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
