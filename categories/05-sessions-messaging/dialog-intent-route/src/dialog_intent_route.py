"""Bilingual multi-turn intent & slot classifier with confidence scoring and plugin routing."""

from __future__ import annotations

import argparse
import json
import math
import re
from typing import Any

PLUGIN_ID = "superai-dialog-intent-route"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_intent",
        "description": "Classify bilingual (CN/EN) text into ranked intents with confidence scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "top_k": {"type": "integer", "minimum": 1, "default": 3},
                "custom_routes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["text"],
        },
    },
    {
        "name": "extract_slots",
        "description": "Extract structured bilingual slots such as format, date, token budget, tags, and URLs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "route_conversation",
        "description": "Analyze a multi-turn conversation and return target plugin routing with slots and confidence.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "min_confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.35},
                "custom_routes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["messages"],
        },
    },
]

_DEFAULT_INTENTS: list[dict[str, Any]] = [
    {
        "intent": "compact_chat",
        "target_plugin": "superai-chat-auto-compact",
        "target_category": "会话与消息",
        "keywords": [
            ("compact", 2.2), ("summarize", 1.8), ("summary", 1.5), ("shorten", 1.6),
            ("token budget", 2.5), ("context window", 2.0), ("trim", 1.4),
            ("压缩", 2.4), ("总结", 1.8), ("摘要", 1.7), ("精简", 1.7), ("太长", 1.5), ("上下文裁剪", 2.5),
        ],
    },
    {
        "intent": "search_chats",
        "target_plugin": "superai-cross-chat-search",
        "target_category": "会话与消息",
        "keywords": [
            ("search", 2.0), ("find", 1.3), ("lookup", 1.6), ("bm25", 2.4), ("previous chat", 2.2),
            ("transcript", 1.2), ("keyword", 1.4),
            ("搜索", 2.2), ("查找", 1.8), ("检索", 2.3), ("历史对话", 2.0), ("哪次聊过", 2.2), ("关键词", 1.5),
        ],
    },
    {
        "intent": "export_chat",
        "target_plugin": "superai-chat-export-studio",
        "target_category": "会话与消息",
        "keywords": [
            ("export", 2.4), ("download", 1.3), ("markdown", 1.7), ("html", 1.5), ("csv", 1.7),
            ("archive", 1.4), ("printable", 1.8),
            ("导出", 2.5), ("归档", 1.8), ("打印版", 2.0), ("转成表格", 2.0), ("保存为", 1.5),
        ],
    },
    {
        "intent": "branch_rewind",
        "target_plugin": "superai-chat-branch-rewind",
        "target_category": "会话与消息",
        "keywords": [
            ("branch", 2.3), ("rewind", 2.5), ("rollback", 2.1), ("checkpoint", 2.4), ("diff", 1.7),
            ("undo", 1.6), ("fork", 1.8),
            ("分支", 2.3), ("回溯", 2.5), ("回退", 2.2), ("检查点", 2.4), ("快照", 1.9), ("对比差异", 1.8),
        ],
    },
    {
        "intent": "dedup_merge",
        "target_plugin": "superai-message-dedup-merge",
        "target_category": "会话与消息",
        "keywords": [
            ("dedup", 2.5), ("deduplicate", 2.5), ("duplicate", 2.0), ("merge", 2.1),
            ("simhash", 2.4), ("multi-channel", 2.0), ("combine threads", 2.2),
            ("去重", 2.5), ("重复", 2.0), ("合并", 2.1), ("多渠道", 2.0), ("整合消息", 2.2),
        ],
    },
    {
        "intent": "security_audit",
        "target_plugin": "superai-zero-trust-scanner",
        "target_category": "安全与权限",
        "keywords": [
            ("security", 1.9), ("audit", 1.9), ("vulnerability", 2.2), ("redact", 2.0), ("pii", 2.1),
            ("permission", 1.6), ("rbac", 2.1),
            ("安全", 1.9), ("审计", 2.0), ("漏洞", 2.2), ("脱敏", 2.1), ("权限", 1.7), ("隐私", 1.8),
        ],
    },
    {
        "intent": "memory_store",
        "target_plugin": "superai-memory-core",
        "target_category": "记忆",
        "keywords": [
            ("remember", 2.1), ("memory", 2.2), ("recall", 2.0), ("forget", 1.9), ("note down", 1.7),
            ("记住", 2.3), ("记忆", 2.2), ("回忆", 2.0), ("忘掉", 1.9), ("长期保存", 1.8),
        ],
    },
    {
        "intent": "workflow_automate",
        "target_plugin": "superai-workflow-engine",
        "target_category": "工作流与自动化",
        "keywords": [
            ("workflow", 2.2), ("automate", 2.1), ("schedule", 1.8), ("pipeline", 1.9), ("trigger", 1.7),
            ("工作流", 2.3), ("自动化", 2.2), ("定时", 1.9), ("流水线", 1.9), ("触发", 1.7),
        ],
    },
]

