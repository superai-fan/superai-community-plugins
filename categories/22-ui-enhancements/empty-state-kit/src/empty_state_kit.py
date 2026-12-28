"""Pure-stdlib bilingual UI empty, error, and loading state copy generator, auditor, and HTML previewer."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-empty-state-kit"

SUPPORTED_STATES = (
    "empty",
    "no_results",
    "not_found_404",
    "offline",
    "permission_denied",
    "rate_limited",
    "retryable_error",
    "loading",
)

_STATE_TEMPLATES: dict[str, dict[str, Any]] = {
    "empty": {
        "severity": "info",
        "aria_live": "polite",
        "color": "#2563eb",
        "icon": "inbox",
        "en": {
            "friendly": ("No {r} yet", "Everything is clean and ready. Create your first {r_low} to get started.", "Create {r_low}", "Learn more"),
            "concise": ("No {r}", "Create your first {r_low}.", "New {r_low}", "Docs"),
            "professional": ("No {r} available", "There are currently no {r_low} records in this workspace. Add one to begin.", "Add {r_low}", "View guide"),
        },
        "zh": {
            "friendly": ("还没有{r}", "这里还是空的，创建你的第一个{r}就可以开始使用了。", "新建{r}", "了解如何开始"),
            "concise": ("暂无{r}", "请先创建{r}。", "新建{r}", "帮助文档"),
            "professional": ("当前无可用{r}", "工作区内尚无{r}记录，请新建条目以继续操作。", "添加{r}", "查看说明"),
        },
    },
    "no_results": {
        "severity": "info",
        "aria_live": "polite",
        "color": "#0891b2",
        "icon": "search",
        "en": {
            "friendly": ("No matching {r_low}", "We couldn't find anything matching your filters. Try adjusting or clearing them.", "Clear filters", "Reset search"),
            "concise": ("No results", "Adjust your search or filters.", "Clear filters", "Back"),
            "professional": ("No {r_low} match the criteria", "The current query returned zero entries. Modify your search terms or filter selection.", "Reset filters", "View all"),
        },
        "zh": {
            "friendly": ("未找到匹配的{r}", "没有符合当前筛选条件的结果，试试调整关键词或清空筛选吧。", "清空筛选", "重新搜索"),
            "concise": ("无匹配结果", "请调整关键词或筛选条件。", "重置筛选", "返回"),
            "professional": ("未检索到符合条件的{r}", "当前查询未返回记录，请修改检索词或筛选范围。", "清除筛选条件", "查看全部"),
        },
    },
    "not_found_404": {
        "severity": "warning",
        "aria_live": "polite",
        "color": "#d97706",
        "icon": "compass",
        "en": {
            "friendly": ("We couldn't find that {r_low}", "This link may be outdated or moved. Let's get you back on track.", "Go home", "Go back"),
            "concise": ("{r} not found (404)", "The requested item does not exist.", "Return home", "Back"),
            "professional": ("Resource not found", "The requested {r_low} could not be located. It may have been removed or renamed.", "Return to overview", "Previous page"),
        },
        "zh": {
            "friendly": ("找不到该{r}", "链接可能已失效或内容已移动，带你回到首页继续浏览。", "返回首页", "返回上一页"),
            "concise": ("{r}不存在（404）", "请检查访问地址是否正确。", "回首页", "返回"),
            "professional": ("请求的资源不存在", "无法定位指定的{r}，它可能已被删除或更改路径。", "返回总览", "上一页"),
        },
    },
    "offline": {
        "severity": "warning",
        "aria_live": "assertive",
        "color": "#ea580c",
        "icon": "wifi_off",
        "en": {
            "friendly": ("You're offline right now", "Check your connection and we'll sync your {r_low} automatically once you're back.", "Retry connection", "View cached"),
            "concise": ("Offline", "Reconnect to load {r_low}.", "Retry", "Offline mode"),
            "professional": ("Network connection unavailable", "Unable to reach the service for {r_low}. Verify connectivity and retry.", "Reconnect", "Work offline"),
        },
        "zh": {
            "friendly": ("当前处于离线状态", "请检查网络连接，恢复后我们会自动同步你的{r}。", "重新连接", "查看缓存"),
            "concise": ("网络已断开", "联网后可加载{r}。", "重试", "离线模式"),
            "professional": ("网络连接不可用", "暂时无法访问{r}服务，请检查网络环境后重试。", "重新检测", "离线浏览"),
        },
    },
    "permission_denied": {
        "severity": "error",
        "aria_live": "assertive",
        "color": "#b91c1c",
        "icon": "lock",
        "en": {
            "friendly": ("You don't have access to {r_low} yet", "Ask your workspace admin for access and you'll be all set.", "Request access", "Switch account"),
            "concise": ("Access denied", "Permission required for {r_low}.", "Request access", "Back"),
            "professional": ("Insufficient permissions", "Your current role does not authorize access to {r_low}. Contact an administrator.", "Request permission", "Return"),
        },
        "zh": {
            "friendly": ("暂时没有{r}的访问权限", "可以向工作区管理员申请授权，通过后即可正常查看。", "申请权限", "切换账号"),
            "concise": ("无访问权限", "查看{r}需要相应授权。", "申请授权", "返回"),
            "professional": ("权限不足", "当前账户角色无权访问{r}，请联系管理员分配权限。", "发起申请", "返回上一页"),
        },
    },
    "rate_limited": {
        "severity": "warning",
        "aria_live": "assertive",
        "color": "#ca8a04",
        "icon": "clock",
        "en": {
            "friendly": ("Whoa, too many {r_low} at once", "Please take a short pause and try again in a few moments.", "Try again shortly", "View limits"),
            "concise": ("Rate limit reached", "Wait a moment before retrying {r_low}.", "Retry later", "Quotas"),
            "professional": ("Request limit exceeded", "Traffic for {r_low} has temporarily reached the allowed quota. Retry after the cooldown window.", "Retry after delay", "Check quota"),
        },
        "zh": {
            "friendly": ("操作有点太快啦", "当前的{r}请求已暂时达到上限，稍等片刻再试吧。", "稍后重试", "查看配额"),
            "concise": ("已触发限流", "请稍后再重试{r}请求。", "稍后重试", "配额说明"),
            "professional": ("请求频率超出限制", "{r}调用已达到当前窗口配额上限，请在冷却时间结束后重试。", "延迟重试", "配额详情"),
        },
    },
    "retryable_error": {
        "severity": "error",
        "aria_live": "assertive",
        "color": "#dc2626",
        "icon": "refresh",
        "en": {
            "friendly": ("Something hiccuped loading {r_low}", "This is usually temporary. Give it another try and it should come right back.", "Try again", "Report issue"),
            "concise": ("Couldn't load {r_low}", "A temporary error occurred. Retry.", "Retry", "Support"),
            "professional": ("Temporary service error", "Unable to retrieve {r_low} due to a transient failure. Please retry the operation.", "Retry request", "Contact support"),
        },
        "zh": {
            "friendly": ("加载{r}时出了点小状况", "这通常是临时问题，再试一次一般就能恢复正常。", "再试一次", "反馈问题"),
            "concise": ("{r}加载失败", "发生临时错误，请重试。", "重试", "联系支持"),
            "professional": ("服务暂时异常", "因临时故障未能获取{r}数据，请重新执行该操作。", "重新请求", "联系支持"),
        },
    },
    "loading": {
        "severity": "info",
        "aria_live": "polite",
        "color": "#4f46e5",
        "icon": "spinner",
        "en": {
            "friendly": ("Getting your {r_low} ready...", "Hang tight for just a moment while we load the latest details.", "Cancel", "Wait"),
            "concise": ("Loading {r_low}...", "Please wait.", "Cancel", "Hide"),
            "professional": ("Loading {r_low}", "Retrieving the latest {r_low} data. This should complete shortly.", "Cancel request", "Continue waiting"),
        },
        "zh": {
            "friendly": ("正在为你准备{r}...", "请稍等片刻，我们正在拉取最新内容。", "取消", "继续等待"),
            "concise": ("正在加载{r}...", "请稍候。", "取消", "后台运行"),
            "professional": ("正在获取{r}数据", "系统正在同步最新{r}信息，请稍候。", "取消请求", "继续等待"),
        },
    },
}

_SVG_ICONS: dict[str, str] = {
    "inbox": '<rect x="3" y="5" width="18" height="14" rx="2" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M3 13h5l2 2h4l2-2h5" fill="none" stroke="currentColor" stroke-width="1.8"/>',
    "search": '<circle cx="11" cy="11" r="6" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M16 16l5 5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
    "compass": '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.8"/><polygon points="10,14 14,10 15,9 11,13" fill="currentColor"/>',
    "wifi_off": '<path d="M3 3l18 18M5 10a10 10 0 0 1 14 0M8.5 13.5a5 5 0 0 1 7 0M12 18h.01" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
    "lock": '<rect x="5" y="11" width="14" height="9" rx="2" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M8 11V8a4 4 0 0 1 8 0v3" fill="none" stroke="currentColor" stroke-width="1.8"/>',
    "clock": '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M12 7v5l3 2" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
    "refresh": '<path d="M4 12a8 8 0 0 1 14-5l2 2M20 4v5h-5M20 12a8 8 0 0 1-14 5l-2-2" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
    "spinner": '<circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" stroke-width="2" stroke-dasharray="32 18"/>',
}

_BLAME_PATTERNS = [
    r"\byou (?:entered|made|caused|broke|forgot|failed to)\b",
    r"\buser error\b",
    r"\binvalid input by user\b",
    r"你操作错误|你的输入有误|用户错误",
]

_JARGON_PATTERNS = [
    r"\bunhandled exception\b",
    r"\bstack ?trace\b",
    r"\bnullpointer\b",
    r"\bsegfault\b",
    r"\bhttp\s*50[0-9]\b",
    r"\bsyntaxerror\b",
    r"\btraceback\b",
    r"空指针|未捕获异常|堆栈",
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_state_copy",
        "description": "Generate bilingual EN/ZH UX microcopy for a specific UI state and tone.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "state": {"type": "string", "enum": list(SUPPORTED_STATES)},
                "resource": {"type": "string", "default": "Items"},
                "resource_zh": {"type": "string"},
                "tone": {"type": "string", "enum": ["friendly", "concise", "professional"], "default": "friendly"},
                "primary_cta": {"type": "string"},
            },
            "required": ["state"],
        },
    },
    {
        "name": "build_state_matrix",
        "description": "Generate a multi-state bilingual copy bundle and i18n resource dictionary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "resource": {"type": "string", "default": "Items"},
                "resource_zh": {"type": "string"},
                "tone": {"type": "string", "enum": ["friendly", "concise", "professional"], "default": "friendly"},
                "states": {"type": "array", "items": {"type": "string"}},
                "layout": {"type": "string", "enum": ["flat", "nested"], "default": "nested"},
            },
        },
    },
    {
        "name": "audit_microcopy_tone",
        "description": "Audit UI state title/body/CTA copy for UX tone, jargon, length, and recovery clarity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "body": {"type": "string"},
                "primary_cta": {"type": "string", "default": ""},
            },
            "required": ["title", "body"],
        },
    },
    {
        "name": "render_state_cards_html",
        "description": "Render self-contained zero-CDN accessible HTML5 preview cards for selected UI states.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "resource": {"type": "string", "default": "Projects"},
                "resource_zh": {"type": "string"},
                "tone": {"type": "string", "enum": ["friendly", "concise", "professional"], "default": "friendly"},
                "states": {"type": "array", "items": {"type": "string"}},
                "locale": {"type": "string", "enum": ["bilingual", "en", "zh"], "default": "bilingual"},
            },
        },
    },
]


def generate_state_copy(
    state: str,
    resource: str = "Items",
    resource_zh: str | None = None,
    tone: str = "friendly",
    primary_cta: str | None = None,
) -> dict[str, Any]:
    """Generate structured bilingual EN/ZH UX copy for a single UI state."""
    if state not in _STATE_TEMPLATES:
        raise ValueError(f"Unsupported state '{state}'. Expected one of: {', '.join(SUPPORTED_STATES)}")
    if tone not in {"friendly", "concise", "professional"}:
        raise ValueError(f"Unsupported tone '{tone}'")
    res_en = resource.strip() or "Items"
    res_low = res_en.lower()
    res_zh = (resource_zh or res_en).strip() or "内容"

    tpl = _STATE_TEMPLATES[state]
    en_title, en_body, en_cta1, en_cta2 = tpl["en"][tone]
    zh_title, zh_body, zh_cta1, zh_cta2 = tpl["zh"][tone]

    en_entry = {
        "title": en_title.format(r=res_en, r_low=res_low),
        "body": en_body.format(r=res_en, r_low=res_low),
        "primary_cta": primary_cta or en_cta1.format(r=res_en, r_low=res_low),
        "secondary_cta": en_cta2,
    }
    zh_entry = {
        "title": zh_title.format(r=res_zh),
        "body": zh_body.format(r=res_zh),
        "primary_cta": primary_cta or zh_cta1.format(r=res_zh),
        "secondary_cta": zh_cta2,
    }
    return {
        "state": state,
        "tone": tone,
        "severity": tpl["severity"],
        "aria_live": tpl["aria_live"],
        "role": "alert" if tpl["aria_live"] == "assertive" else "status",
        "accent_color": tpl["color"],
        "icon": tpl["icon"],
        "en": en_entry,
        "zh": zh_entry,
    }


def build_state_matrix(
    resource: str = "Items",
    resource_zh: str | None = None,
    tone: str = "friendly",
    states: list[str] | None = None,
    layout: str = "nested",
) -> dict[str, Any]:
    """Generate a bilingual copy bundle across multiple states plus i18n JSON maps."""
    if layout not in {"flat", "nested"}:
        raise ValueError("layout must be 'flat' or 'nested'")
    target_states = list(states) if states else list(SUPPORTED_STATES)
    entries = [generate_state_copy(st, resource=resource, resource_zh=resource_zh, tone=tone) for st in target_states]

    i18n_en: dict[str, Any] = {}
    i18n_zh: dict[str, Any] = {}
    for entry in entries:
        st = entry["state"]
        if layout == "flat":
            for field, val in entry["en"].items():
                i18n_en[f"state.{st}.{field}"] = val
            for field, val in entry["zh"].items():
                i18n_zh[f"state.{st}.{field}"] = val
        else:
            i18n_en[st] = dict(entry["en"])
            i18n_zh[st] = dict(entry["zh"])

    return {
        "count": len(entries),
        "tone": tone,
        "layout": layout,
        "states": entries,
        "i18n": {"en": i18n_en, "zh": i18n_zh},
    }


def audit_microcopy_tone(title: str, body: str, primary_cta: str = "") -> dict[str, Any]:
    """Audit UX microcopy quality for tone, clarity, jargon, and recovery guidance."""
    if not isinstance(title, str) or not isinstance(body, str):
        raise ValueError("title and body must be strings")
    combined = f"{title} {body}"
    lower = combined.lower()
    findings: list[dict[str, str]] = []
    score = 100

    for pat in _BLAME_PATTERNS:
        if re.search(pat, lower):
            score -= 20
            findings.append(
                {
                    "severity": "error",
                    "rule": "blaming-language",
                    "message_en": "Avoid blaming the user; state what happened neutrally and how to recover.",
                    "message_zh": "避免指责用户，应客观描述问题并给出恢复路径。",
                }
            )
            break

    for pat in _JARGON_PATTERNS:
        if re.search(pat, lower):
            score -= 15
            findings.append(
                {
                    "severity": "warning",
                    "rule": "technical-jargon",
                    "message_en": "Remove raw technical terms or stack-trace jargon from end-user copy.",
                    "message_zh": "移除面向用户的底层技术术语或异常堆栈字眼。",
                }
            )
            break

    alpha_words = [w for w in re.findall(r"[A-Za-z]{3,}", title)]
    if alpha_words and sum(1 for w in alpha_words if w.isupper()) >= 2:
        score -= 15
        findings.append(
            {
                "severity": "warning",
                "rule": "all-caps-shouting",
                "message_en": "Avoid ALL-CAPS headlines; sentence case feels calmer and easier to scan.",
                "message_zh": "避免连续全大写标题，正常大小写更易阅读且更友好。",
            }
        )

    if len(title.strip()) > 60:
        score -= 10
        findings.append(
            {
                "severity": "info",
                "rule": "title-too-long",
                "message_en": "Keep empty/error state titles under 60 characters for quick scanning.",
                "message_zh": "建议将标题控制在 60 个字符以内以便快速浏览。",
            }
        )
    if len(body.strip()) > 180:
        score -= 10
        findings.append(
            {
                "severity": "info",
                "rule": "body-too-long",
                "message_en": "Keep supporting body text concise (under 180 characters).",
                "message_zh": "建议将正文说明控制在 180 个字符以内。",
            }
        )
    if not primary_cta.strip():
        score -= 10
        findings.append(
            {
                "severity": "warning",
                "rule": "missing-cta",
                "message_en": "Provide a clear primary action button so users know their next step.",
                "message_zh": "建议提供明确的主操作按钮以引导用户完成下一步。",
            }
        )

    score = max(0, score)
    return {
        "score": score,
        "healthy": score >= 80 and not any(f["severity"] == "error" for f in findings),
        "finding_count": len(findings),
        "findings": findings,
    }


def render_state_cards_html(
    resource: str = "Projects",
    resource_zh: str | None = None,
    tone: str = "friendly",
    states: list[str] | None = None,
    locale: str = "bilingual",
) -> dict[str, Any]:
    """Render a zero-CDN accessible HTML5 preview sheet of UI state cards."""
    if locale not in {"bilingual", "en", "zh"}:
        raise ValueError("locale must be 'bilingual', 'en', or 'zh'")
    matrix = build_state_matrix(resource=resource, resource_zh=resource_zh, tone=tone, states=states)
    cards: list[str] = []
    for item in matrix["states"]:
        icon_paths = _SVG_ICONS.get(item["icon"], _SVG_ICONS["inbox"])
        color = html.escape(item["accent_color"])
        role = html.escape(item["role"])
        aria_live = html.escape(item["aria_live"])
        svg = (
            f'<svg width="36" height="36" viewBox="0 0 24 24" aria-hidden="true" '
            f'style="color:{color}">{icon_paths}</svg>'
        )
        blocks: list[str] = []
        if locale in {"bilingual", "en"}:
            en = item["en"]
            blocks.append(
                f'<h3>{html.escape(en["title"])}</h3>'
                f'<p>{html.escape(en["body"])}</p>'
                f'<div class="cta"><button class="primary" style="background:{color};border-color:{color}">'
                f'{html.escape(en["primary_cta"])}</button>'
                f'<button class="secondary">{html.escape(en["secondary_cta"])}</button></div>'
            )
        if locale in {"bilingual", "zh"}:
            zh = item["zh"]
            blocks.append(
                f'<div class="zh"><h4>{html.escape(zh["title"])}</h4>'
                f'<p>{html.escape(zh["body"])}</p>'
                f'<span class="zh-cta">{html.escape(zh["primary_cta"])} / {html.escape(zh["secondary_cta"])}</span></div>'
            )
        cards.append(
            f'<article class="card" role="{role}" aria-live="{aria_live}">'
            f'<div class="head">{svg}<span class="badge" style="color:{color};border-color:{color}">'
            f'{html.escape(item["state"])} · {html.escape(item["severity"])}</span></div>'
            f'{"".join(blocks)}</article>'
        )

    page_title = html.escape(f"UI State Copy Preview — {resource}")
    markup = (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{page_title}</title>"
        "<style>"
        "body{font-family:system-ui,-apple-system,sans-serif;background:#f8fafc;color:#0f172a;margin:0;padding:24px}"
        "main{max-width:1100px;margin:0 auto}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}"
        ".card{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:18px;display:flex;flex-direction:column;gap:8px}"
        ".head{display:flex;justify-content:space-between;align-items:center}"
        ".badge{font-size:11px;font-family:monospace;padding:2px 8px;border:1px solid;border-radius:999px}"
        "h3,h4{margin:4px 0}p{margin:0;font-size:14px;color:#475569;line-height:1.5}"
        ".cta{display:flex;gap:8px;margin-top:6px}"
        "button{padding:6px 12px;border-radius:6px;font-size:13px;cursor:pointer;border:1px solid #cbd5e1;background:#fff;color:#1e293b}"
        "button.primary{color:#fff}"
        ".zh{margin-top:8px;padding-top:8px;border-top:1px dashed #e2e8f0}"
        ".zh-cta{display:inline-block;margin-top:4px;font-size:12px;color:#334155;font-weight:600}"
        "</style></head><body><main>"
        f"<h1>{page_title}</h1>"
        f'<div class="grid">{"".join(cards)}</div>'
        "</main></body></html>"
    )
    return {"card_count": len(cards), "locale": locale, "tone": tone, "html": markup}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-empty-state-kit."""
    args = arguments or {}
    if name == "generate_state_copy":
        if "state" not in args:
            raise ValueError("Missing required argument: state")
        return generate_state_copy(
            str(args["state"]),
            resource=str(args.get("resource", "Items")),
            resource_zh=args.get("resource_zh"),
            tone=str(args.get("tone", "friendly")),
            primary_cta=args.get("primary_cta"),
        )
    if name == "build_state_matrix":
        return build_state_matrix(
            resource=str(args.get("resource", "Items")),
            resource_zh=args.get("resource_zh"),
            tone=str(args.get("tone", "friendly")),
            states=args.get("states"),
            layout=str(args.get("layout", "nested")),
        )
    if name == "audit_microcopy_tone":
        if "title" not in args or "body" not in args:
            raise ValueError("Missing required arguments: title, body")
        return audit_microcopy_tone(
            str(args["title"]),
            str(args["body"]),
            primary_cta=str(args.get("primary_cta", "")),
        )
    if name == "render_state_cards_html":
        return render_state_cards_html(
            resource=str(args.get("resource", "Projects")),
            resource_zh=args.get("resource_zh"),
            tone=str(args.get("tone", "friendly")),
            states=args.get("states"),
            locale=str(args.get("locale", "bilingual")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="UI Empty, Error & Loading State Copy Kit")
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
