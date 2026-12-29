"""Pure-stdlib product UX microcopy and accessibility wording auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ux-copy-audit-skill"

_MAX_LENGTHS: dict[str, dict[str, int]] = {
    "en": {"cta": 28, "label": 40, "empty": 140, "error": 160, "confirmation": 180, "tooltip": 120},
    "zh": {"cta": 12, "label": 18, "empty": 70, "error": 80, "confirmation": 90, "tooltip": 60},
}

_JARGON_RE = re.compile(
    r"\b(null|exception|traceback|stack\s*trace|500|502|503|404|timeout_err|segfault|unhandled|invalid\s+token\s+payload|backend\s+error)\b",
    re.IGNORECASE,
)
_BLAME_RE = re.compile(r"\b(you\s+failed|you\s+forgot|your\s+fault|wrong\s+input|illegal\s+operation|user\s+error)\b", re.IGNORECASE)
_VAGUE_CTA_EN = {"click here", "here", "ok", "okay", "submit", "yes", "no", "proceed", "go"}
_VAGUE_CTA_ZH = {"点击这里", "这里", "确定", "提交", "好的", "继续"}
_GENERIC_LINK_RE = re.compile(r"^\s*(click here|here|read more|learn more|more info|details|点击这里|了解更多|查看详情)\s*\.?\s*$", re.IGNORECASE)
_COLOR_CUE_RE = re.compile(r"\b(red|green|blue|yellow|orange|gray|grey)\s+(button|icon|dot|border|text|link|badge)\b|红色按钮|绿色图标|蓝色链接", re.IGNORECASE)
_DIR_CUE_RE = re.compile(r"\b(on the left|on the right|above|below|top[- ]right|bottom[- ]left)\b|左侧按钮|右边菜单|上方提示", re.IGNORECASE)

_REWRITE_BANK: tuple[tuple[str, str, str, str], ...] = (
    (r"\bclick here\b|点击这里", "cta", "Describe the destination or action (e.g. 'View billing settings').", "使用明确动作词（如“查看账单设置”）。"),
    (r"^\s*(submit|ok|okay|提交|确定)\s*$", "cta", "Use a specific verb + object (e.g. 'Save changes', 'Send invite').", "改用“动词+对象”（如“保存更改”“发送邀请”）。"),
    (r"\bno data\b|暂无数据", "empty", "Explain what appears here and offer the first action ('No projects yet. Create your first project.').", "补充空状态原因与下一步引导（如“暂无项目，立即创建第一个项目”）。"),
    (r"\berror\s*5\d\d\b|something went wrong|出错了|系统异常", "error", "Say what failed and offer recovery ('Could not load orders. Try again in a moment.').", "说明失败内容与恢复方式（如“订单加载失败，请稍后重试”）。"),
    (r"invalid input|wrong input|输入错误|参数错误", "error", "Specify the expected format ('Enter a valid email address such as name@example.com.').", "给出正确格式提示（如“请输入有效的邮箱地址”）。"),
    (r"are you sure\??|你确定吗", "confirmation", "Name the object and consequence ('Delete project? This cannot be undone.').", "写明操作对象与后果（如“删除该项目？删除后无法恢复”）。"),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_microcopy",
        "description": "Audit UI microcopy entries for length, jargon, blame tone, vague CTAs, and actionability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "check_tone_consistency",
        "description": "Check CTA casing, punctuation, exclamation usage, and tone consistency across entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "check_a11y_wording",
        "description": "Flag color-only cues, directional cues, generic link labels, and ambiguous destructive text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "suggest_rewrites",
        "description": "Suggest crisp bilingual EN/ZH replacements for flagged microcopy patterns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "render_copy_audit_report",
        "description": "Render a complete Markdown UX copy and accessibility audit report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
]


def _detect_locale(text: str, explicit: str | None = None) -> str:
    if explicit and explicit.strip().lower() in ("en", "zh"):
        return explicit.strip().lower()
    return "zh" if re.search(r"[\u4e00-\u9fff]", text) else "en"


def _normalize_entries(entries: list[Any]) -> list[dict[str, str]]:
    if not isinstance(entries, list) or not entries:
        raise ValueError("entries must be a non-empty list")
    norm: list[dict[str, str]] = []
    for idx, raw in enumerate(entries, start=1):
        if isinstance(raw, str):
            text = raw.strip()
            norm.append({"id": f"copy_{idx}", "kind": "label", "text": text, "locale": _detect_locale(text)})
        elif isinstance(raw, dict):
            text = str(raw.get("text", "")).strip()
            norm.append({
                "id": str(raw.get("id", f"copy_{idx}")).strip(),
                "kind": str(raw.get("kind", "label")).strip().lower(),
                "text": text,
                "locale": _detect_locale(text, raw.get("locale")),
            })
        else:
            raise ValueError(f"Entry #{idx} must be a dict or string")
    return norm


def audit_microcopy(entries: list[Any]) -> dict[str, Any]:
    """Audit UX microcopy strings for length, clarity, jargon, and tone."""
    norm = _normalize_entries(entries)
    findings: list[dict[str, str]] = []

    for item in norm:
        eid, kind, text, loc = item["id"], item["kind"], item["text"], item["locale"]
        if not text:
            findings.append({"id": eid, "rule": "empty_copy", "severity": "error", "detail": "Copy string is empty."})
            continue
        limit = _MAX_LENGTHS[loc].get(kind, 120 if loc == "en" else 60)
        if len(text) > limit:
            findings.append({"id": eid, "rule": "exceeds_length_budget", "severity": "warning", "detail": f"Length {len(text)} exceeds {loc} {kind} budget ({limit})."})
        if _JARGON_RE.search(text):
            findings.append({"id": eid, "rule": "technical_jargon", "severity": "warning", "detail": f"Avoid raw technical jargon or error codes in UI text: '{text}'."})
        if _BLAME_RE.search(text):
            findings.append({"id": eid, "rule": "blaming_tone", "severity": "warning", "detail": "Use neutral, helpful language rather than blaming the user."})
        if kind == "cta":
            if text.lower().strip(".!") in _VAGUE_CTA_EN or text.strip("。！") in _VAGUE_CTA_ZH:
                findings.append({"id": eid, "rule": "vague_cta", "severity": "warning", "detail": f"CTA '{text}' is vague; use a specific verb + noun."})
            if text.endswith(".") or text.endswith("。"):
                findings.append({"id": eid, "rule": "cta_trailing_period", "severity": "info", "detail": "Avoid trailing periods on button CTAs."})
        if kind == "empty" and len(text.split()) <= 3 and text.lower() in ("no data", "no results", "empty", "暂无数据"):
            findings.append({"id": eid, "rule": "empty_state_no_guidance", "severity": "warning", "detail": "Empty state should explain what appears here and offer a next action."})
        if kind == "error" and not any(k in text.lower() for k in ("try", "retry", "check", "enter", "contact", "refresh", "请", "重试", "检查")):
            findings.append({"id": eid, "rule": "error_lacks_recovery", "severity": "warning", "detail": "Error message should tell the user what to do next."})

    errors = sum(1 for f in findings if f["severity"] == "error")
    warnings = sum(1 for f in findings if f["severity"] == "warning")
    score = max(0, 100 - errors * 20 - warnings * 8)
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {
        "total_entries": len(norm),
        "finding_count": len(findings),
        "overall_score": score,
        "grade": grade,
        "findings": findings,
    }


def check_tone_consistency(entries: list[Any]) -> dict[str, Any]:
    """Check casing, exclamation, and punctuation consistency."""
    norm = _normalize_entries(entries)
    cta_styles: set[str] = set()
    excl_count = 0
    all_caps: list[str] = []
    issues: list[dict[str, str]] = []

    for item in norm:
        text = item["text"]
        if text.count("!") + text.count("！") > 0:
            excl_count += 1
        if item["locale"] == "en" and len(text) >= 4 and text.isupper():
            all_caps.append(item["id"])
        if item["kind"] == "cta" and item["locale"] == "en":
            words = [w for w in text.split() if w.isalpha()]
            if len(words) >= 2:
                if all(w[0].isupper() for w in words):
                    cta_styles.add("title_case")
                elif words[0][0].isupper() and all(w[0].islower() for w in words[1:]):
                    cta_styles.add("sentence_case")

    if len(cta_styles) > 1:
        issues.append({"rule": "mixed_cta_casing", "severity": "warning", "detail": f"Mixed CTA casing styles detected: {sorted(cta_styles)}."})
    if excl_count > max(1, len(norm) // 3):
        issues.append({"rule": "exclamation_overuse", "severity": "warning", "detail": f"Exclamation marks used in {excl_count}/{len(norm)} strings; dial back for calm clarity."})
    if all_caps:
        issues.append({"rule": "all_caps_shouting", "severity": "info", "detail": f"Avoid all-caps text for readability/screen readers: {all_caps}."})

    return {
        "consistent": not any(i["severity"] == "warning" for i in issues),
        "cta_casing_styles": sorted(cta_styles),
        "exclamation_entries": excl_count,
        "issues": issues,
    }


def check_a11y_wording(entries: list[Any]) -> dict[str, Any]:
    """Audit copy strings for accessibility wording pitfalls."""
    norm = _normalize_entries(entries)
    findings: list[dict[str, str]] = []
    for item in norm:
        eid, kind, text = item["id"], item["kind"], item["text"]
        if _COLOR_CUE_RE.search(text):
            findings.append({"id": eid, "rule": "color_only_cue", "severity": "error", "detail": "Do not rely solely on color to convey meaning or instructions."})
        if _DIR_CUE_RE.search(text):
            findings.append({"id": eid, "rule": "directional_cue", "severity": "warning", "detail": "Avoid layout-dependent directions ('on the left', 'above'); reference labels instead."})
        if _GENERIC_LINK_RE.match(text):
            findings.append({"id": eid, "rule": "generic_link_label", "severity": "warning", "detail": "Generic labels like 'Learn more' or 'Click here' lack screen-reader context."})
        if kind == "cta" and text.strip().lower() in ("delete", "remove", "cancel", "reset"):
            findings.append({"id": eid, "rule": "ambiguous_destructive_cta", "severity": "info", "detail": f"Specify what is affected (e.g., '{text} project' instead of '{text}')."})
    return {
        "total_entries": len(norm),
        "accessible": not any(f["severity"] in ("error", "warning") for f in findings),
        "findings": findings,
    }


def suggest_rewrites(entries: list[Any]) -> dict[str, Any]:
    """Suggest crisp bilingual EN/ZH rewrites for common UX copy issues."""
    norm = _normalize_entries(entries)
    suggestions: list[dict[str, str]] = []
    for item in norm:
        for pattern, kind_hint, en_tip, zh_tip in _REWRITE_BANK:
            if re.search(pattern, item["text"], re.IGNORECASE):
                suggestions.append({
                    "id": item["id"],
                    "kind": item["kind"],
                    "original": item["text"],
                    "pattern_kind": kind_hint,
                    "suggestion_en": en_tip,
                    "suggestion_zh": zh_tip,
                })
                break
    return {
        "checked": len(norm),
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }


def render_copy_audit_report(entries: list[Any], title: str = "UX Copy & Accessibility Audit") -> dict[str, Any]:
    """Render a complete Markdown UX copy audit report."""
    audit = audit_microcopy(entries)
    tone = check_tone_consistency(entries)
    a11y = check_a11y_wording(entries)
    rewrites = suggest_rewrites(entries)

    lines: list[str] = [
        f"# {title.strip() or 'UX Copy & Accessibility Audit'}",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Entries Audited | {audit['total_entries']} |",
        f"| Copy Quality Score | **{audit['overall_score']}/100 (Grade {audit['grade']})** |",
        f"| Tone Consistent | {'yes' if tone['consistent'] else 'no'} |",
        f"| Accessibility Wording | {'pass' if a11y['accessible'] else 'needs_fix'} |",
        "",
        "## Copy Findings",
    ]
    all_findings = audit["findings"] + a11y["findings"]
    if all_findings:
        for f in all_findings:
            lines.append(f"- **[{f['severity'].upper()}]** `{f['id']}` (`{f['rule']}`): {f['detail']}")
    else:
        lines.append("- No microcopy or accessibility wording issues found.")

    if tone["issues"]:
        lines.extend(["", "## Tone Consistency"])
        for t in tone["issues"]:
            lines.append(f"- **[{t['severity'].upper()}]** `{t['rule']}`: {t['detail']}")

    if rewrites["suggestions"]:
        lines.extend(["", "## Bilingual Rewrite Suggestions"])
        for s in rewrites["suggestions"]:
            lines.append(f"- `{s['id']}` (`{s['original']}`): EN: {s['suggestion_en']} | ZH: {s['suggestion_zh']}")

    return {
        "markdown": "\n".join(lines) + "\n",
        "audit": audit,
        "tone": tone,
        "a11y": a11y,
        "rewrites": rewrites,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_microcopy":
            result = audit_microcopy(payload["entries"])
        elif name == "check_tone_consistency":
            result = check_tone_consistency(payload["entries"])
        elif name == "check_a11y_wording":
            result = check_a11y_wording(payload["entries"])
        elif name == "suggest_rewrites":
            result = suggest_rewrites(payload["entries"])
        elif name == "render_copy_audit_report":
            result = render_copy_audit_report(payload["entries"], str(payload.get("title", "UX Copy & Accessibility Audit")))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="UX microcopy and accessibility wording auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
