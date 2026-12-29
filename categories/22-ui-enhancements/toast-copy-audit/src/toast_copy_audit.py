"""Pure-stdlib toast, banner, and inline-alert microcopy auditor and surface advisor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-toast-copy-audit"

_SURFACE_LIMITS = {
    "toast": 90,
    "inline_alert": 120,
    "banner": 180,
}

_UNDO_TRIGGER_WORDS = ("deleted", "removed", "archived", "moved", "cleared", "discarded", "已删除", "已移除", "已归档", "已清空")
_ERROR_WORDS = ("error", "failed", "failure", "unable", "denied", "expired", "失败", "错误", "无法", "过期", "异常")
_SUCCESS_WORDS = ("saved", "created", "updated", "completed", "sent", "published", "成功", "已保存", "已发布", "已完成")
_JARGON_RE = r"\b(?:traceback|stack ?trace|nullpointer|segfault|unhandled exception)\b|空指针|堆栈"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_feedback_message",
        "description": "Audit a toast, banner, or inline-alert message for length, reading time, undo, and tone.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {"type": "string"},
                "surface": {"type": "string", "enum": ["toast", "inline_alert", "banner"], "default": "toast"},
                "severity": {"type": "string", "enum": ["info", "success", "warning", "error"], "default": "info"},
                "duration_ms": {"type": "integer"},
                "has_undo": {"type": "boolean", "default": False},
                "action_label": {"type": "string", "default": ""},
            },
            "required": ["message"],
        },
    },
    {
        "name": "batch_audit_feedback",
        "description": "Audit multiple system feedback messages and compute aggregate health metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "compute_reading_time",
        "description": "Compute EN/CJK reading time and recommended auto-dismiss duration for a message.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {"type": "string"},
                "severity": {"type": "string", "enum": ["info", "success", "warning", "error"], "default": "info"},
            },
            "required": ["message"],
        },
    },
    {
        "name": "suggest_surface_upgrade",
        "description": "Recommend toast, inline_alert, banner, or modal based on length, severity, and actions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {"type": "string"},
                "severity": {"type": "string", "enum": ["info", "success", "warning", "error"], "default": "info"},
                "action_count": {"type": "integer", "minimum": 0, "default": 0},
                "requires_decision": {"type": "boolean", "default": False},
            },
            "required": ["message"],
        },
    },
]


def compute_reading_time(message: str, severity: str = "info") -> dict[str, Any]:
    """Compute reading-speed-aware duration (ms) for EN and CJK feedback text."""
    if not isinstance(message, str) or not message.strip():
        raise ValueError("message must be a non-empty string")
    sev = severity.lower()
    if sev not in {"info", "success", "warning", "error"}:
        raise ValueError(f"Unsupported severity '{severity}'")

    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", message))
    latin_words = len(re.findall(r"[A-Za-z0-9]+", message))
    read_ms = int((latin_words / 3.0 + cjk_chars / 5.0) * 1000)
    floor_ms = {"success": 3000, "info": 3500, "warning": 5000, "error": 7000}[sev]
    rec_ms = max(floor_ms, min(15000, 1200 + read_ms))
    return {
        "latin_words": latin_words,
        "cjk_chars": cjk_chars,
        "reading_ms": read_ms,
        "recommended_ms": rec_ms,
        "persist_recommended": sev == "error",
    }


def _add_issue(issues: list[dict[str, str]], severity: str, rule: str, en: str, zh: str) -> None:
    issues.append({"severity": severity, "rule": rule, "message_en": en, "message_zh": zh})


def audit_feedback_message(
    message: str,
    surface: str = "toast",
    severity: str = "info",
    duration_ms: int | None = None,
    has_undo: bool = False,
    action_label: str = "",
) -> dict[str, Any]:
    """Audit a single toast, banner, or inline-alert copy string."""
    if not isinstance(message, str) or not message.strip():
        raise ValueError("message must be a non-empty string")
    if surface not in _SURFACE_LIMITS:
        raise ValueError(f"Unsupported surface '{surface}'")
    sev = severity.lower()
    if sev not in {"info", "success", "warning", "error"}:
        raise ValueError(f"Unsupported severity '{severity}'")

    text = message.strip()
    low = text.lower()
    issues: list[dict[str, str]] = []
    limit = _SURFACE_LIMITS[surface]
    timing = compute_reading_time(text, severity=sev)

    if len(text) > limit:
        _add_issue(
            issues,
            "warning",
            "message-too-long",
            f"Length {len(text)} exceeds recommended {surface} cap of {limit} characters.",
            f"文案长度 {len(text)} 超过 {surface} 建议上限 {limit} 个字符。",
        )

    if surface == "toast" and duration_ms is not None and duration_ms < timing["recommended_ms"] * 0.75:
        _add_issue(
            issues,
            "warning",
            "duration-too-short",
            f"Toast auto-dismiss {duration_ms}ms is shorter than comfortable reading window ({timing['recommended_ms']}ms).",
            f"自动关闭时长 {duration_ms}ms 低于建议阅读时长（{timing['recommended_ms']}ms）。",
        )

    if any(w in low for w in _UNDO_TRIGGER_WORDS) and not has_undo:
        _add_issue(
            issues,
            "info",
            "missing-undo-action",
            "Mutation notice (archived/deleted/moved) should offer an Undo action.",
            "删除/归档/移动类操作反馈建议提供「撤销」入口。",
        )

    if sev == "success" and any(w in low for w in _ERROR_WORDS):
        _add_issue(
            issues,
            "error",
            "severity-tone-mismatch",
            "Message contains error wording but severity is set to 'success'.",
            "文案含失败/异常字眼，但严重等级设为 'success'。",
        )
    if sev == "error" and any(w in low for w in _SUCCESS_WORDS) and not any(w in low for w in _ERROR_WORDS):
        _add_issue(
            issues,
            "warning",
            "severity-tone-mismatch",
            "Message sounds successful while severity is set to 'error'.",
            "文案表达成功含义，但严重等级设为 'error'。",
        )

    if re.search(_JARGON_RE, low):
        _add_issue(
            issues,
            "warning",
            "raw-jargon",
            "Remove raw internal exception/stack jargon from user-facing feedback.",
            "请移除面向用户的底层异常或堆栈术语。",
        )

    if action_label and len(action_label.strip()) > 20:
        _add_issue(
            issues,
            "info",
            "action-label-long",
            "Keep feedback action button labels concise (<=20 chars).",
            "建议将操作按钮文案控制在 20 个字符以内。",
        )

    penalty = sum(20 if i["severity"] == "error" else (10 if i["severity"] == "warning" else 4) for i in issues)
    return {
        "surface": surface,
        "severity": sev,
        "char_count": len(text),
        "recommended_ms": timing["recommended_ms"],
        "score": max(0, 100 - penalty),
        "healthy": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def batch_audit_feedback(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit a batch of feedback message records."""
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list")
    results: list[dict[str, Any]] = []
    for item in messages:
        results.append(
            audit_feedback_message(
                str(item.get("message", "")),
                surface=str(item.get("surface", "toast")),
                severity=str(item.get("severity", "info")),
                duration_ms=int(item["duration_ms"]) if item.get("duration_ms") is not None else None,
                has_undo=bool(item.get("has_undo", False)),
                action_label=str(item.get("action_label", "")),
            )
        )
    avg_score = round(sum(r["score"] for r in results) / len(results), 1)
    unhealthy = sum(1 for r in results if not r["healthy"])
    return {
        "checked_count": len(results),
        "unhealthy_count": unhealthy,
        "avg_score": avg_score,
        "all_healthy": unhealthy == 0,
        "results": results,
    }


