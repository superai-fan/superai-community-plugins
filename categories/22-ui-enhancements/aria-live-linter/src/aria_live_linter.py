"""Pure-stdlib ARIA live-region extractor, auditor, and accessible snippet generator."""

from __future__ import annotations

import argparse
import html
from html.parser import HTMLParser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-aria-live-linter"

_IMPLICIT_LIVE: dict[str, tuple[str, str]] = {
    "alert": ("assertive", "true"),
    "status": ("polite", "true"),
    "log": ("polite", "false"),
    "marquee": ("off", "false"),
    "timer": ("off", "false"),
}

_VALID_LIVE = {"polite", "assertive", "off"}
_VALID_ATOMIC = {"true", "false"}
_VALID_RELEVANT = {"additions", "removals", "text", "all"}

_SCENARIOS: dict[str, dict[str, str]] = {
    "validation_error": {
        "role": "alert",
        "aria_live": "assertive",
        "aria_atomic": "true",
        "aria_relevant": "additions text",
        "note_en": "Announce blocking form errors immediately as complete sentences.",
        "note_zh": "表单校验错误应立即完整播报。",
    },
    "toast_success": {
        "role": "status",
        "aria_live": "polite",
        "aria_atomic": "true",
        "aria_relevant": "additions text",
        "note_en": "Politely announce non-blocking confirmation without interrupting reading.",
        "note_zh": "非阻塞操作成功提示应礼貌播报，避免打断当前阅读。",
    },
    "chat_message": {
        "role": "log",
        "aria_live": "polite",
        "aria_atomic": "false",
        "aria_relevant": "additions",
        "note_en": "Announce only newly appended chat messages to avoid re-reading history.",
        "note_zh": "聊天消息区仅播报新增内容，避免重复朗读历史记录。",
    },
    "loading_status": {
        "role": "status",
        "aria_live": "polite",
        "aria_atomic": "true",
        "aria_relevant": "additions text",
        "note_en": "Pair with aria-busy='true' on the updating panel while loading.",
        "note_zh": "加载中状态建议配合更新区域的 aria-busy='true' 使用。",
    },
    "countdown_timer": {
        "role": "timer",
        "aria_live": "off",
        "aria_atomic": "true",
        "aria_relevant": "text",
        "note_en": "Keep frequent tick updates silent by default; announce only key milestones.",
        "note_zh": "高频倒计时默认保持静音，仅在关键节点主动播报。",
    },
    "critical_failure": {
        "role": "alert",
        "aria_live": "assertive",
        "aria_atomic": "true",
        "aria_relevant": "additions text",
        "note_en": "Use sparingly for critical outages or unsaved-data loss warnings.",
        "note_zh": "仅在严重故障或数据丢失风险时使用 assertive 强播报。",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_live_regions",
        "description": "Discover explicit and implicit ARIA live regions from HTML markup.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_live_regions",
        "description": "Audit HTML live regions for invalid attributes, assertive overload, and role conflicts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "max_assertive": {"type": "integer", "minimum": 0, "default": 1},
            },
            "required": ["html"],
        },
    },
    {
        "name": "recommend_live_region_attrs",
        "description": "Recommend exact role, aria-live, aria-atomic, and aria-relevant attributes for a scenario.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario": {"type": "string", "enum": list(_SCENARIOS.keys())},
            },
            "required": ["scenario"],
        },
    },
    {
        "name": "render_live_region_snippet",
        "description": "Render a copy-ready accessible HTML live-region snippet for a scenario.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario": {"type": "string", "enum": list(_SCENARIOS.keys())},
                "element_id": {"type": "string", "default": "live-region"},
                "initial_text": {"type": "string", "default": ""},
            },
            "required": ["scenario"],
        },
    },
]


class _LiveParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.regions: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        amap = {k.lower(): ("" if v is None else v) for k, v in attrs}
        role = amap.get("role", "").lower().strip()
        if role in _IMPLICIT_LIVE or "aria-live" in amap:
            imp_live, imp_atomic = _IMPLICIT_LIVE.get(role, ("off", "false"))
            explicit_live = amap.get("aria-live", "").lower().strip() or None
            explicit_atomic = amap.get("aria-atomic", "").lower().strip() or None
            relevant = amap.get("aria-relevant", "").lower().strip() or None
            self.regions.append(
                {
                    "tag": tag.lower(),
                    "id": amap.get("id", ""),
                    "role": role or None,
                    "explicit_live": explicit_live,
                    "effective_live": explicit_live or imp_live,
                    "explicit_atomic": explicit_atomic,
                    "effective_atomic": explicit_atomic or imp_atomic,
                    "aria_relevant": relevant,
                    "aria_hidden": amap.get("aria-hidden", "").lower() == "true",
                }
            )


def extract_live_regions(markup: str) -> dict[str, Any]:
    """Discover all explicit and implicit live regions in HTML markup."""
    if not isinstance(markup, str) or not markup.strip():
        raise ValueError("html must be a non-empty string")
    parser = _LiveParser()
    parser.feed(markup)
    return {
        "region_count": len(parser.regions),
        "assertive_count": sum(1 for r in parser.regions if r["effective_live"] == "assertive"),
        "polite_count": sum(1 for r in parser.regions if r["effective_live"] == "polite"),
        "regions": parser.regions,
    }


def _add_issue(issues: list[dict[str, str]], severity: str, rule: str, target: str, en: str, zh: str) -> None:
    issues.append({"severity": severity, "rule": rule, "target": target, "message_en": en, "message_zh": zh})


