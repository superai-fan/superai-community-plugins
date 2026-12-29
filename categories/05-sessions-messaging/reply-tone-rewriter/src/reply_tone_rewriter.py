"""Pure-stdlib offline message tone analyzer, phrase-swap rewriter, and drafting rubric helper."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-reply-tone-rewriter"

TONES: tuple[str, ...] = ("concise", "diplomatic", "executive", "friendly")

_POLITE_MARKERS = (
    "please", "thank you", "thanks", "appreciate", "kindly", "grateful", "happy to",
    "thank", "sorry for", "apologize", "请问", "谢谢", "感谢", "麻烦", "抱歉", "辛苦", "您好",
)
_BLUNT_MARKERS = (
    "wrong", "you forgot", "you must", "do this now", "obviously", "clearly you",
    "unacceptable", "asap", "immediately", "fix this", "bad idea",
    "不对", "你忘了", "立刻", "马上", "必须", "明显错了", "太差",
)
_ASSERTIVE_MARKERS = (
    "i will", "we will", "let's", "recommend", "propose", "decision", "next step",
    "confirmed", "commit", "target", "by friday", "by tomorrow", "scheduled",
    "我会", "我们将", "建议", "决定", "下一步", "确认", "预计", "计划",
)
_HEDGE_MARKERS = (
    "maybe", "perhaps", "might", "kind of", "sort of", "i think", "just wondering",
    "sorry to bother", "if possible", "not sure", "possibly",
    "可能", "也许", "大概", "不太确定", "似乎", "好像", "不好意思打扰",
)
_ACTION_MARKERS = (
    "please ", "next step", "i will ", "we will ", "by ", "deadline", "action",
    "review ", "send ", "confirm ", "share ", "update ", "follow up", "approve ",
    "请", "下一步", "我会", "截止", "确认", "发送", "同步", "处理", "跟进", "审批",
)
_JARGON_TERMS = (
    "synergy", "leverage", "circle back", "low-hanging fruit", "move the needle",
    "boil the ocean", "bandwidth", "paradigm shift", "touch base", "deep dive",
    "utilize", "actionable", "granular", "ideate", "pivot", "holistic",
    "赋能", "抓手", "闭环", "拉通", "对齐", "沉淀", "打法", "颗粒度",
)
_PASSIVE_RE = re.compile(
    r"\b(?:is|are|was|were|be|been|being)\s+[a-z]{3,}(?:ed|en|wn|tn)\b",
    re.IGNORECASE,
)
_SENTENCE_SPLIT_RE = re.compile(r"[.!?。！？]+")
_WORD_RE = re.compile(r"[A-Za-z0-9']+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

_PHRASE_SWAPS: dict[str, list[tuple[str, str, str]]] = {
    "concise": [
        ("in order to", "to", "trim filler"),
        ("due to the fact that", "because", "trim filler"),
        ("at this point in time", "now", "trim filler"),
        ("as soon as possible", "soon", "simplify urgency"),
        ("circle back", "follow up", "replace jargon"),
        ("touch base", "check in", "replace jargon"),
        ("leverage", "use", "replace jargon"),
        ("utilize", "use", "replace jargon"),
        ("synergy", "collaboration", "replace jargon"),
        ("for the purpose of", "to", "trim filler"),
        ("it is important to note that", "note:", "trim hedging"),
        ("in the event that", "if", "trim filler"),
        ("赋能", "支持", "去除套话"),
        ("进行确认", "确认", "精简表达"),
    ],
    "diplomatic": [
        ("you forgot", "it looks like we may have missed", "soften blame"),
        ("you are wrong", "I see a slight discrepancy", "soften disagreement"),
        ("wrong", "needs adjustment", "soften tone"),
        ("do this now", "could we prioritize this shortly", "soften command"),
        ("fix this", "could you help resolve this", "soften request"),
        ("unacceptable", "a serious concern for our timeline", "de-escalate"),
        ("obviously", "as noted earlier", "remove edge"),
        ("you must", "we should aim to", "collaborative framing"),
        ("asap", "when you have a moment today", "polite urgency"),
        ("bad idea", "an approach with notable trade-offs", "constructive framing"),
        ("不对", "这里可能存在一点偏差", "缓和语气"),
        ("马上改", "麻烦您方便时优先调整", "礼貌催促"),
    ],
    "executive": [
        ("maybe we could", "I recommend we", "decisive framing"),
        ("i think", "my assessment is", "executive confidence"),
        ("kind of", "", "remove hedge"),
        ("sort of", "", "remove hedge"),
        ("just wondering if", "please confirm whether", "direct ask"),
        ("circle back", "revisit by EOD", "add concrete milestone"),
        ("touch base", "align on status", "executive phrasing"),
        ("synergy", "combined impact", "measurable language"),
        ("leverage", "use", "clear verb"),
        ("in order to", "to", "tighten wording"),
        ("可能", "预计", "提升确定性"),
        ("不好意思打扰", "请同步关注", "精炼开场"),
    ],
    "friendly": [
        ("please find attached", "I've attached", "warmer opening"),
        ("per my last email", "as mentioned earlier", "warmer callback"),
        ("do this now", "could you tackle this when you can", "friendly ask"),
        ("you must", "please make sure to", "approachable request"),
        ("utilize", "use", "conversational verb"),
        ("leverage", "use", "conversational verb"),
        ("circle back", "catch up soon", "friendly phrasing"),
        ("unacceptable", "something we'd really like to fix together", "warm de-escalation"),
        ("asap", "soon — thanks a ton", "friendly urgency"),
        ("须立即", "麻烦尽快帮忙", "友好表达"),
    ],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_message_tone",
        "description": "Score a draft message across clarity, politeness, assertiveness, conciseness, actionability, and readability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "suggest_phrase_swaps",
        "description": "Suggest targeted phrase swaps to adapt a draft toward a target tone.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "target_tone": {"type": "string", "enum": list(TONES)},
            },
            "required": ["text"],
        },
    },
    {
        "name": "rewrite_message_draft",
        "description": "Apply phrase swaps deterministically and report before/after tone score deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "target_tone": {"type": "string", "enum": list(TONES)},
            },
            "required": ["text"],
        },
    },
    {
        "name": "compare_tone_variants",
        "description": "Compare rewritten variants across concise, diplomatic, executive, and friendly tones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "tones": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["text"],
        },
    },
    {
        "name": "check_drafting_rubric",
        "description": "Evaluate a message draft against configurable length, passive-voice, jargon, and tone thresholds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "rubric": {"type": "object"},
            },
            "required": ["text"],
        },
    },
]


def _syllable_estimate(word: str) -> int:
    clean = re.sub(r"[^a-z]", "", word.lower())
    if not clean:
        return 0
    if len(clean) <= 3:
        return 1
    groups = re.findall(r"[aeiouy]+", clean)
    count = len(groups)
    if clean.endswith("e") and count > 1:
        count -= 1
    return max(1, count)


def _count_hits(text: str, phrases: tuple[str, ...]) -> list[str]:
    low = text.lower()
    hits: list[str] = []
    for p in phrases:
        if _CJK_RE.search(p):
            if p in text:
                hits.extend([p] * text.count(p))
        else:
            token = p.strip()
            found = re.findall(r"(?<!\w)" + re.escape(token) + r"(?!\w)", low)
            hits.extend(found)
    return hits


def analyze_message_tone(text: str) -> dict[str, Any]:
    """Analyze tone, clarity, jargon, passive voice, and readability of a draft message."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    stripped = text.strip()
    words = _WORD_RE.findall(stripped)
    cjk_chars = len(_CJK_RE.findall(stripped))
    word_units = len(words) + round(cjk_chars / 2)
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(stripped) if s.strip()]
    sent_count = max(1, len(sentences))
    avg_sentence_len = round(word_units / sent_count, 1)

    polite_hits = _count_hits(stripped, _POLITE_MARKERS)
    blunt_hits = _count_hits(stripped, _BLUNT_MARKERS)
    assertive_hits = _count_hits(stripped, _ASSERTIVE_MARKERS)
    hedge_hits = _count_hits(stripped, _HEDGE_MARKERS)
    action_hits = _count_hits(stripped, _ACTION_MARKERS)
    jargon_hits = _count_hits(stripped, _JARGON_TERMS)
    passive_hits = _PASSIVE_RE.findall(stripped)

    passive_ratio = round(len(passive_hits) / sent_count, 3)
    jargon_ratio = round(len(jargon_hits) / max(1, word_units), 3)

    if words:
        syllables = sum(_syllable_estimate(w) for w in words)
        flesch = 206.835 - 1.015 * (len(words) / sent_count) - 84.6 * (syllables / len(words))
        readability_score = round(max(0.0, min(100.0, flesch)), 1)
    else:
        readability_score = round(max(0.0, min(100.0, 90.0 - max(0.0, avg_sentence_len - 18.0) * 2.0)), 1)

    readability_grade = (
        "easy" if readability_score >= 70 else "standard" if readability_score >= 50 else "dense"
    )

    politeness = max(0.0, min(100.0, 62.0 + len(polite_hits) * 14.0 - len(blunt_hits) * 18.0))
    assertiveness = max(0.0, min(100.0, 55.0 + len(assertive_hits) * 13.0 - len(hedge_hits) * 11.0))
    conciseness = max(0.0, min(100.0, 98.0 - max(0.0, avg_sentence_len - 14.0) * 2.8 - len(jargon_hits) * 6.0))
    clarity = max(0.0, min(100.0, 88.0 - len(jargon_hits) * 10.0 - len(passive_hits) * 8.0 - max(0.0, avg_sentence_len - 20.0) * 2.0))
    actionability = max(0.0, min(100.0, 40.0 + min(3, len(action_hits)) * 20.0))

    scores = {
        "clarity": round(clarity, 1),
        "politeness": round(politeness, 1),
        "assertiveness": round(assertiveness, 1),
        "conciseness": round(conciseness, 1),
        "actionability": round(actionability, 1),
        "readability": readability_score,
    }
    overall = round(sum(scores.values()) / len(scores), 1)
    dominant = (
        "blunt" if len(blunt_hits) >= 2
        else "hedging" if len(hedge_hits) >= 2
        else "diplomatic" if scores["politeness"] >= 80
        else "executive" if scores["assertiveness"] >= 78 and scores["conciseness"] >= 75
        else "balanced"
    )
    return {
        "word_units": word_units,
        "sentence_count": sent_count,
        "avg_sentence_len": avg_sentence_len,
        "passive_voice_count": len(passive_hits),
        "passive_ratio": passive_ratio,
        "jargon_hits": sorted(set(jargon_hits)),
        "jargon_ratio": jargon_ratio,
        "hedge_hits": sorted(set(hedge_hits)),
        "blunt_hits": sorted(set(blunt_hits)),
        "dominant_tone": dominant,
        "readability_grade": readability_grade,
        "scores": scores,
        "overall_score": overall,
    }


