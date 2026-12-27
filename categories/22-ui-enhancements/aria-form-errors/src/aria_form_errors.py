"""Pure-stdlib accessible form error-summary and field ARIA wiring auditor."""

from __future__ import annotations

import argparse
import html
from html.parser import HTMLParser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-aria-form-errors"

_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_form_error_wiring",
        "description": "Audit aria-invalid controls and aria-describedby error text references in HTML forms.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_error_summary",
        "description": "Audit a top-level form error summary for focusability and valid #field-id links.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "render_error_summary_html",
        "description": "Render a zero-CDN WCAG-compliant HTML error summary box with field anchor links.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "errors": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Please fix the following errors"},
            },
            "required": ["errors"],
        },
    },
    {
        "name": "generate_form_error_report",
        "description": "Run both field error-wiring and error-summary audits and compute an aggregate score.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
]


class _Node:
    def __init__(self, tag: str, attrs: dict[str, str]) -> None:
        self.tag = tag
        self.attrs = attrs
        self.children: list[_Node] = []
        self.text_parts: list[str] = []

    def all_nodes(self) -> list[_Node]:
        out = [self]
        for ch in self.children:
            out.extend(ch.all_nodes())
        return out

    def text_content(self) -> str:
        parts = list(self.text_parts)
        for ch in self.children:
            parts.append(ch.text_content())
        return " ".join(p.strip() for p in parts if p.strip())


class _DOMParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.root = _Node("root", {})
        self.stack: list[_Node] = [self.root]
        self.by_id: dict[str, _Node] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        amap = {k.lower(): ("" if v is None else v) for k, v in attrs}
        node = _Node(t, amap)
        nid = amap.get("id", "").strip()
        if nid:
            self.by_id[nid] = node
        self.stack[-1].children.append(node)
        if t not in _VOID_TAGS:
            self.stack.append(node)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        for idx in range(len(self.stack) - 1, 0, -1):
            if self.stack[idx].tag == t:
                del self.stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.stack[-1].text_parts.append(data)


def _parse(markup: str) -> _DOMParser:
    if not isinstance(markup, str) or not markup.strip():
        raise ValueError("html must be a non-empty string")
    parser = _DOMParser()
    parser.feed(markup)
    return parser


def _issue(issues: list[dict[str, str]], severity: str, rule: str, target: str, en: str, zh: str) -> None:
    issues.append({"severity": severity, "rule": rule, "target": target, "message_en": en, "message_zh": zh})


