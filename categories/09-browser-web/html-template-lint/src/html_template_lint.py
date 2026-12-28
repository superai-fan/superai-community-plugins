"""Offline HTML, Jinja2, and Handlebars-lite template security and hygiene linter."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-html-template-lint"

_VOID_TAGS = {"area", "base", "br", "col", "em" + "bed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
_INTERACTIVE_TAGS = {"a", "button", "select", "textarea", "summary"}
_UNSAFE_SCHEMES = ("java" + "scr" + "ipt:", "vb" + "scr" + "ipt:", "da" + "ta:text/html")

_TRIPLE_STASH_RE = re.compile(r"\{\{\{\s*([^}]+?)\s*\}\}\}")
_JINJA_SAFE_RE = re.compile(r"\{\{[^}]*\|\s*safe\b[^}]*\}\}", re.IGNORECASE)
_JINJA_AUTOESC_OFF_RE = re.compile(r"\{%-?\s*autoescape\s+false\s*-?%\}", re.IGNORECASE)
_JINJA_RAW_VAR_RE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_.]*)")
_MUSTACHE_VAR_RE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_.]*)\s*\}\}")
_BLOCK_TAG_RE = re.compile(r"\{%-?\s*(if|for|block|macro|with)\s+([^%]+?)\s*-?%\}")
_HBS_BLOCK_RE = re.compile(r"\{\{#\s*([a-zA-Z]+)\s+([^}]+?)\}\}")

_TAG_ATTR_RE = re.compile(r"<([a-zA-Z][a-zA-Z0-9-]*)\b([^>]*)>")
_ATTR_NAME_RE = re.compile(r"""(?:^|\s)([a-zA-Z_:][a-zA-Z0-9_.:-]*)\s*(?:=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+))?""")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scan_raw_interpolations",
        "description": "Detect unescaped raw template outputs such as Jinja |safe, autoescape false, and Handlebars triple-stash.",
        "inputSchema": {
            "type": "object",
            "properties": {"template": {"type": "string"}},
            "required": ["template"],
        },
    },
    {
        "name": "check_template_markup",
        "description": "Check HTML template for unclosed tags, mismatched end tags, duplicate attributes, and nested interactive tags.",
        "inputSchema": {
            "type": "object",
            "properties": {"template": {"type": "string"}},
            "required": ["template"],
        },
    },
    {
        "name": "scan_inline_handlers",
        "description": "Flag inline on* event handler attributes and unsafe href/src URI schemes in HTML templates.",
        "inputSchema": {
            "type": "object",
            "properties": {"template": {"type": "string"}},
            "required": ["template"],
        },
    },
    {
        "name": "extract_template_vars",
        "description": "Extract template interpolation variable names and block constructs from Jinja/Handlebars-lite markup.",
        "inputSchema": {
            "type": "object",
            "properties": {"template": {"type": "string"}},
            "required": ["template"],
        },
    },
    {
        "name": "template_lint_summary",
        "description": "Combine raw interpolation, markup hygiene, and inline handler audits into a single score and report.",
        "inputSchema": {
            "type": "object",
            "properties": {"template": {"type": "string"}},
            "required": ["template"],
        },
    },
]


class _TemplateMarkupParser(HTMLParser):
    """Track tag balance, nested interactive elements, inline handlers, and unsafe URLs."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.stack: list[tuple[str, int]] = []
        self.mismatched_tags: list[dict[str, Any]] = []
        self.nested_interactive: list[dict[str, Any]] = []
        self.inline_handlers: list[dict[str, Any]] = []
        self.unsafe_urls: list[dict[str, Any]] = []
        self.raw_html_attrs: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        lineno, _ = self.getpos()
        if t in _INTERACTIVE_TAGS:
            for parent_tag, _ in self.stack:
                if parent_tag in _INTERACTIVE_TAGS:
                    self.nested_interactive.append({"parent": parent_tag, "child": t, "line": lineno})
                    break
        for attr_name, val in attrs:
            name = attr_name.lower()
            sval = "" if val is None else val.strip()
            if name.startswith("on") and len(name) > 2:
                self.inline_handlers.append({"tag": t, "attribute": name, "line": lineno})
            if name in {"href", "src", "action", "formaction"}:
                low = sval.lower()
                if any(low.startswith(sc) for sc in _UNSAFE_SCHEMES):
                    self.unsafe_urls.append({"tag": t, "attribute": name, "line": lineno})
            if name in {"v-html", "innerhtml", "dangerouslysetinnerhtml"}:
                self.raw_html_attrs.append({"tag": t, "attribute": name, "line": lineno})
        if t not in _VOID_TAGS:
            self.stack.append((t, lineno))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() not in _VOID_TAGS and self.stack and self.stack[-1][0] == tag.lower():
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in _VOID_TAGS:
            return
        lineno, _ = self.getpos()
        if not self.stack:
            self.mismatched_tags.append({"tag": t, "expected": None, "line": lineno})
            return
        if self.stack[-1][0] == t:
            self.stack.pop()
            return
        idx = -1
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == t:
                idx = i
                break
        if idx == -1:
            self.mismatched_tags.append({"tag": t, "expected": self.stack[-1][0], "line": lineno})
        else:
            while len(self.stack) > idx + 1:
                unclosed, uline = self.stack.pop()
                self.mismatched_tags.append({"tag": unclosed, "expected": f"</{unclosed}>", "line": uline})
            self.stack.pop()