def audit_live_regions(markup: str, max_assertive: int = 1) -> dict[str, Any]:
    """Audit live regions for invalid attributes, assertive overload, and role conflicts."""
    extracted = extract_live_regions(markup)
    issues: list[dict[str, str]] = []
    regions = extracted["regions"]

    for idx, reg in enumerate(regions, start=1):
        target = reg["id"] or reg["role"] or f"region[{idx}]"
        el = reg["explicit_live"]
        ea = reg["explicit_atomic"]
        rel = reg["aria_relevant"]

        if el is not None and el not in _VALID_LIVE:
            _add_issue(issues, "error", "invalid-aria-live", target, f"Invalid aria-live='{el}'.", f"无效的 aria-live='{el}'。")
        if ea is not None and ea not in _VALID_ATOMIC:
            _add_issue(issues, "error", "invalid-aria-atomic", target, f"Invalid aria-atomic='{ea}'.", f"无效的 aria-atomic='{ea}'。")
        if rel is not None:
            tokens = rel.split()
            bad = [t for t in tokens if t not in _VALID_RELEVANT]
            if bad:
                _add_issue(issues, "error", "invalid-aria-relevant", target, f"Invalid aria-relevant token(s): {', '.join(bad)}.", f"无效的 aria-relevant 取值：{', '.join(bad)}。")
            if "all" in tokens and len(tokens) > 1:
                _add_issue(issues, "warning", "redundant-aria-relevant", target, "When aria-relevant includes 'all', omit redundant tokens.", "包含 'all' 时无需同时指定其他 aria-relevant 词。")
        if reg["aria_hidden"]:
            _add_issue(issues, "error", "aria-hidden-live-region", target, "Live region is marked aria-hidden='true', silencing announcements.", "动态区域被标记为 aria-hidden='true'，将导致读屏完全静默。")
        if reg["role"] == "alert" and el == "polite":
            _add_issue(issues, "warning", "alert-polite-conflict", target, "role='alert' implies assertive; pairing with aria-live='polite' weakens urgency.", "role='alert' 语义为紧急告警，与 aria-live='polite' 存在冲突。")
        if reg["role"] == "status" and el == "off":
            _add_issue(issues, "warning", "status-off-conflict", target, "role='status' with aria-live='off' disables status announcements.", "role='status' 搭配 aria-live='off' 会禁用状态播报。")
        if reg["role"] == "log" and ea == "true":
            _add_issue(issues, "warning", "log-atomic-chatter", target, "role='log' with aria-atomic='true' re-reads entire history on every update.", "role='log' 设置 aria-atomic='true' 会在每次更新时重读全部历史。")

    if extracted["assertive_count"] > max_assertive:
        _add_issue(
            issues,
            "warning",
            "assertive-overload",
            "document",
            f"Found {extracted['assertive_count']} assertive live regions (recommended max {max_assertive}).",
            f"检测到 {extracted['assertive_count']} 个 assertive 强打断区域（建议不超过 {max_assertive} 个）。",
        )

    penalty = sum(20 if i["severity"] == "error" else 10 for i in issues)
    return {
        "region_count": extracted["region_count"],
        "assertive_count": extracted["assertive_count"],
        "polite_count": extracted["polite_count"],
        "score": max(0, 100 - penalty),
        "passed": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def recommend_live_region_attrs(scenario: str) -> dict[str, Any]:
    """Return recommended ARIA live-region attributes for a UI update scenario."""
    key = scenario.strip().lower()
    if key not in _SCENARIOS:
        raise ValueError(f"Unsupported scenario '{scenario}'. Expected one of: {', '.join(_SCENARIOS.keys())}")
    spec = _SCENARIOS[key]
    return {
        "scenario": key,
        "attributes": {
            "role": spec["role"],
            "aria-live": spec["aria_live"],
            "aria-atomic": spec["aria_atomic"],
            "aria-relevant": spec["aria_relevant"],
        },
        "note_en": spec["note_en"],
        "note_zh": spec["note_zh"],
    }


def render_live_region_snippet(
    scenario: str,
    element_id: str = "live-region",
    initial_text: str = "",
) -> dict[str, Any]:
    """Render copy-ready accessible live-region HTML markup."""
    rec = recommend_live_region_attrs(scenario)
    attrs = rec["attributes"]
    safe_id = "".join(ch for ch in element_id if ch.isalnum() or ch in "-_") or "live-region"
    safe_txt = html.escape(initial_text)
    markup = (
        f'<div id="{safe_id}" role="{attrs["role"]}" aria-live="{attrs["aria-live"]}" '
        f'aria-atomic="{attrs["aria-atomic"]}" aria-relevant="{attrs["aria-relevant"]}">'
        f"{safe_txt}</div>"
    )
    return {
        "scenario": rec["scenario"],
        "element_id": safe_id,
        "html": markup,
        "note_en": rec["note_en"],
        "note_zh": rec["note_zh"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-aria-live-linter."""
    args = arguments or {}
    if name == "extract_live_regions":
        if "html" not in args:
            raise ValueError("Missing required argument: html")
        return extract_live_regions(str(args["html"]))
    if name == "audit_live_regions":
        if "html" not in args:
            raise ValueError("Missing required argument: html")
        return audit_live_regions(str(args["html"]), max_assertive=int(args.get("max_assertive", 1)))
    if name == "recommend_live_region_attrs":
        if "scenario" not in args:
            raise ValueError("Missing required argument: scenario")
        return recommend_live_region_attrs(str(args["scenario"]))
    if name == "render_live_region_snippet":
        if "scenario" not in args:
            raise ValueError("Missing required argument: scenario")
        return render_live_region_snippet(
            str(args["scenario"]),
            element_id=str(args.get("element_id", "live-region")),
            initial_text=str(args.get("initial_text", "")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dynamic Status, Alert & Live-Region QA")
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
