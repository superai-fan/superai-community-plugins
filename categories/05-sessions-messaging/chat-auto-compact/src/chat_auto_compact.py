"""Long-conversation sliding-window and extractive key-point compactor."""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-chat-auto-compact"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compact_conversation",
        "description": "Compact a multi-turn conversation under a token budget while preserving system prompts, recent turns, decisions, and entities.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {
                    "type": "array",
                    "description": "Conversation messages with role and content fields.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "role": {"type": "string"},
                            "content": {"type": "string"},
                            "pinned": {"type": "boolean"},
                        },
                        "required": ["role", "content"],
                    },
                },
                "max_tokens": {"type": "integer", "minimum": 16, "default": 512},
                "keep_last": {"type": "integer", "minimum": 0, "default": 4},
                "max_key_points": {"type": "integer", "minimum": 1, "default": 8},
                "preserve_system": {"type": "boolean", "default": True},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "extract_key_points",
        "description": "Extract ranked decisions, action items, and entities from conversation messages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer", "minimum": 1, "default": 8},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "estimate_tokens",
        "description": "Estimate token count for text or a list of chat messages (bilingual CJK + Latin).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "messages": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
]

_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]")
_WORD_RE = re.compile(r"[A-Za-z0-9_./:-]+")
_SENT_SPLIT_RE = re.compile(r"(?<=[。！？；])\s*|(?<=[!?;.])\s+|\n+")
_ENTITY_RES = [
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(r"\bv?\d+\.\d+(?:\.\d+)?\b"),
    re.compile(r"`[^`]{2,48}`"),
    re.compile(r"https?://[^\s)\]>]+"),
    re.compile(r"\b[A-Z][A-Z0-9_]{2,}\b"),
]
_DECISION_CUES = (
    "decided", "decision", "agreed", "confirm", "confirmed", "approved",
    "finalized", "selected", "chosen", "must", "will use", "switch to",
    "决定", "确认", "同意", "批准", "定下", "最终", "采用", "切换为", "必须",
)
_ACTION_CUES = (
    "todo", "action", "next step", "follow up", "deadline", "deliver",
    "assign", "fix", "implement", "ship", "待办", "下一步", "截止", "跟进",
    "修复", "实现", "负责", "交付", "安排",
)
_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "have", "will",
    "are", "was", "were", "your", "our", "you", "not", "but", "can", "about",
    "的", "了", "是", "在", "和", "我", "你", "他", "我们", "你们", "就", "都",
}


def estimate_text_tokens(text: str) -> int:
    """Estimate token count for mixed CJK and Latin text."""
    if not text:
        return 0
    cjk_count = len(_CJK_RE.findall(text))
    non_cjk = _CJK_RE.sub(" ", text)
    words = _WORD_RE.findall(non_cjk)
    latin_tokens = 0.0
    for w in words:
        latin_tokens += max(1.0, len(w) / 4.0)
    punct = max(0, len(re.sub(r"\s+", "", non_cjk)) - sum(len(w) for w in words))
    return max(1, math.ceil(cjk_count * 1.15 + latin_tokens + punct * 0.35))


def estimate_message_tokens(msg: dict[str, Any]) -> int:
    role_overhead = 4
    return role_overhead + estimate_text_tokens(str(msg.get("role", ""))) + estimate_text_tokens(str(msg.get("content", "")))


def _extract_entities(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for pattern in _ENTITY_RES:
        for match in pattern.findall(text):
            item = match.strip("` ")
            if item and item not in seen:
                seen.add(item)
                found.append(item)
    return found


def _tokenize_salience(text: str) -> list[str]:
    low = text.lower()
    tokens = [w for w in _WORD_RE.findall(low) if len(w) >= 2 and w not in _STOPWORDS]
    cjk = _CJK_RE.findall(low)
    bigrams = [cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1)]
    return tokens + bigrams