def audit_form_error_wiring(markup: str) -> dict[str, Any]:
    """Audit aria-invalid field controls and linked error messages."""
    dom = _parse(markup)
    issues: list[dict[str, str]] = []
    controls = [n for n in dom.root.all_nodes() if n.tag in {"input", "select", "textarea"}]
    invalid_count = 0

    for ctrl in controls:
        cid = ctrl.attrs.get("id") or ctrl.attrs.get("name") or ctrl.tag
        if "required" in ctrl.attrs and ctrl.attrs.get("aria-required") == "false":
            _issue(issues, "warning", "required-conflict", cid, "Control has both required and aria-required='false'.", "控件同时设置了 required 与 aria-required='false'。")
        if ctrl.attrs.get("aria-invalid", "").lower() == "true":
            invalid_count += 1
            desc = ctrl.attrs.get("aria-describedby", "").strip()
            if not desc:
                _issue(
                    issues,
                    "error",
                    "invalid-missing-describedby",
                    cid,
                    "Invalid control (aria-invalid='true') must link to an error message via aria-describedby.",
                    "校验失败控件（aria-invalid='true'）必须通过 aria-describedby 关联错误提示。",
                )
            else:
                refs = desc.split()
                missing = [r for r in refs if r not in dom.by_id]
                if missing:
                    _issue(
                        issues,
                        "error",
                        "invalid-broken-describedby",
                        cid,
                        f"aria-describedby references missing element id(s): {', '.join(missing)}.",
                        f"aria-describedby 引用了不存在的元素 ID：{', '.join(missing)}。",
                    )
                else:
                    empty_refs = [r for r in refs if not dom.by_id[r].text_content()]
                    if empty_refs:
                        _issue(
                            issues,
                            "warning",
                            "empty-error-message",
                            cid,
                            f"Linked error element(s) are empty: {', '.join(empty_refs)}.",
                            f"关联的错误提示元素内容为空：{', '.join(empty_refs)}。",
                        )

    penalty = sum(20 if i["severity"] == "error" else 10 for i in issues)
    return {
        "control_count": len(controls),
        "invalid_control_count": invalid_count,
        "score": max(0, 100 - penalty),
        "passed": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_error_summary(markup: str) -> dict[str, Any]:
    """Audit top-level form error summary regions and #field-id anchor links."""
    dom = _parse(markup)
    issues: list[dict[str, str]] = []
    summaries = [
        n for n in dom.root.all_nodes()
        if n.attrs.get("role", "").lower() in {"alert", "region", "group"}
        and any(d.tag == "a" and d.attrs.get("href", "").startswith("#") for d in n.all_nodes())
    ]

    link_count = 0
    for idx, sm in enumerate(summaries, start=1):
        target = sm.attrs.get("id") or f"summary[{idx}]"
        if sm.attrs.get("tabindex") not in {"-1", "0"}:
            _issue(
                issues,
                "warning",
                "summary-not-focusable",
                target,
                "Add tabindex='-1' to the error summary so focus can move there on submit failure.",
                "建议为错误汇总区添加 tabindex='-1'，便于提交失败时程序化聚焦。",
            )
        for link in [d for d in sm.all_nodes() if d.tag == "a" and d.attrs.get("href", "").startswith("#")]:
            link_count += 1
            ref_id = link.attrs["href"][1:].strip()
            if not ref_id or ref_id not in dom.by_id:
                _issue(
                    issues,
                    "error",
                    "summary-broken-anchor",
                    target,
                    f"Error summary link '{link.attrs['href']}' does not match any existing field id.",
                    f"错误汇总区锚点 '{link.attrs['href']}' 未匹配到任何存在的字段 ID。",
                )

    penalty = sum(20 if i["severity"] == "error" else 10 for i in issues)
    return {
        "summary_count": len(summaries),
        "anchor_link_count": link_count,
        "score": max(0, 100 - penalty),
        "passed": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def render_error_summary_html(
    errors: list[dict[str, Any]],
    title: str = "Please fix the following errors",
) -> dict[str, Any]:
    """Render a zero-CDN WCAG-compliant HTML error summary box."""
    if not isinstance(errors, list) or not errors:
        raise ValueError("errors must be a non-empty list")
    items: list[str] = []
    for idx, err in enumerate(errors):
        if not isinstance(err, dict) or not err.get("field_id") or not err.get("message"):
            raise ValueError(f"Error entry at index {idx} must include 'field_id' and 'message'")
        fid = html.escape(str(err["field_id"]), quote=True)
        label = html.escape(str(err.get("label") or err["field_id"]))
        msg = html.escape(str(err["message"]))
        items.append(f'<li><a href="#{fid}">{label}: {msg}</a></li>')

    safe_title = html.escape(title)
    markup = (
        '<div id="error-summary" role="alert" aria-labelledby="error-summary-title" tabindex="-1" '
        'style="border:2px solid #b91c1c;background:#fef2f2;color:#7f1d1d;border-radius:8px;padding:16px;font-family:system-ui,sans-serif">'
        f'<h2 id="error-summary-title" style="margin:0 0 8px;font-size:16px">{safe_title}</h2>'
        f'<ul style="margin:0;padding-left:20px">{"".join(items)}</ul></div>'
    )
    return {
        "error_count": len(items),
        "html": markup,
    }


def generate_form_error_report(markup: str) -> dict[str, Any]:
    """Run field error-wiring and error-summary audits together."""
    w = audit_form_error_wiring(markup)
    s = audit_error_summary(markup)
    all_issues = w["issues"] + s["issues"]
    penalty = sum(20 if i["severity"] == "error" else 10 for i in all_issues)
    score = max(0, 100 - penalty)
    return {
        "invalid_control_count": w["invalid_control_count"],
        "summary_count": s["summary_count"],
        "score": score,
        "passed": score >= 80 and not any(i["severity"] == "error" for i in all_issues),
        "issue_count": len(all_issues),
        "issues": all_issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-aria-form-errors."""
    args = arguments or {}
    if name in {"audit_form_error_wiring", "audit_error_summary", "generate_form_error_report"}:
        if "html" not in args:
            raise ValueError("Missing required argument: html")
    if name == "audit_form_error_wiring":
        return audit_form_error_wiring(str(args["html"]))
    if name == "audit_error_summary":
        return audit_error_summary(str(args["html"]))
    if name == "render_error_summary_html":
        if "errors" not in args:
            raise ValueError("Missing required argument: errors")
        return render_error_summary_html(args["errors"], title=str(args.get("title", "Please fix the following errors")))
    if name == "generate_form_error_report":
        return generate_form_error_report(str(args["html"]))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Accessible Form Error-Summary & Field QA")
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
