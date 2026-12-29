"""Pure-stdlib empty-state coverage auditor, bilingual matrix compiler, and zero-CDN HTML previewer."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ui-empty-states"

REQUIRED_VARIANTS = ("first_run", "cleared", "filtered_empty", "error_empty")

_TEMPLATES: dict[str, dict[str, Any]] = {
    "first_run": {
        "color": "#2563eb",
        "svg": '<rect x="4" y="6" width="16" height="12" rx="2" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M12 9v6M9 12h6" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
        "en": ("No {name} yet", "Create your first {low} to get started.", "Create {low}"),
        "zh": ("还没有{zh}", "创建第一个{zh}即可开始使用。", "新建{zh}"),
    },
    "cleared": {
        "color": "#059669",
        "svg": '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M8 12l3 3 5-6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
        "en": ("All {low} cleared", "You're completely caught up. New {low} will appear here.", "Refresh"),
        "zh": ("{zh}已全部清空", "当前没有待处理内容，新的{zh}将自动显示在这里。", "刷新"),
    },
    "filtered_empty": {
        "color": "#0891b2",
        "svg": '<circle cx="11" cy="11" r="6" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M16 16l4 4" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
        "en": ("No matching {low}", "Try loosening your search terms or clearing active filters.", "Clear filters"),
        "zh": ("未找到匹配的{zh}", "试试调整关键词或重置筛选条件。", "重置筛选"),
    },
    "error_empty": {
        "color": "#b91c1c",
        "svg": '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M12 8v5M12 16h.01" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
        "en": ("Couldn't load {low}", "A temporary issue prevented {low} from loading. Please retry.", "Retry"),
        "zh": ("无法加载{zh}", "发生临时问题，请稍后重试。", "重试"),
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_empty_coverage",
        "description": "Audit app screens for missing empty-state variants and missing CTAs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "screens": {"type": "array", "items": {"type": "object"}},
                "required_variants": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["screens"],
        },
    },
    {
        "name": "compile_empty_matrix",
        "description": "Compile complete bilingual EN/ZH empty-state matrices across screens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "screens": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["screens"],
        },
    },
    {
        "name": "export_empty_matrix_md",
        "description": "Export a bilingual Markdown empty-state matrix table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "screens": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "UI Empty-State Matrix"},
            },
            "required": ["screens"],
        },
    },
    {
        "name": "render_empty_preview_html",
        "description": "Render a zero-CDN accessible HTML5 preview grid of empty-state cards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "screens": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Empty-State Preview"},
            },
            "required": ["screens"],
        },
    },
]


def audit_empty_coverage(
    screens: list[dict[str, Any]],
    required_variants: list[str] | None = None,
) -> dict[str, Any]:
    """Audit empty-state coverage across screens."""
    if not isinstance(screens, list) or not screens:
        raise ValueError("screens must be a non-empty list")
    req = list(required_variants) if required_variants else list(REQUIRED_VARIANTS)
    total_slots = len(screens) * len(req)
    covered_slots = 0
    gaps: list[dict[str, str]] = []

    for scr in screens:
        name = str(scr.get("name") or "Screen")
        states = scr.get("states") if isinstance(scr.get("states"), dict) else {}
        for var in req:
            entry = states.get(var)
            if not isinstance(entry, dict) or not str(entry.get("title", "")).strip():
                gaps.append({"screen": name, "variant": var, "rule": "missing-variant", "message": f"Screen '{name}' lacks '{var}' empty state."})
                continue
            covered_slots += 1
            if not str(entry.get("cta", "")).strip():
                gaps.append({"screen": name, "variant": var, "rule": "missing-cta", "message": f"'{name}/{var}' lacks a recovery/next-step CTA."})

    coverage_pct = round((covered_slots / total_slots) * 100.0, 1) if total_slots else 100.0
    return {
        "screen_count": len(screens),
        "total_slots": total_slots,
        "covered_slots": covered_slots,
        "coverage_pct": coverage_pct,
        "complete": len(gaps) == 0,
        "gap_count": len(gaps),
        "gaps": gaps,
    }


def compile_empty_matrix(screens: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate complete bilingual EN/ZH empty-state copy for each screen."""
    if not isinstance(screens, list) or not screens:
        raise ValueError("screens must be a non-empty list")
    out_screens: list[dict[str, Any]] = []

    for scr in screens:
        name = str(scr.get("name") or "Items").strip()
        zh = str(scr.get("name_zh") or name).strip()
        low = name.lower()
        states: dict[str, dict[str, Any]] = {}
        for var in REQUIRED_VARIANTS:
            tpl = _TEMPLATES[var]
            et, eb, ec = tpl["en"]
            zt, zb, zc = tpl["zh"]
            states[var] = {
                "color": tpl["color"],
                "en": {"title": et.format(name=name, low=low), "body": eb.format(name=name, low=low), "cta": ec.format(name=name, low=low)},
                "zh": {"title": zt.format(zh=zh), "body": zb.format(zh=zh), "cta": zc.format(zh=zh)},
            }
        out_screens.append({"name": name, "name_zh": zh, "states": states})

    return {
        "screen_count": len(out_screens),
        "variant_count": len(REQUIRED_VARIANTS),
        "total_states": len(out_screens) * len(REQUIRED_VARIANTS),
        "screens": out_screens,
    }