def suggest_surface_upgrade(
    message: str,
    severity: str = "info",
    action_count: int = 0,
    requires_decision: bool = False,
) -> dict[str, Any]:
    """Recommend optimal UI feedback container for a message."""
    if not isinstance(message, str) or not message.strip():
        raise ValueError("message must be a non-empty string")
    length = len(message.strip())
    sev = severity.lower()
    if requires_decision:
        rec = "modal"
        reason = "Blocking decisions require a modal/alertdialog rather than transient feedback."
    elif sev == "error" and (length > 100 or action_count >= 2):
        rec = "banner"
        reason = "Detailed errors with multiple actions should persist in a top banner."
    elif sev == "error" or length > 90:
        rec = "inline_alert"
        reason = "Errors or longer explanations belong in persistent inline alerts."
    elif action_count >= 2:
        rec = "banner"
        reason = "Multiple actions overcrowd transient toasts; use a banner."
    else:
        rec = "toast"
        reason = "Short non-blocking feedback fits cleanly inside a polite toast."
    return {
        "char_count": length,
        "severity": sev,
        "recommended_surface": rec,
        "reason": reason,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-toast-copy-audit."""
    args = arguments or {}
    if name == "audit_feedback_message":
        if "message" not in args:
            raise ValueError("Missing required argument: message")
        return audit_feedback_message(
            str(args["message"]),
            surface=str(args.get("surface", "toast")),
            severity=str(args.get("severity", "info")),
            duration_ms=int(args["duration_ms"]) if args.get("duration_ms") is not None else None,
            has_undo=bool(args.get("has_undo", False)),
            action_label=str(args.get("action_label", "")),
        )
    if name == "batch_audit_feedback":
        if "messages" not in args:
            raise ValueError("Missing required argument: messages")
        return batch_audit_feedback(args["messages"])
    if name == "compute_reading_time":
        if "message" not in args:
            raise ValueError("Missing required argument: message")
        return compute_reading_time(str(args["message"]), severity=str(args.get("severity", "info")))
    if name == "suggest_surface_upgrade":
        if "message" not in args:
            raise ValueError("Missing required argument: message")
        return suggest_surface_upgrade(
            str(args["message"]),
            severity=str(args.get("severity", "info")),
            action_count=int(args.get("action_count", 0)),
            requires_decision=bool(args.get("requires_decision", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="System Feedback, Toast & Banner Copy QA")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
