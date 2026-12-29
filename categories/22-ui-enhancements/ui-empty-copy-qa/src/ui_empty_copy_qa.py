"""Bilingual Empty/404/Error Copy Linter (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ui-empty-copy-qa"

BLAME_PATTERNS = [
    ("blame-en", r"\b(you failed|your fault|bad input|illegal operation|you forgot|wrong password)\b"),
    ("blame-zh", r"(你的错误|操作非法|你输错了|用户错误)"),
]
JARGON_PATTERNS = [
    ("jargon-en", r"\b(fatal exception|null pointer|traceback|stack trace|segfault|undefined is not|internal fault)\b"),
    ("jargon-zh", r"(空指针|堆栈溢出|致命异常|未知系统崩溃|内部异常代码)"),
]
VAGUE_CTA_EN = {"ok", "okay", "yes", "click here", "submit", "go", "here", "more"}
VAGUE_CTA_ZH = {"确定", "好的", "点击这里", "提交", "前往", "更多", "知道了"}
PLACEHOLDER_LEAK_PAT = r"\b(lorem ipsum|todo|tbd|placeholder)\b"
VAR_TOKEN_PAT = r"\{([a-zA-Z0-9_]+)\}"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_copy_deck",
        "description": (
            "Audit bilingual EN/ZH empty-state, 404, and error copy entries for clear "
            "headlines, helpful body text, actionable CTAs, tone safety, and variable parity."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "description": "List of bilingual copy entries {id, kind, title_en, title_zh, body_en, body_zh, cta_en, cta_zh}.",
                    "items": {"type": "object"},
                },
            },
            "required": ["entries"],
        },
    },
    {
        "name": "check_cta_clarity",
        "description": (
            "Validate EN and ZH CTA button labels for vague wording and action clarity."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "cta_en": {"type": "string", "description": "English CTA button label."},
                "cta_zh": {"type": "string", "description": "Chinese CTA button label."},
            },
        },
    },
    {
        "name": "check_tone_safety",
        "description": (
            "Scan UI copy text for user-blaming phrases, harsh technical jargon, or "
            "placeholder leaks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "UI copy string to evaluate."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "render_copy_card_html",
        "description": (
            "Render a zero-CDN bilingual HTML preview card comparing EN and ZH empty/error "
            "copy side by side with QA status badges."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "entry": {"type": "object", "description": "Single bilingual copy entry."},
            },
            "required": ["entry"],
        },
    },
]


def check_tone_safety(text: str) -> dict[str, Any]:
    """Scan a copy string for blame, harsh jargon, and placeholder leaks."""
    if not isinstance(text, str):
        raise ValueError("text must be a string.")
    findings: list[dict[str, str]] = []
    for label, pat in BLAME_PATTERNS:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            findings.append({
                "kind": label,
                "match": m.group(0),
                "fix": "Reframe neutrally around the system state and next recovery step.",
            })
    for label, pat in JARGON_PATTERNS:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            findings.append({
                "kind": label,
                "match": m.group(0),
                "fix": "Replace low-level internals with plain user-friendly guidance.",
            })
    leak = re.search(PLACEHOLDER_LEAK_PAT, text, re.IGNORECASE)
    if leak:
        findings.append({
            "kind": "placeholder-leak",
            "match": leak.group(0),
            "fix": "Replace draft placeholder text before release.",
        })
    return {
        "plugin_id": PLUGIN_ID,
        "safe": len(findings) == 0,
        "findings": findings,
    }


def check_cta_clarity(cta_en: str = "", cta_zh: str = "") -> dict[str, Any]:
    """Evaluate clarity and specificity of EN/ZH CTA button labels."""
    issues: list[dict[str, str]] = []
    en = str(cta_en or "").strip()
    zh = str(cta_zh or "").strip()

    if not en and not zh:
        issues.append({"lang": "both", "rule": "cta-missing", "message": "Missing call-to-action button label."})
    if en:
        if en.lower() in VAGUE_CTA_EN:
            issues.append({"lang": "en", "rule": "cta-vague-en", "message": f"CTA '{en}' is vague; use verb + object (e.g. 'Reset filters')."})
        if len(en.split()) > 5:
            issues.append({"lang": "en", "rule": "cta-too-long-en", "message": f"CTA '{en}' exceeds 5 words."})
    if zh:
        if zh in VAGUE_CTA_ZH:
            issues.append({"lang": "zh", "rule": "cta-vague-zh", "message": f"中文按钮 '{zh}' 语义模糊，建议改为动词+对象（如“重置筛选”）。"})
        if len(zh) > 10:
            issues.append({"lang": "zh", "rule": "cta-too-long-zh", "message": f"中文按钮 '{zh}' 超过 10 字。"})
    return {
        "plugin_id": PLUGIN_ID,
        "clear": len(issues) == 0,
        "issues": issues,
    }


def _issue(entry_id: str, rule: str, severity: str, message: str, fix: str) -> dict[str, Any]:
    return {"entry_id": entry_id, "rule": rule, "severity": severity, "message": message, "fix": fix}


def audit_copy_deck(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit bilingual empty/404/error copy deck for UX writing quality."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list.")

    issues: list[dict[str, Any]] = []
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"entries[{idx}] must be an object.")
        eid = str(entry.get("id") or f"entry-{idx + 1}")
        for field in ("title_en", "title_zh", "body_en", "body_zh"):
            if not str(entry.get(field) or "").strip():
                issues.append(_issue(
                    eid, f"missing-{field}", "error",
                    f"Entry '{eid}' is missing required field '{field}'.",
                    f"Provide concise bilingual copy for '{field}'.",
                ))

        t_en = str(entry.get("title_en") or "").strip()
        t_zh = str(entry.get("title_zh") or "").strip()
        b_en = str(entry.get("body_en") or "").strip()
        b_zh = str(entry.get("body_zh") or "").strip()
        c_en = str(entry.get("cta_en") or "").strip()
        c_zh = str(entry.get("cta_zh") or "").strip()

        if t_en and len(t_en) > 60:
            issues.append(_issue(eid, "title-en-too-long", "warning", f"title_en ({len(t_en)} chars) > 60.", "Keep headline scannable under 60 characters."))
        if t_zh and len(t_zh) > 28:
            issues.append(_issue(eid, "title-zh-too-long", "warning", f"title_zh ({len(t_zh)} chars) > 28.", "精简中文标题至 28 字以内。"))
        if b_en and len(b_en) > 180:
            issues.append(_issue(eid, "body-en-too-long", "warning", f"body_en ({len(b_en)} chars) > 180.", "Keep body copy to 1–2 brief sentences."))
        if b_zh and len(b_zh) > 90:
            issues.append(_issue(eid, "body-zh-too-long", "warning", f"body_zh ({len(b_zh)} chars) > 90.", "精简中文正文至 1–2 句。"))

        cta_res = check_cta_clarity(c_en, c_zh)
        for ci in cta_res["issues"]:
            sev = "error" if ci["rule"] == "cta-missing" else "warning"
            issues.append(_issue(eid, ci["rule"], sev, ci["message"], "Use a concrete next-step verb + noun."))

        if bool(c_en) != bool(c_zh):
            issues.append(_issue(
                eid, "cta-bilingual-mismatch", "error",
                "Only one language provides a CTA label.",
                "Provide both cta_en and cta_zh for bilingual parity.",
            ))

        for label, txt in (("title_en", t_en), ("title_zh", t_zh), ("body_en", b_en), ("body_zh", b_zh)):
            if not txt:
                continue
            tone = check_tone_safety(txt)
            for f in tone["findings"]:
                issues.append(_issue(eid, f["kind"], "warning", f"{label} contains '{f['match']}'.", f["fix"]))

        en_vars = set(re.findall(VAR_TOKEN_PAT, f"{t_en} {b_en} {c_en}"))
        zh_vars = set(re.findall(VAR_TOKEN_PAT, f"{t_zh} {b_zh} {c_zh}"))
        if en_vars != zh_vars:
            issues.append(_issue(
                eid, "variable-token-mismatch", "error",
                f"Placeholder tokens differ: EN={sorted(en_vars)} vs ZH={sorted(zh_vars)}.",
                "Ensure EN and ZH copy reference the exact same {variable} placeholders.",
            ))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    score = round(max(0.0, 100.0 - errors * 16 - warnings * 5), 1)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "entries": len(entries),
            "errors": errors,
            "warnings": warnings,
            "score": score,
            "passed": errors == 0,
        },
        "issues": issues,
    }


def render_copy_card_html(entry: dict[str, Any]) -> dict[str, Any]:
    """Render a zero-CDN bilingual side-by-side preview HTML card."""
    if not isinstance(entry, dict):
        raise ValueError("entry must be an object.")
    audit = audit_copy_deck([entry])
    badge_bg = "#dcfce7" if audit["summary"]["passed"] else "#fee2e2"
    badge_fg = "#166534" if audit["summary"]["passed"] else "#991b1b"
    badge_lbl = f"PASS ({audit['summary']['score']})" if audit["summary"]["passed"] else f"FAIL ({audit['summary']['errors']} err)"
    eid = html.escape(str(entry.get("id") or "empty-state"))
    out = (
        f'<section style="font-family:system-ui,sans-serif;border:1px solid #cbd5e1;border-radius:10px;padding:16px;background:#ffffff;">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">'
        f'<strong>{eid}</strong>'
        f'<span style="padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;background:{badge_bg};color:{badge_fg};">{badge_lbl}</span>'
        f'</div>'
        f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:14px;">'
        f'<div style="padding:12px;background:#f8fafc;border-radius:8px;">'
        f'<h3 style="margin:0 0 6px;font-size:15px;">{html.escape(str(entry.get("title_en") or ""))}</h3>'
        f'<p style="margin:0 0 10px;font-size:13px;color:#475569;">{html.escape(str(entry.get("body_en") or ""))}</p>'
        f'<span style="display:inline-block;padding:5px 12px;background:#2563eb;color:#ffffff;border-radius:6px;font-size:12px;">{html.escape(str(entry.get("cta_en") or ""))}</span>'
        f'</div>'
        f'<div style="padding:12px;background:#f8fafc;border-radius:8px;">'
        f'<h3 style="margin:0 0 6px;font-size:15px;">{html.escape(str(entry.get("title_zh") or ""))}</h3>'
        f'<p style="margin:0 0 10px;font-size:13px;color:#475569;">{html.escape(str(entry.get("body_zh") or ""))}</p>'
        f'<span style="display:inline-block;padding:5px 12px;background:#2563eb;color:#ffffff;border-radius:6px;font-size:12px;">{html.escape(str(entry.get("cta_zh") or ""))}</span>'
        f'</div></div></section>'
    )
    return {
        "plugin_id": PLUGIN_ID,
        "passed": audit["summary"]["passed"],
        "score": audit["summary"]["score"],
        "html": out,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_copy_deck":
        return audit_copy_deck(args.get("entries", []))
    if name == "check_cta_clarity":
        return check_cta_clarity(cta_en=str(args.get("cta_en", "")), cta_zh=str(args.get("cta_zh", "")))
    if name == "check_tone_safety":
        return check_tone_safety(args.get("text", ""))
    if name == "render_copy_card_html":
        return render_copy_card_html(args.get("entry", {}))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Bilingual Empty/404/Error Copy Linter CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        print(json.dumps(handle_tool_call(parsed.tool, payload), ensure_ascii=False, indent=2))
        return 0

    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
