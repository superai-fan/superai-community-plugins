"""Pure-stdlib product UI terminology, button-verb, and bilingual punctuation consistency auditor."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ui-copy-glossary"

DEFAULT_GLOSSARY: list[dict[str, Any]] = [
    {"preferred": "Sign in", "forbidden": ["Log in", "Login", "Sign-in"], "locale": "en", "note": "Use verb phrase 'Sign in' for auth actions."},
    {"preferred": "Sign out", "forbidden": ["Log out", "Logout"], "locale": "en", "note": "Pair symmetrically with 'Sign in'."},
    {"preferred": "Workspace", "forbidden": ["Organization space", "Team box"], "locale": "en", "note": "Canonical container noun."},
    {"preferred": "Settings", "forbidden": ["Preferences", "Options", "Configs"], "locale": "en", "note": "Standard top-level configuration label."},
    {"preferred": "Delete", "forbidden": ["Erase", "Kill"], "locale": "en", "note": "Use clear permanent removal verb."},
    {"preferred": "登录", "forbidden": ["登陆"], "locale": "zh", "note": "避免错别字“登陆”。"},
    {"preferred": "账号", "forbidden": ["帐号"], "locale": "zh", "note": "统一使用规范字“账号”。"},
    {"preferred": "设置", "forbidden": ["偏好设定", "设定选项"], "locale": "zh", "note": "统一配置入口名称。"},
    {"preferred": "删除", "forbidden": ["干掉", "抹除"], "locale": "zh", "note": "保持专业中性语气。"},
]

_VAGUE_BUTTONS = {"ok", "yes", "no", "submit", "click here", "go", "done", "确定", "是", "否", "点击这里"}
_IMPERATIVE_VERBS = {
    "add", "archive", "cancel", "clear", "close", "copy", "create", "delete", "download",
    "edit", "export", "import", "invite", "keep", "open", "publish", "remove", "rename",
    "reset", "restore", "retry", "save", "search", "send", "share", "sign", "start",
    "stop", "update", "upload", "view",
    "添加", "新建", "创建", "保存", "删除", "取消", "关闭", "复制", "下载", "导出", "导入",
    "邀请", "保留", "打开", "发布", "移除", "重命名", "重置", "恢复", "重试", "搜索", "发送", "分享", "登录", "退出", "查看",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_ui_terminology",
        "description": "Audit UI string dictionaries against canonical preferred vs forbidden glossary terms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "strings": {"type": "object"},
                "glossary": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["strings"],
        },
    },
    {
        "name": "audit_button_verbs",
        "description": "Audit UI button labels for trailing periods, vague verbs, and imperative style.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "buttons": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["buttons"],
        },
    },
    {
        "name": "check_bilingual_consistency",
        "description": "Detect EN/ZH punctuation mixing and key-parity mismatches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "en": {"type": "object"},
                "zh": {"type": "object"},
            },
            "required": ["en", "zh"],
        },
    },
    {
        "name": "build_glossary_report_md",
        "description": "Export a structured bilingual Markdown UI terminology styleguide.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Product UI Terminology Glossary"},
                "glossary": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
]


def _flatten_strings(obj: dict[str, Any], prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in obj.items():
        key = f"{prefix}.{k}" if prefix else str(k)
        if isinstance(v, dict):
            out.update(_flatten_strings(v, key))
        elif isinstance(v, str):
            out[key] = v
    return out


def audit_ui_terminology(
    strings: dict[str, Any],
    glossary: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Scan UI strings for forbidden synonyms against a canonical glossary."""
    if not isinstance(strings, dict) or not strings:
        raise ValueError("strings must be a non-empty object")
    rules = glossary if glossary is not None else DEFAULT_GLOSSARY
    flat = _flatten_strings(strings)
    findings: list[dict[str, str]] = []

    for key, text in sorted(flat.items()):
        for rule in rules:
            preferred = str(rule.get("preferred", "")).strip()
            locale = str(rule.get("locale", "en")).lower()
            for bad in rule.get("forbidden") or []:
                bad_s = str(bad).strip()
                if not bad_s:
                    continue
                if locale == "en":
                    matched = bool(re.search(rf"\b{re.escape(bad_s)}\b", text, flags=re.IGNORECASE))
                else:
                    matched = bad_s in text
                if matched:
                    findings.append(
                        {
                            "key": key,
                            "locale": locale,
                            "found": bad_s,
                            "preferred": preferred,
                            "text": text,
                            "note": str(rule.get("note", "")),
                        }
                    )

    score = max(0, 100 - len(findings) * 12)
    return {
        "checked_keys": len(flat),
        "finding_count": len(findings),
        "score": score,
        "compliant": len(findings) == 0,
        "findings": findings,
    }