def _validate_messages(messages: Any) -> list[dict[str, Any]]:
    if not isinstance(messages, list):
        raise ValueError("'messages' must be a list of objects")
    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(messages):
        if not isinstance(item, dict):
            raise ValueError(f"Message at index {idx} must be an object")
        role = str(item.get("role", "")).strip().lower()
        content = str(item.get("content", ""))
        if not role:
            raise ValueError(f"Message at index {idx} missing non-empty 'role'")
        entry = dict(item)
        entry["role"] = role
        entry["content"] = content
        normalized.append(entry)
    return normalized


def _score_sentences(messages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str], list[str], list[str]]:
    all_text = "\n".join(m["content"] for m in messages)
    tf = Counter(_tokenize_salience(all_text))
    max_tf = max(tf.values(), default=1)

    candidates: list[dict[str, Any]] = []
    decisions: list[str] = []
    actions: list[str] = []
    entities_all: list[str] = []
    seen_ents: set[str] = set()
    seen_sents: set[str] = set()

    for idx, msg in enumerate(messages):
        role = msg["role"]
        parts = [p.strip() for p in _SENT_SPLIT_RE.split(msg["content"]) if p.strip()]
        for part in parts:
            norm = re.sub(r"\s+", " ", part).strip()
            if len(norm) < 4 or norm.lower() in seen_sents:
                continue
            seen_sents.add(norm.lower())
            low = norm.lower()

            ents = _extract_entities(norm)
            for e in ents:
                if e not in seen_ents:
                    seen_ents.add(e)
                    entities_all.append(e)

            is_decision = any(cue in low for cue in _DECISION_CUES)
            is_action = any(cue in low for cue in _ACTION_CUES)
            toks = _tokenize_salience(norm)
            salience = (sum(tf[t] / max_tf for t in toks) / max(1, len(toks))) if toks else 0.0

            score = salience * 2.0
            if is_decision:
                score += 3.0
                decisions.append(norm)
            if is_action:
                score += 2.5
                actions.append(norm)
            score += min(2.0, len(ents) * 0.6)
            if role == "user":
                score += 0.35
            if msg.get("pinned"):
                score += 4.0

            candidates.append({
                "index": idx,
                "role": role,
                "text": norm,
                "score": round(score, 3),
                "kind": "decision" if is_decision else ("action" if is_action else "fact"),
                "entities": ents,
            })

    candidates.sort(key=lambda c: (-c["score"], c["index"]))
    return candidates, decisions, actions, entities_all


