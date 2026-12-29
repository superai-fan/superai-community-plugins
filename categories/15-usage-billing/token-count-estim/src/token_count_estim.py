"""Token Count Estimator — pure-Python 3.12 stdlib bilingual heuristic tokenizer."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-token-count-estim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_tokens",
        "description": "Estimate token count for bilingual CJK/Latin/code/JSON text with zero downloads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "profile": {
                    "type": "string",
                    "enum": ["balanced", "compact_bpe", "cjk_conservative", "code_strict"],
                    "default": "balanced",
                },
            },
            "required": ["text"],
        },
    },
    {
        "name": "count_message_tokens",
        "description": "Count estimated tokens for a chat message array including role/name/tool-call overhead and optional tool schemas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "tools": {"type": "array", "items": {"type": "object"}},
                "profile": {"type": "string", "default": "balanced"},
                "tokens_per_message": {"type": "integer", "minimum": 0, "default": 4},
                "tokens_per_name": {"type": "integer", "minimum": 0, "default": 1},
                "reply_priming_tokens": {"type": "integer", "minimum": 0, "default": 3},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "check_context_fit",
        "description": "Check whether text or messages plus reserved output tokens fit within target context window limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "messages": {"type": "array", "items": {"type": "object"}},
                "tools": {"type": "array", "items": {"type": "object"}},
                "reserve_output_tokens": {"type": "integer", "minimum": 0, "default": 1024},
                "context_window": {"type": "integer", "minimum": 1, "default": 128000},
                "candidate_windows": {"type": "array", "items": {"type": "integer"}},
                "profile": {"type": "string", "default": "balanced"},
            },
        },
    },
]

_PROFILES: dict[str, dict[str, float]] = {
    "balanced": {"cjk": 1.15, "latin_chars_per_tok": 3.9, "digit_chars_per_tok": 2.6, "punct": 0.72, "ws": 0.25, "emoji": 2.0},
    "compact_bpe": {"cjk": 0.9, "latin_chars_per_tok": 4.2, "digit_chars_per_tok": 3.0, "punct": 0.62, "ws": 0.2, "emoji": 1.8},
    "cjk_conservative": {"cjk": 1.5, "latin_chars_per_tok": 3.7, "digit_chars_per_tok": 2.5, "punct": 0.78, "ws": 0.25, "emoji": 2.5},
    "code_strict": {"cjk": 1.2, "latin_chars_per_tok": 3.4, "digit_chars_per_tok": 2.2, "punct": 0.85, "ws": 0.32, "emoji": 2.0},
}

_CHUNK_RE = re.compile(
    r"[\u4e00-\u9fff\u3400-\u4dbf\u3040-\u30ff\uac00-\ud7af]+"
    r"|[A-Za-z]+"
    r"|\d+"
    r"|\s+"
    r"|[^\w\s]",
    re.UNICODE,
)


def _is_cjk_char(ch: str) -> bool:
    cp = ord(ch)
    return (
        0x4E00 <= cp <= 0x9FFF
        or 0x3400 <= cp <= 0x4DBF
        or 0x3040 <= cp <= 0x30FF
        or 0xAC00 <= cp <= 0xD7AF
    )


def _estimate_core(text: str, profile: str) -> dict[str, Any]:
    if profile not in _PROFILES:
        raise ValueError(f"Unsupported profile {profile!r}; choose from {sorted(_PROFILES)}")
    cfg = _PROFILES[profile]
    if not text:
        return {
            "estimated_tokens": 0,
            "profile": profile,
            "char_count": 0,
            "byte_count_utf8": 0,
            "detected_mode": "empty",
            "breakdown": {"cjk_tokens": 0.0, "latin_tokens": 0.0, "number_tokens": 0.0, "symbol_tokens": 0.0, "whitespace_tokens": 0.0, "emoji_other_tokens": 0.0},
        }

    cjk_tok = latin_tok = num_tok = sym_tok = ws_tok = emoji_tok = 0.0
    cjk_chars = latin_chars = punct_chars = 0

    for match in _CHUNK_RE.finditer(text):
        seg = match.group(0)
        first = seg[0]
        if _is_cjk_char(first):
            cjk_chars += len(seg)
            cjk_tok += len(seg) * cfg["cjk"]
        elif first.isascii() and first.isalpha():
            latin_chars += len(seg)
            if len(seg) <= 4:
                latin_tok += 1.0
            else:
                latin_tok += len(seg) / cfg["latin_chars_per_tok"]
        elif first.isdigit():
            num_tok += max(1.0, math.ceil(len(seg) / cfg["digit_chars_per_tok"]))
        elif first.isspace():
            newlines = seg.count("\n")
            other_ws = len(seg) - newlines
            ws_tok += newlines * 0.5 + (other_ws // 4) * cfg["ws"]
        elif ord(first) > 0xFFFF:
            emoji_tok += len(seg) * cfg["emoji"]
        else:
            punct_chars += len(seg)
            sym_tok += len(seg) * cfg["punct"]

    # Detect dominant text mode for transparency.
    stripped = text.strip()
    is_json_like = False
    if (stripped.startswith("{") and stripped.endswith("}")) or (stripped.startswith("[") and stripped.endswith("]")):
        try:
            json.loads(stripped)
            is_json_like = True
        except json.JSONDecodeError:
            is_json_like = False

    if is_json_like:
        mode = "json"
    elif cjk_chars > latin_chars and cjk_chars > 0:
        mode = "cjk"
    elif punct_chars > 0 and punct_chars / max(1, len(text)) >= 0.12:
        mode = "code"
    else:
        mode = "latin"

    raw_sum = cjk_tok + latin_tok + num_tok + sym_tok + ws_tok + emoji_tok
    total = max(1, int(math.ceil(raw_sum)))
    return {
        "estimated_tokens": total,
        "profile": profile,
        "char_count": len(text),
        "byte_count_utf8": len(text.encode("utf-8")),
        "detected_mode": mode,
        "breakdown": {
            "cjk_tokens": round(cjk_tok, 2),
            "latin_tokens": round(latin_tok, 2),
            "number_tokens": round(num_tok, 2),
            "symbol_tokens": round(sym_tok, 2),
            "whitespace_tokens": round(ws_tok, 2),
            "emoji_other_tokens": round(emoji_tok, 2),
        },
    }


def _count_content_tokens(content: Any, profile: str) -> int:
    if content is None:
        return 0
    if isinstance(content, str):
        return _estimate_core(content, profile)["estimated_tokens"]
    if isinstance(content, list):
        total = 0
        for part in content:
            if isinstance(part, str):
                total += _estimate_core(part, profile)["estimated_tokens"]
            elif isinstance(part, dict):
                if isinstance(part.get("text"), str):
                    total += _estimate_core(part["text"], profile)["estimated_tokens"]
                elif part.get("type") in {"image", "image_url"}:
                    total += 258
                else:
                    total += _estimate_core(json.dumps(part, ensure_ascii=False), profile)["estimated_tokens"]
        return total
    return _estimate_core(json.dumps(content, ensure_ascii=False), profile)["estimated_tokens"]


def _count_message_tokens(args: dict[str, Any]) -> dict[str, Any]:
    messages = args.get("messages")
    if not isinstance(messages, list):
        raise ValueError("'messages' must be a list of message objects")
    profile = str(args.get("profile") or "balanced")
    per_msg = int(args.get("tokens_per_message", 4))
    per_name = int(args.get("tokens_per_name", 1))
    priming = int(args.get("reply_priming_tokens", 3))
    if per_msg < 0 or per_name < 0 or priming < 0:
        raise ValueError("Overhead token parameters must be >= 0")

    content_total = 0
    overhead_total = priming if messages else 0
    per_message_detail = []

    for idx, msg in enumerate(messages):
        if not isinstance(msg, dict):
            raise ValueError(f"Message at index {idx} must be an object")
        role = str(msg.get("role") or "")
        m_content = _count_content_tokens(msg.get("content"), profile)
        m_overhead = per_msg + (_estimate_core(role, profile)["estimated_tokens"] if role else 0)
        if msg.get("name"):
            m_overhead += per_name + _estimate_core(str(msg["name"]), profile)["estimated_tokens"]
        if msg.get("tool_calls"):
            m_content += _estimate_core(json.dumps(msg["tool_calls"], ensure_ascii=False), profile)["estimated_tokens"]
        content_total += m_content
        overhead_total += m_overhead
        per_message_detail.append({"index": idx, "role": role, "content_tokens": m_content, "overhead_tokens": m_overhead})

    tool_schema_tokens = 0
    tools = args.get("tools")
    if isinstance(tools, list) and tools:
        tool_schema_tokens = _estimate_core(json.dumps(tools, ensure_ascii=False), profile)["estimated_tokens"] + len(tools) * 6

    total = content_total + overhead_total + tool_schema_tokens
    return {
        "total_tokens": total,
        "content_tokens": content_total,
        "overhead_tokens": overhead_total,
        "tool_schema_tokens": tool_schema_tokens,
        "message_count": len(messages),
        "profile": profile,
        "messages": per_message_detail,
    }


def _check_context_fit(args: dict[str, Any]) -> dict[str, Any]:
    profile = str(args.get("profile") or "balanced")
    reserve = int(args.get("reserve_output_tokens", 1024))
    window = int(args.get("context_window", 128000))
    if reserve < 0 or window < 1:
        raise ValueError("reserve_output_tokens must be >= 0 and context_window must be >= 1")

    if isinstance(args.get("messages"), list):
        counted = _count_message_tokens(
            {"messages": args["messages"], "tools": args.get("tools"), "profile": profile}
        )
        prompt_tokens = counted["total_tokens"]
        source = "messages"
    elif isinstance(args.get("text"), str):
        prompt_tokens = _estimate_core(args["text"], profile)["estimated_tokens"]
        source = "text"
    else:
        raise ValueError("Provide either 'text' or 'messages'")

    total_required = prompt_tokens + reserve
    headroom = window - total_required
    utilization_pct = round((total_required / window) * 100.0, 2)
    fits = headroom >= 0

    if not fits:
        advice = f"Exceeds context window by {abs(headroom)} tokens; summarize older turns or switch to a larger window."
    elif utilization_pct >= 85.0:
        advice = "Tight fit (>=85% utilization); consider compacting tool outputs or history."
    else:
        advice = "Comfortable fit within the target context window."

    candidates = args.get("candidate_windows") or [8192, 32768, 128000, 200000]
    matrix = [
        {"window": int(w), "fits": total_required <= int(w), "headroom_tokens": int(w) - total_required}
        for w in candidates
        if isinstance(w, int) and w > 0
    ]

    return {
        "source": source,
        "profile": profile,
        "prompt_tokens": prompt_tokens,
        "reserve_output_tokens": reserve,
        "total_required_tokens": total_required,
        "context_window": window,
        "fits": fits,
        "headroom_tokens": headroom,
        "utilization_pct": utilization_pct,
        "recommendation": advice,
        "candidate_windows": matrix,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "estimate_tokens":
            text = args.get("text")
            if not isinstance(text, str):
                raise ValueError("'text' must be a string")
            profile = str(args.get("profile") or "balanced")
            return {"ok": True, "result": _estimate_core(text, profile)}
        if tool_name == "count_message_tokens":
            return {"ok": True, "result": _count_message_tokens(args)}
        if tool_name == "check_context_fit":
            return {"ok": True, "result": _check_context_fit(args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name!r}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Token Count Estimator CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 2
    try:
        parsed = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 2
    res = handle_tool(args.tool, parsed)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