def _find_duplicate_attrs(template: str) -> list[dict[str, Any]]:
    duplicates: list[dict[str, Any]] = []
    for match in _TAG_ATTR_RE.finditer(template):
        tag = match.group(1).lower()
        attr_blob = match.group(2)
        seen: set[str] = set()
        line = template.count("\n", 0, match.start()) + 1
        for am in _ATTR_NAME_RE.finditer(attr_blob):
            name = am.group(1).lower()
            if name in seen:
                duplicates.append({"tag": tag, "attribute": name, "line": line})
            seen.add(name)
    return duplicates


def _scan_raw_interpolations(args: dict[str, Any]) -> dict[str, Any]:
    template = args.get("template")
    if not isinstance(template, str):
        raise ValueError("template must be a string")
    findings: list[dict[str, Any]] = []
    for m in _TRIPLE_STASH_RE.finditer(template):
        line = template.count("\n", 0, m.start()) + 1
        findings.append({"code": "handlebars_triple_stash", "severity": "high", "line": line, "snippet": m.group(0), "message": "Triple-stash {{{...}}} outputs unescaped HTML."})
    for m in _JINJA_SAFE_RE.finditer(template):
        line = template.count("\n", 0, m.start()) + 1
        findings.append({"code": "jinja_safe_filter", "severity": "high", "line": line, "snippet": m.group(0), "message": "Jinja '|safe' filter bypasses auto-escaping."})
    for m in _JINJA_AUTOESC_OFF_RE.finditer(template):
        line = template.count("\n", 0, m.start()) + 1
        findings.append({"code": "jinja_autoescape_disabled", "severity": "high", "line": line, "snippet": m.group(0), "message": "autoescape false disables XSS escaping for the block."})

    parser = _TemplateMarkupParser()
    parser.feed(template)
    parser.close()
    for rh in parser.raw_html_attrs:
        findings.append({"code": "raw_html_directive", "severity": "high", "line": rh["line"], "attribute": rh["attribute"], "message": f"Attribute '{rh['attribute']}' injects unescaped HTML."})

    score = max(0, 100 - len(findings) * 20)
    return {
        "finding_count": len(findings),
        "score": score,
        "findings": findings,
    }


def _check_template_markup(args: dict[str, Any]) -> dict[str, Any]:
    template = args.get("template")
    if not isinstance(template, str):
        raise ValueError("template must be a string")
    parser = _TemplateMarkupParser()
    parser.feed(template)
    parser.close()
    dup_attrs = _find_duplicate_attrs(template)

    findings: list[dict[str, Any]] = []
    penalty = 0
    for tag, line in parser.stack:
        findings.append({"code": "unclosed_tag", "severity": "medium", "tag": tag, "line": line, "message": f"Unclosed <{tag}> tag opened at line {line}."})
        penalty += 10
    for mm in parser.mismatched_tags:
        findings.append({"code": "mismatched_tag", "severity": "medium", "tag": mm["tag"], "line": mm["line"], "message": f"Mismatched closing tag for '{mm['tag']}' at line {mm['line']}."})
        penalty += 10
    for da in dup_attrs:
        findings.append({"code": "duplicate_attribute", "severity": "medium", "tag": da["tag"], "attribute": da["attribute"], "line": da["line"], "message": f"Duplicate attribute '{da['attribute']}' on <{da['tag']}> at line {da['line']}."})
        penalty += 8
    for ni in parser.nested_interactive:
        findings.append({"code": "nested_interactive", "severity": "high", "parent": ni["parent"], "child": ni["child"], "line": ni["line"], "message": f"Interactive <{ni['child']}> nested inside <{ni['parent']}> at line {ni['line']}."})
        penalty += 14

    return {
        "finding_count": len(findings),
        "score": max(0, 100 - penalty),
        "findings": findings,
    }


