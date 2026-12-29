"""Pure-stdlib bilingual UI error-state catalog auditor, resolver, and MD/HTML exporter."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ux-error-catalog"

DEFAULT_CATALOG: list[dict[str, Any]] = [
    {
        "code": "ERR_NETWORK",
        "severity": "warning",
        "retryable": True,
        "title_en": "Connection interrupted",
        "cause_en": "Unable to reach the service over your current network.",
        "action_en": "Check connectivity and retry.",
        "title_zh": "网络连接中断",
        "cause_zh": "当前网络暂时无法连接到服务。",
        "action_zh": "请检查网络后重试。",
        "support_ref": "NET-101",
    },
    {
        "code": "ERR_TIMEOUT",
        "severity": "warning",
        "retryable": True,
        "title_en": "Request timed out",
        "cause_en": "The operation took longer than expected to respond.",
        "action_en": "Retry the action in a moment.",
        "title_zh": "请求超时",
        "cause_zh": "操作响应时间超出预期。",
        "action_zh": "请稍后重试。",
        "support_ref": "NET-104",
    },
    {
        "code": "ERR_AUTH",
        "severity": "error",
        "retryable": False,
        "title_en": "Session expired",
        "cause_en": "Your sign-in session is no longer valid.",
        "action_en": "Sign in again to continue.",
        "title_zh": "登录已过期",
        "cause_zh": "当前登录会话已失效。",
        "action_zh": "请重新登录后继续。",
        "support_ref": "AUTH-201",
    },
    {
        "code": "ERR_RATE_LIMIT",
        "severity": "warning",
        "retryable": True,
        "title_en": "Rate limit reached",
        "cause_en": "The request quota for this window has been reached.",
        "action_en": "Wait briefly and try again.",
        "title_zh": "请求过于频繁",
        "cause_zh": "当前时间窗口的请求额度已达上限。",
        "action_zh": "请稍候片刻再试。",
        "support_ref": "LIM-429",
    },
    {
        "code": "ERR_INTERNAL",
        "severity": "critical",
        "retryable": False,
        "title_en": "Temporary service issue",
        "cause_en": "An unexpected issue prevented the request from completing.",
        "action_en": "Contact support with the reference code.",
        "title_zh": "服务暂时异常",
        "cause_zh": "发生意外状况，未能完成当前操作。",
        "action_zh": "请携带参考编号联系支持团队。",
        "support_ref": "SYS-500",
    },
]

_BLAME_RE = r"\byou (?:broke|caused|messed up|failed|entered wrong)\b|user error|你的错误|你操作失误"
_JARGON_RE = r"\b(?:traceback|stack ?trace|nullpointer|segfault|unhandled exception|syntaxerror)\b|空指针|堆栈"

_SEVERITY_COLORS = {
    "info": "#2563eb",
    "warning": "#b45309",
    "error": "#b91c1c",
    "critical": "#7f1d1d",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_error_catalog",
        "description": "Audit bilingual UI error-state entries for tone, recovery actions, and completeness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "resolve_error_state",
        "description": "Resolve an error code to localized ARIA-ready UI banner copy with safe fallback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "locale": {"type": "string", "enum": ["en", "zh"], "default": "en"},
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["code"],
        },
    },
    {
        "name": "export_error_matrix_md",
        "description": "Export an error-state catalog as a bilingual Markdown matrix table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "UI Error-State Matrix"},
                "entries": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
    {
        "name": "render_error_catalog_html",
        "description": "Render a zero-CDN accessible HTML5 reference guide for UI error states.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "UI Error-State Reference"},
                "entries": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
]


def _add_issue(issues: list[dict[str, str]], severity: str, rule: str, code: str, message: str) -> None:
    issues.append({"severity": severity, "rule": rule, "code": code, "message": message})


def audit_error_catalog(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit a UI error-state catalog for clarity, parity, tone, and support-ref hygiene."""
    if not isinstance(entries, list) or not entries:
        raise ValueError("entries must be a non-empty list")
    seen_codes: set[str] = set()
    issues: list[dict[str, str]] = []

    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict) or not entry.get("code"):
            _add_issue(issues, "error", "missing-code", f"index:{idx}", "Entry must include a non-empty 'code'.")
            continue
        code = str(entry["code"]).strip()
        if code in seen_codes:
            _add_issue(issues, "error", "duplicate-code", code, f"Duplicate error code '{code}'.")
        seen_codes.add(code)

        for field in ("title_en", "cause_en", "action_en"):
            if not str(entry.get(field, "")).strip():
                _add_issue(issues, "error", "missing-en-field", code, f"Missing required field '{field}'.")
        for field in ("title_zh", "cause_zh", "action_zh"):
            if not str(entry.get(field, "")).strip():
                _add_issue(issues, "warning", "missing-zh-field", code, f"Missing localized field '{field}'.")

        combined = " ".join(str(entry.get(f, "")) for f in ("title_en", "cause_en", "action_en", "title_zh", "cause_zh", "action_zh"))
        if re.search(_BLAME_RE, combined.lower()):
            _add_issue(issues, "error", "blaming-tone", code, "Error copy uses blaming phrasing toward the user.")
        if re.search(_JARGON_RE, combined.lower()):
            _add_issue(issues, "warning", "raw-jargon", code, "Remove internal stack/exception jargon from UI copy.")

        sev = str(entry.get("severity", "warning")).lower()
        if sev in {"error", "critical"} and not bool(entry.get("retryable", False)) and not str(entry.get("support_ref", "")).strip():
            _add_issue(issues, "warning", "missing-support-ref", code, "Non-retryable error/critical state should expose a support_ref code.")

    penalty = sum(20 if i["severity"] == "error" else 8 for i in issues)
    return {
        "entry_count": len(entries),
        "score": max(0, 100 - penalty),
        "healthy": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def resolve_error_state(
    code: str,
    locale: str = "en",
    entries: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Look up an error code and return ARIA-ready localized banner payload."""
    if locale not in {"en", "zh"}:
        raise ValueError("locale must be 'en' or 'zh'")
    catalog = entries if entries is not None else DEFAULT_CATALOG
    target = code.strip().upper()
    match = next((e for e in catalog if str(e.get("code", "")).strip().upper() == target), None)
    is_fallback = False
    if match is None:
        is_fallback = True
        match = {
            "code": target or "ERR_UNKNOWN",
            "severity": "error",
            "retryable": True,
            "title_en": "Something went wrong",
            "cause_en": "We could not complete your request.",
            "action_en": "Please try again or contact support.",
            "title_zh": "操作未能完成",
            "cause_zh": "处理请求时发生未知问题。",
            "action_zh": "请稍后重试或联系支持团队。",
            "support_ref": "GEN-000",
        }
    sev = str(match.get("severity", "error")).lower()
    return {
        "code": match["code"],
        "is_fallback": is_fallback,
        "severity": sev,
        "retryable": bool(match.get("retryable", False)),
        "role": "alert" if sev in {"error", "critical"} else "status",
        "aria_live": "assertive" if sev in {"error", "critical"} else "polite",
        "title": match.get(f"title_{locale}") or match.get("title_en", ""),
        "cause": match.get(f"cause_{locale}") or match.get("cause_en", ""),
        "action": match.get(f"action_{locale}") or match.get("action_en", ""),
        "support_ref": match.get("support_ref"),
    }


def export_error_matrix_md(
    title: str = "UI Error-State Matrix",
    entries: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Export error-state catalog as a bilingual Markdown matrix."""
    catalog = entries if entries is not None else DEFAULT_CATALOG
    lines = [
        f"# {title}",
        "",
        "| Code | Severity | Retry | EN Title & Action | ZH Title & Action | Ref |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for e in catalog:
        retry = "yes" if e.get("retryable") else "no"
        en_cell = f"**{e.get('title_en', '')}** — {e.get('action_en', '')}"
        zh_cell = f"**{e.get('title_zh', '')}** — {e.get('action_zh', '')}"
        ref = e.get("support_ref") or "-"
        lines.append(f"| `{e.get('code', '')}` | {e.get('severity', 'warning')} | {retry} | {en_cell} | {zh_cell} | `{ref}` |")
    return {
        "entry_count": len(catalog),
        "markdown": "\n".join(lines),
    }


def render_error_catalog_html(
    title: str = "UI Error-State Reference",
    entries: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Render a zero-CDN accessible HTML5 error-state reference guide."""
    catalog = entries if entries is not None else DEFAULT_CATALOG
    cards: list[str] = []
    for e in catalog:
        sev = str(e.get("severity", "warning")).lower()
        color = _SEVERITY_COLORS.get(sev, "#475569")
        role = "alert" if sev in {"error", "critical"} else "status"
        ref = html.escape(str(e.get("support_ref") or "N/A"))
        cards.append(
            f'<article class="card" role="{role}" style="border-left:4px solid {color}">'
            f'<header><code>{html.escape(str(e.get("code", "")))}</code>'
            f'<span class="badge" style="background:{color}">{html.escape(sev)}</span></header>'
            f'<h2>{html.escape(str(e.get("title_en", "")))}</h2>'
            f'<p>{html.escape(str(e.get("cause_en", "")))} <strong>{html.escape(str(e.get("action_en", "")))}</strong></p>'
            f'<p class="zh">{html.escape(str(e.get("title_zh", "")))} — {html.escape(str(e.get("cause_zh", "")))} '
            f'<strong>{html.escape(str(e.get("action_zh", "")))}</strong></p>'
            f'<footer>Ref: <code>{ref}</code></footer></article>'
        )
    safe_title = html.escape(title)
    page = (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{safe_title}</title>"
        "<style>"
        "body{font-family:system-ui,-apple-system,sans-serif;background:#f8fafc;color:#0f172a;margin:0;padding:24px}"
        "main{max-width:980px;margin:0 auto}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}"
        ".card{background:#fff;border:1px solid #cbd5e1;border-radius:8px;padding:16px}"
        "header{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px}"
        ".badge{color:#fff;font-size:11px;padding:2px 8px;border-radius:999px;font-weight:600}"
        "h2{margin:4px 0;font-size:16px}p{margin:6px 0;font-size:13px;color:#334155}"
        ".zh{border-top:1px dashed #e2e8f0;padding-top:6px;color:#475569}"
        "footer{margin-top:8px;font-size:11px;color:#64748b}"
        "</style></head><body><main>"
        f"<h1>{safe_title}</h1><div class=\"grid\">{''.join(cards)}</div></main></body></html>"
    )
    return {
        "entry_count": len(catalog),
        "html": page,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-ux-error-catalog."""
    args = arguments or {}
    if name == "audit_error_catalog":
        if "entries" not in args:
            raise ValueError("Missing required argument: entries")
        return audit_error_catalog(args["entries"])
    if name == "resolve_error_state":
        if "code" not in args:
            raise ValueError("Missing required argument: code")
        return resolve_error_state(str(args["code"]), locale=str(args.get("locale", "en")), entries=args.get("entries"))
    if name == "export_error_matrix_md":
        return export_error_matrix_md(title=str(args.get("title", "UI Error-State Matrix")), entries=args.get("entries"))
    if name == "render_error_catalog_html":
        return render_error_catalog_html(title=str(args.get("title", "UI Error-State Reference")), entries=args.get("entries"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Actionable UI Error-State & Recovery Matrix")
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