_FORMAT_RE = re.compile(r"\b(markdown|md|html|csv|json|txt)\b", re.IGNORECASE)
_DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_TOKEN_BUDGET_RE = re.compile(r"(?:max(?:_|\s+)?tokens?|budget|预算|不超过)\s*[:=]?\s*(\d{2,6})", re.IGNORECASE)
_TAG_RE = re.compile(r"#([A-Za-z0-9_\u3400-\u4dbf\u4e00-\u9fff-]{1,30})")
_QUOTED_RE = re.compile(r'["“「]([^"”」]{1,60})["”」]')
_URL_RE = re.compile(r"https?://[^\s)\]>]+")
_FOLLOWUP_RE = re.compile(r"^(yes|ok|okay|sure|please|do it|go ahead|好的|可以|继续|按这个|改成|换成)\b", re.IGNORECASE)
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")


def _detect_language(text: str) -> str:
    has_cjk = bool(_CJK_RE.search(text))
    has_latin = bool(re.search(r"[A-Za-z]", text))
    if has_cjk and has_latin:
        return "bilingual"
    if has_cjk:
        return "zh"
    return "en"


def _build_routes(custom_routes: Any) -> list[dict[str, Any]]:
    routes = list(_DEFAULT_INTENTS)
    if isinstance(custom_routes, list):
        for item in custom_routes:
            if not isinstance(item, dict) or not item.get("intent"):
                continue
            kws = []
            for kw in item.get("keywords", []):
                if isinstance(kw, str):
                    kws.append((kw.lower(), 2.0))
                elif isinstance(kw, list) and len(kw) == 2:
                    kws.append((str(kw[0]).lower(), float(kw[1])))
            routes.append({
                "intent": str(item["intent"]),
                "target_plugin": str(item.get("target_plugin", "")),
                "target_category": str(item.get("target_category", "会话与消息")),
                "keywords": kws,
            })
    return routes