def _compact_conversation(args: dict[str, Any]) -> dict[str, Any]:
    messages = _validate_messages(args.get("messages"))
    max_tokens = int(args.get("max_tokens", 512))
    keep_last = int(args.get("keep_last", 4))
    max_key_points = int(args.get("max_key_points", 8))
    preserve_system = bool(args.get("preserve_system", True))

    if max_tokens < 16:
        raise ValueError("'max_tokens' must be >= 16")
    if keep_last < 0:
        raise ValueError("'keep_last' must be >= 0")

    original_tokens = sum(estimate_message_tokens(m) for m in messages)
    if original_tokens <= max_tokens:
        return {
            "compacted": False,
            "messages": messages,
            "summary": "",
            "key_points": [],
            "entities": _extract_entities("\n".join(m["content"] for m in messages)),
            "original_tokens": original_tokens,
            "compacted_tokens": original_tokens,
            "saved_tokens": 0,
            "savings_ratio": 0.0,
            "dropped_count": 0,
        }

    system_msgs = [m for m in messages if preserve_system and m["role"] == "system"]
    non_system = [m for m in messages if not (preserve_system and m["role"] == "system")]

    if keep_last > 0:
        tail = non_system[-keep_last:]
        older = non_system[:-keep_last]
    else:
        tail = []
        older = non_system

    pinned_older = [m for m in older if m.get("pinned")]
    compactable = [m for m in older if not m.get("pinned")]

    fixed_tokens = sum(estimate_message_tokens(m) for m in system_msgs) + sum(estimate_message_tokens(m) for m in pinned_older)
    kept_tail: list[dict[str, Any]] = []
    tail_tokens = 0
    for msg in reversed(tail):
        t = estimate_message_tokens(msg)
        if fixed_tokens + tail_tokens + t <= max_tokens or not kept_tail:
            kept_tail.append(msg)
            tail_tokens += t
        else:
            compactable.append(msg)
    kept_tail.reverse()

    remaining_budget = max(0, max_tokens - fixed_tokens - tail_tokens)
    candidates, decisions, actions, entities = _score_sentences(compactable)

    selected: list[dict[str, Any]] = []
    summary_lines: list[str] = []
    used_summary_tokens = 0
    header = "[Compacted context summary]"
    header_tokens = estimate_text_tokens(header) + 6

    for cand in candidates[: max_key_points * 2]:
        if len(selected) >= max_key_points:
            break
        line = f"- [{cand['kind']}/{cand['role']}] {cand['text']}"
        lt = estimate_text_tokens(line)
        if used_summary_tokens + header_tokens + lt <= remaining_budget:
            selected.append(cand)
            summary_lines.append(line)
            used_summary_tokens += lt

    if entities and remaining_budget >= header_tokens + used_summary_tokens + 10:
        ent_line = f"- [entities] {', '.join(entities[:12])}"
        et = estimate_text_tokens(ent_line)
        if used_summary_tokens + header_tokens + et <= remaining_budget:
            summary_lines.append(ent_line)

    selected.sort(key=lambda c: c["index"])
    summary_text = (header + "\n" + "\n".join(summary_lines)) if summary_lines else ""

    result_messages: list[dict[str, Any]] = list(system_msgs)
    if summary_text:
        result_messages.append({"role": "system", "content": summary_text, "compacted_summary": True})
    result_messages.extend(pinned_older)
    result_messages.extend(kept_tail)

    compacted_tokens = sum(estimate_message_tokens(m) for m in result_messages)
    saved = max(0, original_tokens - compacted_tokens)
    return {
        "compacted": True,
        "messages": result_messages,
        "summary": summary_text,
        "key_points": selected,
        "decisions_preserved": decisions[:max_key_points],
        "actions_preserved": actions[:max_key_points],
        "entities": entities[:20],
        "original_tokens": original_tokens,
        "compacted_tokens": compacted_tokens,
        "saved_tokens": saved,
        "savings_ratio": round(saved / max(1, original_tokens), 4),
        "dropped_count": len(compactable),
    }


def _extract_key_points(args: dict[str, Any]) -> dict[str, Any]:
    messages = _validate_messages(args.get("messages"))
    top_k = max(1, int(args.get("top_k", 8)))
    candidates, decisions, actions, entities = _score_sentences(messages)
    return {
        "key_points": candidates[:top_k],
        "decisions": decisions[:top_k],
        "actions": actions[:top_k],
        "entities": entities[:25],
        "total_messages": len(messages),
    }


def _estimate_tokens_tool(args: dict[str, Any]) -> dict[str, Any]:
    if "messages" in args and args["messages"] is not None:
        msgs = _validate_messages(args["messages"])
        per_msg = [estimate_message_tokens(m) for m in msgs]
        return {
            "total_tokens": sum(per_msg),
            "message_tokens": per_msg,
            "message_count": len(msgs),
        }
    text = str(args.get("text", ""))
    return {
        "total_tokens": estimate_text_tokens(text),
        "char_count": len(text),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a standardized result envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "compact_conversation":
            return {"ok": True, "result": _compact_conversation(args)}
        if tool_name == "extract_key_points":
            return {"ok": True, "result": _extract_key_points(args)}
        if tool_name == "estimate_tokens":
            return {"ok": True, "result": _estimate_tokens_tool(args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chat Auto Compact MCP CLI")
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