def _match_case(original: str, replacement: str) -> str:
    if not replacement:
        return ""
    if original.isupper() and len(original) > 1:
        return replacement.upper()
    if original[0].isupper() and replacement[0].islower():
        return replacement[0].upper() + replacement[1:]
    return replacement


def _apply_swaps(text: str, target_tone: str) -> tuple[str, list[dict[str, str]]]:
    if target_tone not in TONES:
        raise ValueError(f"Unknown target_tone '{target_tone}'; expected one of {TONES}")
    updated = text
    changes: list[dict[str, str]] = []
    for src, dst, reason in _PHRASE_SWAPS[target_tone]:
        if _CJK_RE.search(src):
            if src in updated:
                updated = updated.replace(src, dst)
                changes.append({"from": src, "to": dst, "reason": reason})
        else:
            pat = re.compile(r"(?<!\w)" + re.escape(src) + r"(?!\w)", re.IGNORECASE)
            match = pat.search(updated)
            if match:
                def _sub(m: re.Match[str], r: str = dst) -> str:
                    return _match_case(m.group(0), r)
                updated = pat.sub(_sub, updated)
                changes.append({"from": match.group(0), "to": _match_case(match.group(0), dst), "reason": reason})
    updated = re.sub(r"[ \t]{2,}", " ", updated)
    updated = re.sub(r"\s+([,.;:!?])", r"\1", updated).strip()
    return updated, changes


