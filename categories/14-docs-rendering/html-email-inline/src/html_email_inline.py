"""Pure-stdlib CSS-to-inline-style email HTML compiler and compatibility auditor."""

from __future__ import annotations

import argparse
from collections import OrderedDict
import html
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-html-email-inline"

_VOID_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
)

_UNSUPPORTED_PROPS = frozenset(
    {
        "position",
        "top",
        "right",
        "bottom",
        "left",
        "z-index",
        "grid",
        "grid-template-columns",
        "grid-template-rows",
        "grid-area",
        "backdrop-filter",
        "filter",
        "clip-path",
        "animation",
        "transform",
        "box-shadow",
    }
)

_WARN_VALUES = (
    ("display", {"grid", "flex", "inline-flex", "inline-grid"}),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inline_email_css",
        "description": "Inline <style> CSS rules onto matching HTML email elements using specificity ordering.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html_content": {"type": "string"},
                "strip_style_tag": {"type": "boolean"},
                "strip_unsupported": {"type": "boolean"},
            },
            "required": ["html_content"],
        },
    },
    {
        "name": "audit_email_compatibility",
        "description": "Audit HTML email for unsupported CSS, scripts, missing img alt text, and Gmail clip size.",
        "inputSchema": {
            "type": "object",
            "properties": {"html_content": {"type": "string"}},
            "required": ["html_content"],
        },
    },
    {
        "name": "extract_style_rules",
        "description": "Extract simple CSS selectors, specificity tuples, and declarations from <style> blocks.",
        "inputSchema": {
            "type": "object",
            "properties": {"html_content": {"type": "string"}},
            "required": ["html_content"],
        },
    },
    {
        "name": "strip_email_scripts",
        "description": "Remove <script> blocks and inline on* event handler attributes from HTML email.",
        "inputSchema": {
            "type": "object",
            "properties": {"html_content": {"type": "string"}},
            "required": ["html_content"],
        },
    },
]


def _parse_decls(block: str) -> OrderedDict[str, str]:
    decls: OrderedDict[str, str] = OrderedDict()
    for chunk in block.split(";"):
        if ":" not in chunk:
            continue
        prop, val = chunk.split(":", 1)
        prop_k = prop.strip().lower()
        val_v = val.strip()
        if prop_k and val_v:
            decls[prop_k] = val_v
    return decls


def _selector_specificity(sel: str) -> tuple[int, int, int] | None:
    s = sel.strip()
    if not s or any(ch in s for ch in (" ", ">", "+", "~", ":", "[")):
        return None
    m = re.match(r"^([A-Za-z][A-Za-z0-9-]*)?(#[A-Za-z0-9_-]+)?((?:\.[A-Za-z0-9_-]+)*)$", s)
    if not m:
        return None
    tag, id_part, cls_part = m.group(1), m.group(2), m.group(3)
    if not (tag or id_part or cls_part):
        return None
    ids = 1 if id_part else 0
    classes = len([c for c in cls_part.split(".") if c])
    elems = 1 if tag else 0
    return (ids, classes, elems)


def _matches_selector(tag: str, attrs: dict[str, str], sel: str) -> bool:
    m = re.match(r"^([A-Za-z][A-Za-z0-9-]*)?(#[A-Za-z0-9_-]+)?((?:\.[A-Za-z0-9_-]+)*)$", sel.strip())
    if not m:
        return False
    sel_tag, sel_id, sel_cls = m.group(1), m.group(2), m.group(3)
    if sel_tag and sel_tag.lower() != tag.lower():
        return False
    if sel_id and sel_id[1:] != attrs.get("id", ""):
        return False
    if sel_cls:
        el_classes = set(attrs.get("class", "").split())
        for req in sel_cls.split("."):
            if req and req not in el_classes:
                return False
    return True


def _extract_css_from_html(html_content: str) -> tuple[list[dict[str, Any]], list[str]]:
    css_blocks = re.findall(r"<style[^>]*>(.*?)</style>", html_content, flags=re.IGNORECASE | re.DOTALL)
    rules: list[dict[str, Any]] = []
    skipped: list[str] = []
    order = 0
    for block in css_blocks:
        clean = re.sub(r"/\*.*?\*/", "", block, flags=re.DOTALL)
        # Skip @media / @supports blocks for simple inline pass.
        clean = re.sub(r"@[^{]+\{(?:[^{}]|\{[^{}]*\})*\}", "", clean)
        for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", clean):
            raw_sels = m.group(1).strip()
            decls = _parse_decls(m.group(2))
            if not decls:
                continue
            for sel in raw_sels.split(","):
                sel_clean = sel.strip()
                if not sel_clean:
                    continue
                spec = _selector_specificity(sel_clean)
                if spec is None:
                    skipped.append(sel_clean)
                    continue
                rules.append(
                    {
                        "selector": sel_clean,
                        "specificity": list(spec),
                        "order": order,
                        "declarations": dict(decls),
                    }
                )
                order += 1
    return rules, skipped