def export_empty_matrix_md(screens: list[dict[str, Any]], title: str = "UI Empty-State Matrix") -> dict[str, Any]:
    """Export bilingual Markdown empty-state matrix."""
    compiled = compile_empty_matrix(screens)
    lines = [
        f"# {title}",
        "",
        "| Screen | Variant | EN Title / CTA | ZH Title / CTA |",
        "| --- | --- | --- | --- |",
    ]
    for scr in compiled["screens"]:
        for var, entry in scr["states"].items():
            en_c = f"**{entry['en']['title']}** (`{entry['en']['cta']}`)"
            zh_c = f"**{entry['zh']['title']}** (`{entry['zh']['cta']}`)"
            lines.append(f"| {scr['name']} | `{var}` | {en_c} | {zh_c} |")
    return {
        "total_states": compiled["total_states"],
        "markdown": "\n".join(lines),
    }


def render_empty_preview_html(screens: list[dict[str, Any]], title: str = "Empty-State Preview") -> dict[str, Any]:
    """Render a zero-CDN accessible HTML5 preview grid of empty-state cards."""
    compiled = compile_empty_matrix(screens)
    cards: list[str] = []
    for scr in compiled["screens"]:
        for var, entry in scr["states"].items():
            color = entry["color"]
            svg_body = _TEMPLATES[var]["svg"]
            cards.append(
                f'<article class="card" role="status">'
                f'<div class="head"><svg width="32" height="32" viewBox="0 0 24 24" aria-hidden="true" style="color:{color}">{svg_body}</svg>'
                f'<span class="tag" style="color:{color};border-color:{color}">{html.escape(scr["name"])} · {html.escape(var)}</span></div>'
                f'<h3>{html.escape(entry["en"]["title"])}</h3>'
                f'<p>{html.escape(entry["en"]["body"])}</p>'
                f'<p class="zh">{html.escape(entry["zh"]["title"])} — {html.escape(entry["zh"]["body"])}</p>'
                f'<button type="button" style="background:{color};border-color:{color}">{html.escape(entry["en"]["cta"])} / {html.escape(entry["zh"]["cta"])}</button>'
                "</article>"
            )
    safe_title = html.escape(title)
    page = (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{safe_title}</title>"
        "<style>"
        "body{font-family:system-ui,-apple-system,sans-serif;background:#f8fafc;color:#0f172a;margin:0;padding:24px}"
        "main{max-width:1100px;margin:0 auto}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px}"
        ".card{background:#fff;border:1px solid #cbd5e1;border-radius:10px;padding:16px;display:flex;flex-direction:column;gap:8px}"
        ".head{display:flex;justify-content:space-between;align-items:center}.tag{font-size:11px;font-family:monospace;padding:2px 8px;border:1px solid;border-radius:999px}"
        "h3{margin:0;font-size:15px}p{margin:0;font-size:13px;color:#475569}.zh{border-top:1px dashed #e2e8f0;padding-top:6px}"
        "button{align-self:flex-start;padding:6px 12px;border-radius:6px;border:1px solid;color:#fff;font-size:12px;font-weight:600;cursor:pointer}"
        "</style></head><body><main>"
        f"<h1>{safe_title}</h1><div class=\"grid\">{''.join(cards)}</div></main></body></html>"
    )
    return {
        "card_count": len(cards),
        "html": page,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-ui-empty-states."""
    args = arguments or {}
    if name == "audit_empty_coverage":
        if "screens" not in args:
            raise ValueError("Missing required argument: screens")
        return audit_empty_coverage(args["screens"], required_variants=args.get("required_variants"))
    if name == "compile_empty_matrix":
        if "screens" not in args:
            raise ValueError("Missing required argument: screens")
        return compile_empty_matrix(args["screens"])
    if name == "export_empty_matrix_md":
        if "screens" not in args:
            raise ValueError("Missing required argument: screens")
        return export_empty_matrix_md(args["screens"], title=str(args.get("title", "UI Empty-State Matrix")))
    if name == "render_empty_preview_html":
        if "screens" not in args:
            raise ValueError("Missing required argument: screens")
        return render_empty_preview_html(args["screens"], title=str(args.get("title", "Empty-State Preview")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Zero-Data, First-Run & Search-Miss Matrix")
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