def _score_text(text: str, routes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    low = text.lower()
    raw_scores: list[tuple[dict[str, Any], float, list[str]]] = []
    for route in routes:
        total = 0.0
        matched: list[str] = []
        for phrase, weight in route["keywords"]:
            if phrase in low:
                total += weight
                matched.append(phrase)
        if total > 0.0:
            raw_scores.append((route, total, matched))

    if not raw_scores:
        return [{
            "intent": "general_chat",
            "target_plugin": "superai-core",
            "target_category": "会话与消息",
            "confidence": 0.25,
            "score": 0.0,
            "matched_keywords": [],
        }]

    # Softmax-like normalization blended with absolute signal strength.
    max_s = max(s for _, s, _ in raw_scores)
    exp_sum = sum(math.exp((s - max_s) * 1.1) for _, s, _ in raw_scores)
    strength = min(1.0, max_s / 3.2)

    ranked: list[dict[str, Any]] = []
    for route, score, matched in raw_scores:
        prob = math.exp((score - max_s) * 1.1) / exp_sum
        conf = round(min(0.99, prob * (0.45 + 0.55 * strength)), 4)
        ranked.append({
            "intent": route["intent"],
            "target_plugin": route["target_plugin"],
            "target_category": route["target_category"],
            "confidence": conf,
            "score": round(score, 3),
            "matched_keywords": matched,
        })
    ranked.sort(key=lambda r: (-r["score"], -r["confidence"], r["intent"]))
    return ranked


def extract_slots_from_text(text: str) -> dict[str, Any]:
    """Extract common structured slots from bilingual text."""
    slots: dict[str, Any] = {"language": _detect_language(text)}
    formats = [m.lower().replace("md", "markdown") for m in _FORMAT_RE.findall(text)]
    if formats:
        slots["format"] = list(dict.fromkeys(formats))[0]
        slots["formats"] = list(dict.fromkeys(formats))
    dates = _DATE_RE.findall(text)
    if dates:
        slots["dates"] = list(dict.fromkeys(dates))
    budget_match = _TOKEN_BUDGET_RE.search(text)
    if budget_match:
        slots["max_tokens"] = int(budget_match.group(1))
    tags = _TAG_RE.findall(text)
    if tags:
        slots["tags"] = list(dict.fromkeys(tags))
    quoted = _QUOTED_RE.findall(text)
    if quoted:
        slots["quoted_terms"] = list(dict.fromkeys(quoted))
    urls = _URL_RE.findall(text)
    if urls:
        slots["urls"] = list(dict.fromkeys(urls))
    return slots


def _classify_intent(args: dict[str, Any]) -> dict[str, Any]:
    text = str(args.get("text", "")).strip()
    if not text:
        raise ValueError("'text' must be a non-empty string")
    top_k = max(1, int(args.get("top_k", 3)))
    routes = _build_routes(args.get("custom_routes"))
    ranked = _score_text(text, routes)
    return {
        "text": text,
        "language": _detect_language(text),
        "top_intent": ranked[0],
        "candidates": ranked[:top_k],
    }


def _extract_slots(args: dict[str, Any]) -> dict[str, Any]:
    text = str(args.get("text", "")).strip()
    if not text:
        raise ValueError("'text' must be a non-empty string")
    return {"text": text, "slots": extract_slots_from_text(text)}


def _route_conversation(args: dict[str, Any]) -> dict[str, Any]:
    messages = args.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ValueError("'messages' must be a non-empty list of objects")
    min_conf = float(args.get("min_confidence", 0.35))
    routes = _build_routes(args.get("custom_routes"))

    user_turns = [
        str(m.get("content", "")).strip()
        for m in messages
        if isinstance(m, dict) and str(m.get("role", "")).strip().lower() == "user" and str(m.get("content", "")).strip()
    ]
    if not user_turns:
        raise ValueError("Conversation must contain at least one non-empty user message")

    latest = user_turns[-1]
    latest_ranked = _score_text(latest, routes)
    top = latest_ranked[0]
    context_inherited = False

    if top["intent"] == "general_chat" and len(user_turns) > 1:
        if len(latest) <= 48 or _FOLLOWUP_RE.match(latest):
            for prev in reversed(user_turns[:-1]):
                prev_ranked = _score_text(prev, routes)
                if prev_ranked[0]["intent"] != "general_chat":
                    top = dict(prev_ranked[0])
                    top["confidence"] = round(top["confidence"] * 0.85, 4)
                    latest_ranked = [top] + [c for c in prev_ranked[1:]]
                    context_inherited = True
                    break

    merged_slots: dict[str, Any] = {}
    for turn in user_turns:
        extracted = extract_slots_from_text(turn)
        for k, v in extracted.items():
            if k == "language":
                continue
            merged_slots[k] = v
    merged_slots["language"] = _detect_language(latest)

    needs_clarification = top["confidence"] < min_conf or top["intent"] == "general_chat"
    return {
        "intent": top["intent"],
        "target_plugin": top["target_plugin"],
        "target_category": top["target_category"],
        "confidence": top["confidence"],
        "needs_clarification": needs_clarification,
        "context_inherited": context_inherited,
        "slots": merged_slots,
        "candidates": latest_ranked[:3],
        "turn_count": len(user_turns),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a standardized result envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "classify_intent":
            return {"ok": True, "result": _classify_intent(args)}
        if tool_name == "extract_slots":
            return {"ok": True, "result": _extract_slots(args)}
        if tool_name == "route_conversation":
            return {"ok": True, "result": _route_conversation(args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dialog Intent Route MCP CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tool schemas")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 2
    res = handle_tool(parsed.tool, arguments)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