class _InlinerParser(HTMLParser):
    def __init__(
        self,
        rules: list[dict[str, Any]],
        strip_style_tag: bool,
        strip_unsupported: bool,
        strip_scripts: bool = False,
    ) -> None:
        super().__init__(convert_charrefs=False)
        self.rules = rules
        self.strip_style_tag = strip_style_tag
        self.strip_unsupported = strip_unsupported
        self.strip_scripts = strip_scripts
        self.out: list[str] = []
        self.in_style = False
        self.in_script = False
        self.inlined_elements = 0
        self.stripped_props: list[str] = []
        self.warnings: list[str] = []

    def _merge_style(self, tag: str, attr_dict: dict[str, str], existing_style: str) -> str:
        candidates: list[tuple[tuple[int, int, int], int, dict[str, str]]] = []
        for rule in self.rules:
            if _matches_selector(tag, attr_dict, rule["selector"]):
                candidates.append((tuple(rule["specificity"]), rule["order"], rule["declarations"]))
        candidates.sort(key=lambda item: (item[0], item[1]))

        merged: OrderedDict[str, str] = OrderedDict()
        for _, _, decls in candidates:
            for k, v in decls.items():
                merged[k] = v
        # Inline style attribute always has highest precedence.
        for k, v in _parse_decls(existing_style).items():
            merged[k] = v

        final: OrderedDict[str, str] = OrderedDict()
        for k, v in merged.items():
            low_v = v.lower().split("!")[0].strip()
            unsupported_prop = k in _UNSUPPORTED_PROPS
            unsupported_val = any(k == p and low_v in vals for p, vals in _WARN_VALUES)
            if unsupported_prop or unsupported_val:
                if self.strip_unsupported:
                    self.stripped_props.append(f"{k}: {v}")
                    continue
                self.warnings.append(f"Limited email client support for '{k}: {v}' on <{tag}>")
            final[k] = v

        if candidates:
            self.inlined_elements += 1
        return "; ".join(f"{k}: {v}" for k, v in final.items())

    def _format_tag(self, tag: str, attrs: list[tuple[str, str | None]], self_closing: bool) -> str:
        attr_dict: dict[str, str] = {}
        existing_style = ""
        kept_attrs: list[tuple[str, str | None]] = []
        for k, v in attrs:
            kl = k.lower()
            if self.strip_scripts and kl.startswith("on"):
                continue
            if kl == "style":
                existing_style = v or ""
                continue
            kept_attrs.append((k, v))
            if v is not None:
                attr_dict[kl] = v

        style_val = self._merge_style(tag, attr_dict, existing_style)
        if style_val:
            kept_attrs.append(("style", style_val))

        rendered_attrs = "".join(
            f' {k}="{html.escape(v, quote=True)}"' if v is not None else f" {k}"
            for k, v in kept_attrs
        )
        end = " />" if self_closing else ">"
        return f"<{tag}{rendered_attrs}{end}"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tl = tag.lower()
        if tl == "style" and self.strip_style_tag:
            self.in_style = True
            return
        if tl == "script" and self.strip_scripts:
            self.in_script = True
            return
        if tl in _VOID_TAGS:
            self.out.append(self._format_tag(tag, attrs, self_closing=True))
        else:
            self.out.append(self._format_tag(tag, attrs, self_closing=False))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tl = tag.lower()
        if tl == "script" and self.strip_scripts:
            return
        self.out.append(self._format_tag(tag, attrs, self_closing=True))

    def handle_endtag(self, tag: str) -> None:
        tl = tag.lower()
        if tl == "style" and self.in_style:
            self.in_style = False
            return
        if tl == "script" and self.in_script:
            self.in_script = False
            return
        if tl not in _VOID_TAGS:
            self.out.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if not self.in_style and not self.in_script:
            self.out.append(data)

    def handle_entityref(self, name: str) -> None:
        if not self.in_style and not self.in_script:
            self.out.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if not self.in_style and not self.in_script:
            self.out.append(f"&#{name};")

    def handle_decl(self, decl: str) -> None:
        self.out.append(f"<!{decl}>")

    def handle_comment(self, data: str) -> None:
        if not self.in_style and not self.in_script:
            self.out.append(f"<!--{data}-->")