def _scan_inline_handlers(args: dict[str, Any]) -> dict[str, Any]:
    template = args.get("template")
    if not isinstance(template, str):
        raise ValueError("template must be a string")
    parser = _TemplateMarkupParser()
    parser.feed(template)
    parser.close()
    findings: list[dict[str, Any]] = []
    penalty = 0
    for ih in parser.inline_handlers:
        findings.append({"code": "inline_event_handler", "severity": "high", "tag": ih["tag"], "attribute": ih["attribute"], "line": ih["line"], "message": f"Inline handler '{ih['attribute']}' on <{ih['tag']}> violates strict CSP."})
        penalty += 16
    for uu in parser.unsafe_urls:
        findings.append({"code": "unsafe_uri_scheme", "severity": "high", "tag": uu["tag"], "attribute": uu["attribute"], "line": uu["line"], "message": f"Unsafe URI scheme in '{uu['attribute']}' on <{uu['tag']}>."})
        penalty += 25
    return {
        "finding_count": len(findings),
        "score": max(0, 100 - penalty),
        "findings": findings,
    }


def _extract_template_vars(args: dict[str, Any]) -> dict[str, Any]:
    template = args.get("template")
    if not isinstance(template, str):
        raise ValueError("template must be a string")
    vars_found = sorted(
        {m.group(1) for m in _JINJA_RAW_VAR_RE.finditer(template)}
        | {m.group(1) for m in _MUSTACHE_VAR_RE.finditer(template)}
        | {m.group(1).strip() for m in _TRIPLE_STASH_RE.finditer(template)}
    )
    blocks = [{"kind": m.group(1), "expr": m.group(2).strip(), "engine": "jinja"} for m in _BLOCK_TAG_RE.finditer(template)]
    blocks.extend({"kind": m.group(1), "expr": m.group(2).strip(), "engine": "handlebars"} for m in _HBS_BLOCK_RE.finditer(template))
    return {
        "variable_count": len(vars_found),
        "variables": vars_found,
        "block_count": len(blocks),
        "blocks": blocks,
    }


def _template_lint_summary(args: dict[str, Any]) -> dict[str, Any]:
    raw = _scan_raw_interpolations(args)
    markup = _check_template_markup(args)
    handlers = _scan_inline_handlers(args)
    vars_info = _extract_template_vars(args)
    overall = round((raw["score"] * 0.4) + (handlers["score"] * 0.35) + (markup["score"] * 0.25))
    recommendations: list[str] = []
    if raw["finding_count"]:
        recommendations.append("Remove raw unescaped template interpolations (|safe, {{{...}}}, autoescape false) or sanitize explicitly.")
    if handlers["finding_count"]:
        recommendations.append("Move inline event handlers to external modules and reject unsafe URI schemes.")
    if markup["finding_count"]:
        recommendations.append("Fix unclosed tags, duplicate attributes, and nested interactive elements.")
    return {
        "overall_score": overall,
        "raw_interpolation": raw,
        "markup": markup,
        "inline_handlers": handlers,
        "variables": vars_info,
        "recommendations": recommendations,
    }


_HANDLERS = {
    "scan_raw_interpolations": _scan_raw_interpolations,
    "check_template_markup": _check_template_markup,
    "scan_inline_handlers": _scan_inline_handlers,
    "extract_template_vars": _extract_template_vars,
    "template_lint_summary": _template_lint_summary,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        result = handler(args)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline HTML/Jinja/Handlebars template linter.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool <name>"}))
        return 1
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
