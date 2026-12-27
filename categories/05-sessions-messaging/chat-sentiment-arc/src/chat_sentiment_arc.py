"""Chat Sentiment Arc: turn-by-turn sentiment, empathy, frustration valley, and recovery analyzer."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-chat-sentiment-arc"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_turn_sentiment",
        "description": "Score lexical sentiment (-1 to +1) and empathy (0 to 1) for a single EN/ZH chat turn.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Turn message text."},
                "role": {"type": "string", "description": "Optional speaker role (user/agent/etc.)."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "analyze_sentiment_arc",
        "description": "Compute turn-by-turn sentiment trajectory, frustration valleys, recovery slope, and empathy average.",
        "parameters": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "description": "List of turn objects with role and text."},
                "valley_threshold": {"type": "number", "description": "Score threshold defining frustration valley (default -0.20)."},
            },
            "required": ["turns"],
        },
    },
    {
        "name": "detect_escalation_turns",
        "description": "Flag turns showing sharp sentiment drops, anger/urgency cues, or complaint/churn threats.",
        "parameters": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "description": "Conversation turns."},
                "drop_threshold": {"type": "number", "description": "Minimum negative delta to flag a drop (default 0.35)."},
            },
            "required": ["turns"],
        },
    },
    {
        "name": "score_closing_satisfaction",
        "description": "Evaluate closing conversation turns for resolution confirmation, gratitude, and residual frustration.",
        "parameters": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "description": "Conversation turns."},
                "tail_size": {"type": "integer", "description": "Number of closing turns to inspect (default 3)."},
            },
            "required": ["turns"],
        },
    },
    {
        "name": "render_sentiment_report",
        "description": "Render combined Markdown (with sparkline) or JSON sentiment arc report.",
        "parameters": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "description": "Conversation turns."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["turns"],
        },
    },
]

_WORD_RE = re.compile(r"[A-Za-z']+")
_NEG_EN = {"not", "no", "never", "neither", "hardly", "cannot", "can't", "don't", "doesn't", "didn't", "won't", "isn't", "aren't", "wasn't"}
_INTENS_EN = {"very", "extremely", "really", "super", "totally", "completely", "so", "too", "severely", "urgently"}
_POS_EN: dict[str, float] = {
    "great": 0.7, "good": 0.5, "awesome": 0.85, "excellent": 0.85, "helpful": 0.65,
    "thanks": 0.6, "thank": 0.55, "appreciate": 0.7, "resolved": 0.7, "fixed": 0.6,
    "works": 0.55, "working": 0.45, "happy": 0.75, "satisfied": 0.75, "clear": 0.45,
    "perfect": 0.85, "smooth": 0.6, "fast": 0.45, "quick": 0.45, "love": 0.8, "nice": 0.5,
}
_NEG_EN_LEX: dict[str, float] = {
    "bad": -0.6, "broken": -0.75, "frustrated": -0.8, "frustrating": -0.8, "angry": -0.85,
    "terrible": -0.9, "awful": -0.9, "worst": -0.95, "unacceptable": -0.9, "failed": -0.7,
    "failure": -0.7, "error": -0.45, "bug": -0.45, "slow": -0.5, "stuck": -0.55,
    "outage": -0.8, "issue": -0.35, "problem": -0.4, "confused": -0.45, "delay": -0.5,
    "cancel": -0.75, "refund": -0.7, "useless": -0.85, "disappointed": -0.75, "hate": -0.9,
}
_POS_ZH: list[tuple[str, float]] = [
    ("非常感谢", 0.85), ("太好了", 0.85), ("满意", 0.75), ("感谢", 0.65), ("谢谢", 0.6),
    ("解决", 0.65), ("搞定", 0.7), ("恢复", 0.55), ("正常", 0.45), ("顺畅", 0.65),
    ("清楚", 0.45), ("很棒", 0.8), ("不错", 0.55), ("专业", 0.6), ("及时", 0.55),
]
_NEG_ZH: list[tuple[str, float]] = [
    ("太差", -0.85), ("气死", -0.9), ("崩溃", -0.85), ("无法使用", -0.85), ("报错", -0.55),
    ("失败", -0.65), ("卡顿", -0.55), ("失望", -0.75), ("不满", -0.75), ("投诉", -0.9),
    ("退款", -0.75), ("取消", -0.6), ("糟糕", -0.85), ("麻烦", -0.45), ("耽误", -0.6),
    ("没解决", -0.8), ("还是不行", -0.8), ("烦", -0.65), ("慢", -0.45), ("问题", -0.3),
]
_EMPATHY_RE = re.compile(
    r"(?:\b(?:i\s+understand|sorry|apologize|apologies|hear\s+you|happy\s+to\s+help|let\s+me\s+(?:fix|check|help)|thank\s+you\s+for\s+(?:your\s+)?patience|completely\s+fair|i\s+appreciate)\b|理解您的|非常抱歉|抱歉|不好意思|马上帮您|立即为您|感谢您的耐心|我来跟进|请放心)",
    re.IGNORECASE,
)
_ESCALATION_RE = re.compile(
    r"(?:\b(?:escalat\w*|manager|supervisor|lawyer|legal|chargeback|cancel\s+my|switching\s+to|unacceptable|ridiculous|still\s+broken|third\s+time)\b|投诉|升级处理|找你们主管|经理|退款|退订|法务|太离谱|第三次|忍无可忍)",
    re.IGNORECASE,
)
_SPARK_CHARS = "▁▂▃▄▅▆▇█"


def _clamp(val: float, low: float = -1.0, high: float = 1.0) -> float:
    return max(low, min(high, val))


def score_turn_sentiment(text: str, role: str = "") -> dict[str, Any]:
    if not isinstance(text, str):
        raise ValueError("text must be a string.")
    clean = text.strip()
    if not clean:
        return {"role": role, "score": 0.0, "label": "neutral", "empathy": 0.0, "signals": []}

    words = [w.lower() for w in _WORD_RE.findall(clean)]
    weighted_sum = 0.0
    hits = 0
    signals: list[str] = []

    for idx, word in enumerate(words):
        val = _POS_EN.get(word, _NEG_EN_LEX.get(word, 0.0))
        if val == 0.0:
            continue
        prev = words[max(0, idx - 2) : idx]
        if any(p in _NEG_EN for p in prev):
            val = -val * 0.85
        if any(p in _INTENS_EN for p in prev):
            val *= 1.25
        weighted_sum += val
        hits += 1
        signals.append(word)

    for phrase, val in _POS_ZH + _NEG_ZH:
        pos = clean.find(phrase)
        if pos == -1:
            continue
        prefix = clean[max(0, pos - 2) : pos]
        adj = val
        if any(n in prefix for n in ("不", "没", "未")) and phrase not in {"没解决", "还是不行"}:
            adj = -val * 0.8
        weighted_sum += adj
        hits += 1
        signals.append(phrase)

    if hits > 0:
        raw = weighted_sum / math.sqrt(hits)
    else:
        raw = 0.0

    exclam = min(3, clean.count("!") + clean.count("！"))
    if exclam > 0 and raw != 0:
        raw += (0.06 * exclam) if raw > 0 else (-0.06 * exclam)
    score = round(_clamp(raw), 4)

    empathy_hits = len(_EMPATHY_RE.findall(clean))
    empathy = round(min(1.0, empathy_hits * 0.45), 4)
    label = "positive" if score >= 0.2 else ("negative" if score <= -0.2 else "neutral")
    return {"role": role, "score": score, "label": label, "empathy": empathy, "signals": signals[:8]}


def _normalize_turns(turns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(turns, list) or not turns:
        raise ValueError("turns must be a non-empty list of turn objects.")
    scored: list[dict[str, Any]] = []
    for idx, raw in enumerate(turns, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"turns[{idx - 1}] must be an object.")
        role = str(raw.get("role") or raw.get("speaker") or "unknown").strip()
        text = str(raw.get("text") or raw.get("content") or "")
        item = score_turn_sentiment(text, role=role)
        item["turn_index"] = idx
        item["text_preview"] = text.strip()[:80]
        scored.append(item)
    return scored


def _sparkline(scores: list[float]) -> str:
    if not scores:
        return ""
    chars: list[str] = []
    for sc in scores:
        norm = max(0.0, min(1.0, (sc + 1.0) * 0.5))
        idx = min(len(_SPARK_CHARS) - 1, int(round(norm * (len(_SPARK_CHARS) - 1))))
        chars.append(_SPARK_CHARS[idx])
    return "".join(chars)


def analyze_sentiment_arc(turns: list[dict[str, Any]], valley_threshold: float = -0.20) -> dict[str, Any]:
    scored = _normalize_turns(turns)
    scores = [t["score"] for t in scored]
    smoothed = [
        round(sum(scores[max(0, i - 1) : min(len(scores), i + 2)]) / len(scores[max(0, i - 1) : min(len(scores), i + 2)]), 4)
        for i in range(len(scores))
    ]
    for item, sm in zip(scored, smoothed):
        item["smoothed"] = sm

    valleys: list[dict[str, Any]] = []
    start: int | None = None
    for i, sc in enumerate(scores):
        if sc <= valley_threshold and start is None:
            start = i
        elif sc > valley_threshold and start is not None:
            seg = scores[start:i]
            trough_rel = min(range(len(seg)), key=lambda k: seg[k])
            valleys.append({"start_turn": start + 1, "end_turn": i, "length": len(seg), "trough_turn": start + trough_rel + 1, "trough_score": seg[trough_rel]})
            start = None
    if start is not None:
        seg = scores[start:]
        trough_rel = min(range(len(seg)), key=lambda k: seg[k])
        valleys.append({"start_turn": start + 1, "end_turn": len(scores), "length": len(seg), "trough_turn": start + trough_rel + 1, "trough_score": seg[trough_rel]})

    min_idx = min(range(len(scores)), key=lambda i: scores[i])
    max_idx = max(range(len(scores)), key=lambda i: scores[i])
    remaining = len(scores) - 1 - min_idx
    recovery_slope = round((scores[-1] - scores[min_idx]) / remaining, 4) if remaining > 0 else 0.0
    mean = sum(scores) / len(scores)
    volatility = round(math.sqrt(sum((s - mean) ** 2 for s in scores) / len(scores)), 4)

    agent_empathy = [t["empathy"] for t in scored if t["role"].lower() in {"agent", "assistant", "support", "bot"}]
    empathy_pool = agent_empathy if agent_empathy else [t["empathy"] for t in scored]
    avg_empathy = round(sum(empathy_pool) / len(empathy_pool), 4)

    return {
        "turn_count": len(scored),
        "mean_sentiment": round(mean, 4),
        "volatility": volatility,
        "sparkline": _sparkline(scores),
        "trough_turn": min_idx + 1,
        "trough_score": scores[min_idx],
        "peak_turn": max_idx + 1,
        "peak_score": scores[max_idx],
        "recovery_slope": recovery_slope,
        "avg_empathy": avg_empathy,
        "valley_count": len(valleys),
        "valleys": valleys,
        "turns": scored,
    }


def detect_escalation_turns(turns: list[dict[str, Any]], drop_threshold: float = 0.35) -> dict[str, Any]:
    scored = _normalize_turns(turns)
    escalations: list[dict[str, Any]] = []
    for i, cur in enumerate(scored):
        raw_text = str(turns[i].get("text") or turns[i].get("content") or "")
        reasons: list[str] = []
        delta = round(cur["score"] - scored[i - 1]["score"], 4) if i > 0 else 0.0
        if i > 0 and delta <= -abs(drop_threshold):
            reasons.append("sharp_sentiment_drop")
        if _ESCALATION_RE.search(raw_text):
            reasons.append("escalation_phrase")
        if cur["score"] <= -0.65:
            reasons.append("high_negative_intensity")
        if reasons:
            escalations.append(
                {
                    "turn_index": cur["turn_index"],
                    "role": cur["role"],
                    "score": cur["score"],
                    "delta_from_prev": delta,
                    "reasons": reasons,
                    "text_preview": cur["text_preview"],
                }
            )
    risk = "high" if any("escalation_phrase" in e["reasons"] for e in escalations) else ("medium" if escalations else "low")
    return {"escalation_count": len(escalations), "escalation_risk": risk, "escalations": escalations}


def score_closing_satisfaction(turns: list[dict[str, Any]], tail_size: int = 3) -> dict[str, Any]:
    scored = _normalize_turns(turns)
    tail = scored[-max(1, int(tail_size)) :]
    user_tail = [t for t in tail if t["role"].lower() in {"user", "customer", "client"}]
    focus = user_tail if user_tail else tail
    avg_tail = sum(t["score"] for t in focus) / len(focus)
    final_score = scored[-1]["score"]
    tail_empathy = sum(t["empathy"] for t in tail) / len(tail)
    csat = max(0.0, min(100.0, 50.0 + (avg_tail * 35.0) + (final_score * 15.0) + (tail_empathy * 10.0)))
    if csat >= 70.0:
        tier = "satisfied"
    elif csat >= 45.0:
        tier = "neutral"
    else:
        tier = "at_risk"
    return {
        "tail_turns_evaluated": len(tail),
        "avg_tail_sentiment": round(avg_tail, 4),
        "final_turn_sentiment": final_score,
        "closing_empathy": round(tail_empathy, 4),
        "satisfaction_score": round(csat, 1),
        "tier": tier,
    }


def render_sentiment_report(turns: list[dict[str, Any]], output_format: str = "markdown") -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    arc = analyze_sentiment_arc(turns)
    esc = detect_escalation_turns(turns)
    closing = score_closing_satisfaction(turns)
    payload = {"arc": arc, "escalations": esc, "closing": closing}
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        "# Chat Sentiment Arc Report",
        "",
        f"- **Arc Sparkline**: `{arc['sparkline']}`",
        f"- **Mean Sentiment**: {arc['mean_sentiment']} (volatility {arc['volatility']})",
        f"- **Recovery Slope**: {arc['recovery_slope']:+.4f} from turn {arc['trough_turn']} ({arc['trough_score']})",
        f"- **Average Empathy**: {arc['avg_empathy']}",
        f"- **Frustration Valleys**: {arc['valley_count']}",
        f"- **Escalation Risk**: {esc['escalation_risk']} ({esc['escalation_count']} turns)",
        f"- **Closing Satisfaction**: {closing['satisfaction_score']} ({closing['tier']})",
    ]
    if esc["escalations"]:
        lines.extend(["", "## Escalation Turns", ""])
        for item in esc["escalations"]:
            lines.append(f"- Turn {item['turn_index']} ({item['role']}, score {item['score']}): {', '.join(item['reasons'])}")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "score_turn_sentiment":
            res = score_turn_sentiment(params.get("text", ""), params.get("role", ""))
        elif name == "analyze_sentiment_arc":
            res = analyze_sentiment_arc(params.get("turns", []), float(params.get("valley_threshold", -0.20)))
        elif name == "detect_escalation_turns":
            res = detect_escalation_turns(params.get("turns", []), float(params.get("drop_threshold", 0.35)))
        elif name == "score_closing_satisfaction":
            res = score_closing_satisfaction(params.get("turns", []), int(params.get("tail_size", 3)))
        elif name == "render_sentiment_report":
            res = render_sentiment_report(params.get("turns", []), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chat Sentiment Arc CLI")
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