def extract_style_rules(html_content: str) -> dict[str, Any]:
    """Extract simple CSS rules and skipped complex selectors from <style> tags."""
    if not isinstance(html_content, str):
        raise ValueError("html_content must be a string")
    rules, skipped = _extract_css_from_html(html_content)
    return {
        "rule_count": len(rules),
        "skipped_selectors": skipped,
        "rules": rules,
    }


def inline_email_css(
    html_content: str,
    strip_style_tag: bool = True,
    strip_unsupported: bool = False,
) -> dict[str, Any]:
    """Compile HTML email <style> blocks into specificity-ordered inline styles."""
    if not isinstance(html_content, str):
        raise ValueError("html_content must be a string")
    rules, skipped = _extract_css_from_html(html_content)
    parser = _InlinerParser(rules, strip_style_tag=strip_style_tag, strip_unsupported=strip_unsupported)
    parser.feed(html_content)
    parser.close()
    compiled = "".join(parser.out)
    warnings = list(parser.warnings)
    if skipped:
        warnings.append(f"Skipped complex selectors: {', '.join(skipped[:5])}")
    return {
        "rule_count": len(rules),
        "inlined_elements": parser.inlined_elements,
        "stripped_properties": parser.stripped_props,
        "warnings": warnings,
        "html": compiled,
    }


def strip_email_scripts(html_content: str) -> dict[str, Any]:
    """Remove <script> elements and inline on* event attributes."""
    if not isinstance(html_content, str):
        raise ValueError("html_content must be a string")
    parser = _InlinerParser([], strip_style_tag=False, strip_unsupported=False, strip_scripts=True)
    parser.feed(html_content)
    parser.close()
    cleaned = "".join(parser.out)
    removed_scripts = len(re.findall(r"<script\b", html_content, flags=re.IGNORECASE))
    removed_handlers = len(re.findall(r"\bon[a-z]+\s*=", html_content, flags=re.IGNORECASE))
    return {
        "removed_script_tags": removed_scripts,
        "removed_event_handlers": removed_handlers,
        "html": cleaned,
    }


def audit_email_compatibility(html_content: str) -> dict[str, Any]:
    """Run static email-client compatibility and safety checks."""
    if not isinstance(html_content, str):
        raise ValueError("html_content must be a string")
    issues: list[dict[str, str]] = []
    size_bytes = len(html_content.encode("utf-8"))
    if size_bytes > 102 * 1024:
        issues.append({"severity": "warning", "code": "clip_limit", "message": f"HTML size {size_bytes}B exceeds 102KB Gmail clip limit"})
    if re.search(r"<script\b", html_content, flags=re.IGNORECASE):
        issues.append({"severity": "error", "code": "script_tag", "message": "Email contains disallowed <script> tag"})
    if re.search(r'<link\b[^>]*rel=["\']stylesheet["\']', html_content, flags=re.IGNORECASE):
        issues.append({"severity": "warning", "code": "external_stylesheet", "message": "External stylesheet link is ignored by most clients"})
    for img in re.findall(r"<img\b[^>]*>", html_content, flags=re.IGNORECASE):
        if not re.search(r"\balt\s*=", img, flags=re.IGNORECASE):
            issues.append({"severity": "warning", "code": "missing_alt", "message": "Image tag missing alt attribute"})
    inlined = inline_email_css(html_content, strip_style_tag=True, strip_unsupported=False)
    for w in inlined["warnings"]:
        issues.append({"severity": "warning", "code": "css_compat", "message": w})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "compatible": errors == 0,
        "size_bytes": size_bytes,
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "inline_email_css":
        return inline_email_css(
            args.get("html_content", ""),
            strip_style_tag=bool(args.get("strip_style_tag", True)),
            strip_unsupported=bool(args.get("strip_unsupported", False)),
        )
    if name == "audit_email_compatibility":
        return audit_email_compatibility(args.get("html_content", ""))
    if name == "extract_style_rules":
        return extract_style_rules(args.get("html_content", ""))
    if name == "strip_email_scripts":
        return strip_email_scripts(args.get("html_content", ""))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Email HTML CSS inliner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