def audit_button_verbs(buttons: list[str]) -> dict[str, Any]:
    """Audit button labels for trailing periods, vague wording, duplicates, and verb-led style."""
    if not isinstance(buttons, list) or not buttons:
        raise ValueError("buttons must be a non-empty list")
    issues: list[dict[str, str]] = []
    counts = Counter(str(b).strip().lower() for b in buttons)

    for raw in buttons:
        lbl = str(raw).strip()
        low = lbl.lower().rstrip(".。!")
        if lbl.endswith(".") or lbl.endswith("。"):
            issues.append({"severity": "warning", "rule": "trailing-period", "button": lbl, "message": "Remove trailing periods from button labels."})
        if low in _VAGUE_BUTTONS:
            issues.append({"severity": "error", "rule": "vague-button", "button": lbl, "message": f"Button '{lbl}' is too vague; name the specific action."})
        first_token = low.split()[0] if low else ""
        is_cjk_verb = any(lbl.startswith(v) for v in _IMPERATIVE_VERBS if not v.isascii())
        if first_token and first_token not in _IMPERATIVE_VERBS and not is_cjk_verb and low not in _VAGUE_BUTTONS:
            issues.append({"severity": "info", "rule": "noun-or-non-imperative", "button": lbl, "message": f"Consider starting '{lbl}' with a clear action verb."})

    for dup, cnt in counts.items():
        if cnt > 1:
            issues.append({"severity": "warning", "rule": "duplicate-button-label", "button": dup, "message": f"Duplicate button label appears {cnt} times."})

    penalty = sum(20 if i["severity"] == "error" else (10 if i["severity"] == "warning" else 3) for i in issues)
    return {
        "button_count": len(buttons),
        "score": max(0, 100 - penalty),
        "clean": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def check_bilingual_consistency(en: dict[str, Any], zh: dict[str, Any]) -> dict[str, Any]:
    """Detect EN/ZH punctuation mixing and missing keys."""
    if not isinstance(en, dict) or not isinstance(zh, dict):
        raise ValueError("en and zh must be objects")
    en_flat = _flatten_strings(en)
    zh_flat = _flatten_strings(zh)
    missing_zh = sorted(set(en_flat.keys()) - set(zh_flat.keys()))
    missing_en = sorted(set(zh_flat.keys()) - set(en_flat.keys()))
    punct_issues: list[dict[str, str]] = []

    for key, text in sorted(zh_flat.items()):
        if re.search(r"[\u4e00-\u9fff][,;:!?]|[,;:!?][\u4e00-\u9fff]", text):
            punct_issues.append({"locale": "zh", "key": key, "rule": "halfwidth-punct-in-zh", "text": text})
    for key, text in sorted(en_flat.items()):
        if re.search(r"[，。；：！？]", text):
            punct_issues.append({"locale": "en", "key": key, "rule": "fullwidth-punct-in-en", "text": text})

    return {
        "aligned": not missing_zh and not missing_en and not punct_issues,
        "missing_in_zh": missing_zh,
        "missing_in_en": missing_en,
        "punctuation_issues": punct_issues,
    }


def build_glossary_report_md(
    title: str = "Product UI Terminology Glossary",
    glossary: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Export a structured bilingual Markdown terminology styleguide."""
    rules = glossary if glossary is not None else DEFAULT_GLOSSARY
    lines = [
        f"# {title}",
        "",
        "| Locale | Preferred | Avoid | Notes |",
        "| --- | --- | --- | --- |",
    ]
    for rule in rules:
        loc = str(rule.get("locale", "en")).upper()
        pref = str(rule.get("preferred", ""))
        avoid = ", ".join(str(x) for x in (rule.get("forbidden") or [])) or "-"
        note = str(rule.get("note", ""))
        lines.append(f"| {loc} | **{pref}** | {avoid} | {note} |")
    return {
        "rule_count": len(rules),
        "markdown": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-ui-copy-glossary."""
    args = arguments or {}
    if name == "audit_ui_terminology":
        if "strings" not in args:
            raise ValueError("Missing required argument: strings")
        return audit_ui_terminology(args["strings"], glossary=args.get("glossary"))
    if name == "audit_button_verbs":
        if "buttons" not in args:
            raise ValueError("Missing required argument: buttons")
        return audit_button_verbs(args["buttons"])
    if name == "check_bilingual_consistency":
        if "en" not in args or "zh" not in args:
            raise ValueError("Missing required arguments: en, zh")
        return check_bilingual_consistency(args["en"], args["zh"])
    if name == "build_glossary_report_md":
        return build_glossary_report_md(
            title=str(args.get("title", "Product UI Terminology Glossary")),
            glossary=args.get("glossary"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Product UI Terminology & Button-Verb QA")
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
