"""Multi-Platform Digest Card Builder (superai-digest-card-builder).

Pure Python 3.12 standard-library implementation that builds a canonical
digest card AST and compiles it into Adaptive Card JSON, Block-style JSON,
Feishu card JSON, DingTalk card JSON, Markdown, and plain text with
deterministic per-platform character-limit truncation.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-digest-card-builder"
SUPPORTED_TARGETS = (
    "adaptive_card",
    "block_kit",
    "feishu_card",
    "dingtalk_card",
    "markdown",
    "plain_text",
)

THEME_STYLES: dict[str, dict[str, str]] = {
    "info": {"adaptive": "accent", "feishu": "blue", "tag": "INFO", "accent_hex": "#2563EB"},
    "success": {"adaptive": "good", "feishu": "green", "tag": "OK", "accent_hex": "#16A34A"},
    "warning": {"adaptive": "warning", "feishu": "orange", "tag": "WARN", "accent_hex": "#D97706"},
    "critical": {"adaptive": "attention", "feishu": "red", "tag": "CRIT", "accent_hex": "#DC2626"},
    "neutral": {"adaptive": "default", "feishu": "grey", "tag": "NOTE", "accent_hex": "#4B5563"},
}

PLATFORM_LIMITS: dict[str, dict[str, int]] = {
    "adaptive_card": {"title": 120, "summary": 1200, "section_body": 800, "total_chars": 4000, "max_actions": 5, "max_facts": 10},
    "block_kit": {"title": 150, "summary": 2000, "section_body": 1500, "total_chars": 6000, "max_actions": 5, "max_facts": 10},
    "feishu_card": {"title": 100, "summary": 1500, "section_body": 1200, "total_chars": 4500, "max_actions": 4, "max_facts": 8},
    "dingtalk_card": {"title": 80, "summary": 1000, "section_body": 800, "total_chars": 3200, "max_actions": 4, "max_facts": 8},
    "markdown": {"title": 160, "summary": 4000, "section_body": 3000, "total_chars": 10000, "max_actions": 10, "max_facts": 20},
    "plain_text": {"title": 80, "summary": 600, "section_body": 400, "total_chars": 1600, "max_actions": 3, "max_facts": 6},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_card_ast",
        "description": "Validate and normalize raw digest fields into a unified card AST with safe HTTPS/HTTP URL checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "subtitle": {"type": "string", "default": ""},
                "theme": {"type": "string", "enum": list(THEME_STYLES.keys()), "default": "info"},
                "summary": {"type": "string", "default": ""},
                "facts": {"type": "array", "items": {"type": "object"}, "default": []},
                "sections": {"type": "array", "items": {"type": "object"}, "default": []},
                "actions": {"type": "array", "items": {"type": "object"}, "default": []},
                "footer": {"type": "string", "default": ""},
                "timestamp": {"type": "string", "default": ""},
            },
            "required": ["title"],
        },
    },
    {
        "name": "compile_card",
        "description": "Compile a card AST (or raw card dict) into a specific target platform payload with character-limit truncation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "card": {"type": "object"},
                "target": {"type": "string", "enum": list(SUPPORTED_TARGETS)},
                "max_chars": {"type": "integer", "minimum": 60},
            },
            "required": ["card", "target"],
        },
    },
    {
        "name": "compile_card_bundle",
        "description": "Compile a card AST into multiple target platform formats in a single call.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "card": {"type": "object"},
                "targets": {
                    "type": "array",
                    "items": {"type": "string", "enum": list(SUPPORTED_TARGETS)},
                },
            },
            "required": ["card"],
        },
    },
    {
        "name": "audit_card_limits",
        "description": "Inspect a card AST against all platform length, fact-count, and action-count constraints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "card": {"type": "object"},
            },
            "required": ["card"],
        },
    },
]


def _truncate_text(text: str, limit: int, tracker: list[str], field: str) -> str:
    cleaned = text.strip()
    if limit <= 0:
        return ""
    if len(cleaned) <= limit:
        return cleaned
    tracker.append(f"{field}: {len(cleaned)}->{limit}")
    if limit <= 3:
        return cleaned[:limit]
    return cleaned[: limit - 3].rstrip() + "..."


def _validate_safe_url(raw_url: str) -> str:
    url = raw_url.strip()
    if not url:
        raise ValueError("Action URL must be a non-empty string")
    lowered = url.lower()
    if not (lowered.startswith("https://") or lowered.startswith("http://")):
        raise ValueError(f"Unsupported URL scheme in {raw_url!r}; only https:// and http:// are allowed")
    return url


def _normalize_facts(raw_facts: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for idx, item in enumerate(raw_facts or []):
        if not isinstance(item, dict):
            raise ValueError(f"facts[{idx}] must be an object")
        label = str(item.get("label", item.get("key", ""))).strip()
        value = str(item.get("value", "")).strip()
        if not label:
            raise ValueError(f"facts[{idx}] missing label")
        result.append({"label": label, "value": value or "-"})
    return result


def _normalize_sections(raw_sections: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_sections or []):
        if not isinstance(item, dict):
            raise ValueError(f"sections[{idx}] must be an object")
        heading = str(item.get("heading", item.get("title", ""))).strip()
        body = str(item.get("body", item.get("text", ""))).strip()
        bullets = [str(b).strip() for b in (item.get("bullets") or []) if str(b).strip()]
        if not heading and not body and not bullets:
            continue
        result.append({"heading": heading, "body": body, "bullets": bullets})
    return result


def _normalize_actions(raw_actions: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for idx, item in enumerate(raw_actions or []):
        if not isinstance(item, dict):
            raise ValueError(f"actions[{idx}] must be an object")
        label = str(item.get("label", item.get("title", ""))).strip()
        if not label:
            raise ValueError(f"actions[{idx}] missing label")
        url = _validate_safe_url(str(item.get("url", "")))
        style = str(item.get("style", "default")).strip().lower()
        if style not in {"default", "primary", "danger"}:
            style = "default"
        result.append({"label": label, "url": url, "style": style})
    return result


def build_card_ast(
    title: str,
    subtitle: str = "",
    theme: str = "info",
    summary: str = "",
    facts: list[dict[str, Any]] | None = None,
    sections: list[dict[str, Any]] | None = None,
    actions: list[dict[str, Any]] | None = None,
    footer: str = "",
    timestamp: str = "",
) -> dict[str, Any]:
    """Validate and normalize inputs into a canonical digest card AST."""
    clean_title = str(title).strip()
    if not clean_title:
        raise ValueError("title must be a non-empty string")
    theme_key = str(theme).strip().lower()
    if theme_key not in THEME_STYLES:
        raise ValueError(f"Unsupported theme: {theme!r}. Expected one of {sorted(THEME_STYLES)}")
    return {
        "ast_version": "1.0",
        "title": clean_title,
        "subtitle": str(subtitle).strip(),
        "theme": theme_key,
        "summary": str(summary).strip(),
        "facts": _normalize_facts(facts),
        "sections": _normalize_sections(sections),
        "actions": _normalize_actions(actions),
        "footer": str(footer).strip(),
        "timestamp": str(timestamp).strip(),
    }


def _ensure_ast(card: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(card, dict):
        raise ValueError("card must be a JSON object")
    if card.get("ast_version") == "1.0" and "title" in card:
        return build_card_ast(
            title=card["title"],
            subtitle=card.get("subtitle", ""),
            theme=card.get("theme", "info"),
            summary=card.get("summary", ""),
            facts=card.get("facts"),
            sections=card.get("sections"),
            actions=card.get("actions"),
            footer=card.get("footer", ""),
            timestamp=card.get("timestamp", ""),
        )
    return build_card_ast(
        title=card.get("title", ""),
        subtitle=card.get("subtitle", ""),
        theme=card.get("theme", "info"),
        summary=card.get("summary", ""),
        facts=card.get("facts"),
        sections=card.get("sections"),
        actions=card.get("actions"),
        footer=card.get("footer", ""),
        timestamp=card.get("timestamp", ""),
    )


def _apply_limits(
    ast: dict[str, Any],
    limits: dict[str, int],
    max_chars_override: int | None = None,
) -> tuple[dict[str, Any], list[str]]:
    truncations: list[str] = []
    title = _truncate_text(ast["title"], limits["title"], truncations, "title")
    summary = _truncate_text(ast["summary"], limits["summary"], truncations, "summary")

    facts = list(ast["facts"])
    if len(facts) > limits["max_facts"]:
        truncations.append(f"facts_count: {len(facts)}->{limits['max_facts']}")
        facts = facts[: limits["max_facts"]]

    actions = list(ast["actions"])
    if len(actions) > limits["max_actions"]:
        truncations.append(f"actions_count: {len(actions)}->{limits['max_actions']}")
        actions = actions[: limits["max_actions"]]

    sections: list[dict[str, Any]] = []
    for idx, sec in enumerate(ast["sections"]):
        body = _truncate_text(sec["body"], limits["section_body"], truncations, f"section[{idx}].body")
        sections.append({"heading": sec["heading"], "body": body, "bullets": list(sec["bullets"])})

    total_cap = max_chars_override if max_chars_override is not None else limits["total_chars"]
    used = len(title) + len(ast["subtitle"]) + len(summary) + len(ast["footer"])
    used += sum(len(f["label"]) + len(f["value"]) for f in facts)
    if used > total_cap:
        allowance = max(0, total_cap - (len(title) + len(ast["subtitle"]) + len(ast["footer"])))
        summary = _truncate_text(summary, max(20, allowance), truncations, "summary_total_budget")
        sections = []
        truncations.append(f"sections_dropped_for_budget: total>{total_cap}")
    else:
        kept_sections: list[dict[str, Any]] = []
        for idx, sec in enumerate(sections):
            sec_len = len(sec["heading"]) + len(sec["body"]) + sum(len(b) for b in sec["bullets"])
            if used + sec_len <= total_cap:
                kept_sections.append(sec)
                used += sec_len
            else:
                truncations.append(f"section[{idx}]_dropped_for_budget")
        sections = kept_sections

    bounded = {
        **ast,
        "title": title,
        "summary": summary,
        "facts": facts,
        "sections": sections,
        "actions": actions,
    }
    return bounded, truncations


def _render_adaptive_card(card: dict[str, Any]) -> dict[str, Any]:
    style = THEME_STYLES[card["theme"]]
    body: list[dict[str, Any]] = [
        {"type": "TextBlock", "text": card["title"], "weight": "Bolder", "size": "Large", "color": style["adaptive"], "wrap": True}
    ]
    if card["subtitle"]:
        body.append({"type": "TextBlock", "text": card["subtitle"], "isSubtle": True, "spacing": "None", "wrap": True})
    if card["summary"]:
        body.append({"type": "TextBlock", "text": card["summary"], "wrap": True})
    if card["facts"]:
        body.append(
            {
                "type": "FactSet",
                "facts": [{"title": f["label"], "value": f["value"]} for f in card["facts"]],
            }
        )
    for sec in card["sections"]:
        if sec["heading"]:
            body.append({"type": "TextBlock", "text": sec["heading"], "weight": "Bolder", "wrap": True})
        if sec["body"]:
            body.append({"type": "TextBlock", "text": sec["body"], "wrap": True})
        for bullet in sec["bullets"]:
            body.append({"type": "TextBlock", "text": f"- {bullet}", "spacing": "Small", "wrap": True})
    if card["footer"] or card["timestamp"]:
        meta = " | ".join(part for part in (card["footer"], card["timestamp"]) if part)
        body.append({"type": "TextBlock", "text": meta, "size": "Small", "isSubtle": True, "wrap": True})
    actions = [{"type": "Action.OpenUrl", "title": a["label"], "url": a["url"]} for a in card["actions"]]
    return {
        "type": "AdaptiveCard",
        "version": "1.5",
        "body": body,
        "actions": actions,
    }


def _render_block_kit(card: dict[str, Any]) -> dict[str, Any]:
    blocks: list[dict[str, Any]] = [
        {"type": "header", "text": {"type": "plain_text", "text": card["title"]}}
    ]
    if card["subtitle"] or card["summary"]:
        text = "\n".join(part for part in (f"*{card['subtitle']}*" if card["subtitle"] else "", card["summary"]) if part)
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": text}})
    if card["facts"]:
        blocks.append(
            {
                "type": "section",
                "fields": [{"type": "mrkdwn", "text": f"*{f['label']}*\n{f['value']}"} for f in card["facts"]],
            }
        )
    for sec in card["sections"]:
        lines: list[str] = []
        if sec["heading"]:
            lines.append(f"*{sec['heading']}*")
        if sec["body"]:
            lines.append(sec["body"])
        lines.extend(f"• {b}" for b in sec["bullets"])
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": "\n".join(lines)}})
    if card["actions"]:
        elements = []
        for a in card["actions"]:
            btn: dict[str, Any] = {
                "type": "button",
                "text": {"type": "plain_text", "text": a["label"]},
                "url": a["url"],
            }
            if a["style"] in {"primary", "danger"}:
                btn["style"] = a["style"]
            elements.append(btn)
        blocks.append({"type": "actions", "elements": elements})
    if card["footer"] or card["timestamp"]:
        meta = " · ".join(part for part in (card["footer"], card["timestamp"]) if part)
        blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": meta}]})
    return {"blocks": blocks, "theme_color": THEME_STYLES[card["theme"]]["accent_hex"]}


def _render_feishu_card(card: dict[str, Any]) -> dict[str, Any]:
    style = THEME_STYLES[card["theme"]]
    elements: list[dict[str, Any]] = []
    if card["subtitle"]:
        elements.append({"tag": "markdown", "content": f"**{card['subtitle']}**"})
    if card["summary"]:
        elements.append({"tag": "markdown", "content": card["summary"]})
    if card["facts"]:
        elements.append(
            {
                "tag": "div",
                "fields": [
                    {
                        "is_short": True,
                        "text": {"tag": "lark_md", "content": f"**{f['label']}**\n{f['value']}"},
                    }
                    for f in card["facts"]
                ],
            }
        )
    for sec in card["sections"]:
        parts: list[str] = []
        if sec["heading"]:
            parts.append(f"**{sec['heading']}**")
        if sec["body"]:
            parts.append(sec["body"])
        parts.extend(f"- {b}" for b in sec["bullets"])
        elements.append({"tag": "hr"})
        elements.append({"tag": "markdown", "content": "\n".join(parts)})
    if card["actions"]:
        elements.append(
            {
                "tag": "action",
                "actions": [
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": a["label"]},
                        "type": "primary" if a["style"] == "primary" else ("danger" if a["style"] == "danger" else "default"),
                        "url": a["url"],
                    }
                    for a in card["actions"]
                ],
            }
        )
    if card["footer"] or card["timestamp"]:
        note_text = " | ".join(part for part in (card["footer"], card["timestamp"]) if part)
        elements.append({"tag": "note", "elements": [{"tag": "plain_text", "content": note_text}]})
    return {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": style["feishu"],
                "title": {"tag": "plain_text", "content": card["title"]},
            },
            "elements": elements,
        },
    }


def _render_dingtalk_card(card: dict[str, Any]) -> dict[str, Any]:
    md = _render_markdown(card)
    btns = [{"title": a["label"], "actionURL": a["url"]} for a in card["actions"]]
    return {
        "msgtype": "actionCard",
        "actionCard": {
            "title": card["title"],
            "text": md,
            "btnOrientation": "1" if len(btns) == 2 else "0",
            "btns": btns,
        },
    }


def _render_markdown(card: dict[str, Any]) -> str:
    tag = THEME_STYLES[card["theme"]]["tag"]
    lines: list[str] = [f"## [{tag}] {card['title']}"]
    if card["subtitle"]:
        lines.append(f"*{card['subtitle']}*")
    if card["summary"]:
        lines.extend(["", card["summary"]])
    if card["facts"]:
        lines.extend(["", "| Field | Value |", "| --- | --- |"])
        for f in card["facts"]:
            lines.append(f"| {f['label']} | {f['value']} |")
    for sec in card["sections"]:
        lines.append("")
        if sec["heading"]:
            lines.append(f"### {sec['heading']}")
        if sec["body"]:
            lines.append(sec["body"])
        for bullet in sec["bullets"]:
            lines.append(f"- {bullet}")
    if card["actions"]:
        lines.extend(["", " ".join(f"[{a['label']}]({a['url']})" for a in card["actions"])])
    if card["footer"] or card["timestamp"]:
        meta = " | ".join(part for part in (card["footer"], card["timestamp"]) if part)
        lines.extend(["", f"_{meta}_"])
    return "\n".join(lines)


def _render_plain_text(card: dict[str, Any]) -> str:
    tag = THEME_STYLES[card["theme"]]["tag"]
    lines: list[str] = [f"[{tag}] {card['title']}"]
    if card["subtitle"]:
        lines.append(card["subtitle"])
    if card["summary"]:
        lines.extend(["", card["summary"]])
    if card["facts"]:
        lines.append("")
        for f in card["facts"]:
            lines.append(f"{f['label']}: {f['value']}")
    for sec in card["sections"]:
        lines.append("")
        if sec["heading"]:
            lines.append(sec["heading"])
        if sec["body"]:
            lines.append(sec["body"])
        for bullet in sec["bullets"]:
            lines.append(f"* {bullet}")
    if card["actions"]:
        lines.append("")
        for a in card["actions"]:
            lines.append(f"{a['label']}: {a['url']}")
    if card["footer"] or card["timestamp"]:
        meta = " | ".join(part for part in (card["footer"], card["timestamp"]) if part)
        lines.extend(["", meta])
    return "\n".join(lines)


RENDERERS = {
    "adaptive_card": _render_adaptive_card,
    "block_kit": _render_block_kit,
    "feishu_card": _render_feishu_card,
    "dingtalk_card": _render_dingtalk_card,
    "markdown": _render_markdown,
    "plain_text": _render_plain_text,
}


def compile_card(
    card: dict[str, Any],
    target: str,
    max_chars: int | None = None,
) -> dict[str, Any]:
    """Compile a card AST into a single platform payload with limit enforcement."""
    target_key = str(target).strip().lower()
    if target_key not in RENDERERS:
        raise ValueError(f"Unsupported target: {target!r}. Expected one of {SUPPORTED_TARGETS}")
    if max_chars is not None and int(max_chars) < 60:
        raise ValueError("max_chars must be >= 60")

    ast = _ensure_ast(card)
    limits = PLATFORM_LIMITS[target_key]
    bounded, truncations = _apply_limits(ast, limits, int(max_chars) if max_chars is not None else None)
    payload = RENDERERS[target_key](bounded)
    serialized = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return {
        "target": target_key,
        "truncated": bool(truncations),
        "truncations": truncations,
        "char_count": len(serialized),
        "payload": payload,
    }


def compile_card_bundle(
    card: dict[str, Any],
    targets: list[str] | None = None,
) -> dict[str, Any]:
    """Compile a card AST into multiple target formats at once."""
    ast = _ensure_ast(card)
    chosen = list(targets) if targets else list(SUPPORTED_TARGETS)
    outputs: dict[str, dict[str, Any]] = {}
    any_truncated = False
    for tgt in chosen:
        compiled = compile_card(ast, tgt)
        outputs[tgt] = compiled
        any_truncated = any_truncated or compiled["truncated"]
    return {
        "title": ast["title"],
        "target_count": len(outputs),
        "any_truncated": any_truncated,
        "outputs": outputs,
    }


def audit_card_limits(card: dict[str, Any]) -> dict[str, Any]:
    """Audit a card AST against all platform length and element count limits."""
    ast = _ensure_ast(card)
    raw_total = (
        len(ast["title"])
        + len(ast["subtitle"])
        + len(ast["summary"])
        + len(ast["footer"])
        + sum(len(f["label"]) + len(f["value"]) for f in ast["facts"])
        + sum(len(s["heading"]) + len(s["body"]) + sum(len(b) for b in s["bullets"]) for s in ast["sections"])
    )
    report: dict[str, dict[str, Any]] = {}
    compatible_targets: list[str] = []
    for target, limits in PLATFORM_LIMITS.items():
        issues: list[str] = []
        if len(ast["title"]) > limits["title"]:
            issues.append(f"title exceeds {limits['title']} chars ({len(ast['title'])})")
        if len(ast["summary"]) > limits["summary"]:
            issues.append(f"summary exceeds {limits['summary']} chars ({len(ast['summary'])})")
        if len(ast["facts"]) > limits["max_facts"]:
            issues.append(f"facts exceeds {limits['max_facts']} items ({len(ast['facts'])})")
        if len(ast["actions"]) > limits["max_actions"]:
            issues.append(f"actions exceeds {limits['max_actions']} buttons ({len(ast['actions'])})")
        if raw_total > limits["total_chars"]:
            issues.append(f"total text exceeds {limits['total_chars']} chars ({raw_total})")
        ok = not issues
        if ok:
            compatible_targets.append(target)
        report[target] = {"ok": ok, "issues": issues, "limits": dict(limits)}
    return {
        "raw_total_chars": raw_total,
        "compatible_targets": compatible_targets,
        "incompatible_targets": [t for t in PLATFORM_LIMITS if t not in compatible_targets],
        "platforms": report,
    }


TOOL_HANDLERS = {
    "build_card_ast": build_card_ast,
    "compile_card": compile_card,
    "compile_card_bundle": compile_card_bundle,
    "audit_card_limits": audit_card_limits,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Platform Digest Card Builder CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