def suggest_phrase_swaps(text: str, target_tone: str = "concise") -> dict[str, Any]:
    """Suggest phrase swaps to move a message toward the requested target tone."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    preview, changes = _apply_swaps(text, target_tone)
    return {
        "target_tone": target_tone,
        "swap_count": len(changes),
        "swaps": changes,
        "preview": preview,
    }


def rewrite_message_draft(text: str, target_tone: str = "concise") -> dict[str, Any]:
    """Rewrite a draft deterministically and return before/after tone score deltas."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    before = analyze_message_tone(text)
    rewritten, changes = _apply_swaps(text, target_tone)
    after = analyze_message_tone(rewritten) if rewritten else before
    deltas = {
        key: round(after["scores"][key] - before["scores"][key], 1)
        for key in before["scores"]
    }
    return {
        "target_tone": target_tone,
        "original": text,
        "rewritten": rewritten,
        "changes_applied": changes,
        "score_before": before["overall_score"],
        "score_after": after["overall_score"],
        "overall_delta": round(after["overall_score"] - before["overall_score"], 1),
        "dimension_deltas": deltas,
    }


def compare_tone_variants(text: str, tones: list[str] | None = None) -> dict[str, Any]:
    """Compare draft rewrites across multiple target tones side-by-side."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    selected = list(tones) if tones else list(TONES)
    variants: list[dict[str, Any]] = []
    for tone in selected:
        rw = rewrite_message_draft(text, target_tone=tone)
        variants.append({
            "target_tone": tone,
            "rewritten": rw["rewritten"],
            "change_count": len(rw["changes_applied"]),
            "score_after": rw["score_after"],
            "overall_delta": rw["overall_delta"],
        })
    best = max(variants, key=lambda v: (v["score_after"], v["change_count"]))
    return {
        "recommended_tone": best["target_tone"],
        "variants": variants,
    }


def check_drafting_rubric(text: str, rubric: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate a draft message against configurable drafting rubric rules."""
    analysis = analyze_message_tone(text)
    cfg = rubric or {
        "max_words": 150,
        "max_passive_ratio": 0.5,
        "require_next_step": True,
        "forbidden_jargon": list(_JARGON_TERMS[:10]),
        "min_politeness_score": 55.0,
        "min_clarity_score": 65.0,
    }
    if not isinstance(cfg, dict):
        raise ValueError("rubric must be an object")

    violations: list[str] = []
    if "max_words" in cfg and analysis["word_units"] > int(cfg["max_words"]):
        violations.append(f"exceeds_max_words:{analysis['word_units']}>{cfg['max_words']}")
    if "max_passive_ratio" in cfg and analysis["passive_ratio"] > float(cfg["max_passive_ratio"]):
        violations.append(f"passive_ratio_too_high:{analysis['passive_ratio']}>{cfg['max_passive_ratio']}")
    if cfg.get("require_next_step") and analysis["scores"]["actionability"] < 60.0:
        violations.append("missing_clear_next_step")
    for j in cfg.get("forbidden_jargon", []):
        if str(j).lower() in text.lower() or str(j) in text:
            violations.append(f"forbidden_jargon:{j}")
    if "min_politeness_score" in cfg and analysis["scores"]["politeness"] < float(cfg["min_politeness_score"]):
        violations.append(f"politeness_below_min:{analysis['scores']['politeness']}<{cfg['min_politeness_score']}")
    if "min_clarity_score" in cfg and analysis["scores"]["clarity"] < float(cfg["min_clarity_score"]):
        violations.append(f"clarity_below_min:{analysis['scores']['clarity']}<{cfg['min_clarity_score']}")

    return {
        "passed": len(violations) == 0,
        "violation_count": len(violations),
        "violations": violations,
        "overall_score": analysis["overall_score"],
        "dominant_tone": analysis["dominant_tone"],
        "scores": analysis["scores"],
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "analyze_message_tone":
            result = analyze_message_tone(payload["text"])
        elif name == "suggest_phrase_swaps":
            result = suggest_phrase_swaps(payload["text"], str(payload.get("target_tone", "concise")))
        elif name == "rewrite_message_draft":
            result = rewrite_message_draft(payload["text"], str(payload.get("target_tone", "concise")))
        elif name == "compare_tone_variants":
            result = compare_tone_variants(payload["text"], payload.get("tones"))
        elif name == "check_drafting_rubric":
            result = check_drafting_rubric(payload["text"], payload.get("rubric"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline message tone analyzer and rewriter")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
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
