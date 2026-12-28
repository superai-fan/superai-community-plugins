"""Static HTML Cumulative Layout Shift (CLS) QA (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from html.parser import HTMLParser
from typing import Any

PLUGIN_ID = "superai-layout-cls-audit"

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}
MEDIA_TAGS = {"img", "video", "iframe", "embed", "canvas"}
DYNAMIC_TOKENS = ("ad-", "ad_", "ads", "slot", "banner", "promo", "notice", "cookie", "consent", "skeleton", "lazy-widget", "inject")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_media_dimensions",
        "description": (
            "Scan HTML for img, video, iframe, embed, and canvas elements lacking explicit "
            "width/height attributes or inline aspect-ratio reservation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML markup to inspect."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_dynamic_slots",
        "description": (
            "Scan HTML for unreserved dynamic slots, empty banner/ad containers, and "
            "late-injected top-notice risks lacking min-height or height reservation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML markup to inspect."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_html_cls",
        "description": (
            "Run full static CLS audit combining media dimensions, dynamic slots, and "
            "head font/stylesheet checks with a risk rating."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML document or fragment to audit."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "generate_cls_fix_suggestions",
        "description": (
            "Emit concrete HTML/CSS remediation snippets (width/height, aspect-ratio, "
            "min-height) for each CLS finding in the markup."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML markup to remediate."},
            },
            "required": ["html"],
        },
    },
]


class _Node:
    def __init__(self, tag: str, attrs: dict[str, str], line: int, parent: _Node | None) -> None:
        self.tag = tag.lower()
        self.attrs = attrs
        self.line = line
        self.parent = parent
        self.children: list[_Node] = []
        self.text_parts: list[str] = []

    def is_empty(self) -> bool:
        return not self.children and not any(t.strip() for t in self.text_parts)


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.nodes: list[_Node] = []
        self.stack: list[_Node] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        amap = {k.lower(): ("" if v is None else str(v)) for k, v in attrs}
        parent = self.stack[-1] if self.stack else None
        line, _ = self.getpos()
        node = _Node(tag, amap, line, parent)
        if parent is not None:
            parent.children.append(node)
        self.nodes.append(node)
        if tag.lower() not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        amap = {k.lower(): ("" if v is None else str(v)) for k, v in attrs}
        parent = self.stack[-1] if self.stack else None
        line, _ = self.getpos()
        node = _Node(tag, amap, line, parent)
        if parent is not None:
            parent.children.append(node)
        self.nodes.append(node)

    def handle_endtag(self, tag: str) -> None:
        target = tag.lower()
        for idx in range(len(self.stack) - 1, -1, -1):
            if self.stack[idx].tag == target:
                del self.stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if self.stack and data.strip():
            self.stack[-1].text_parts.append(data)


def _parse_html(markup: str) -> list[_Node]:
    if not isinstance(markup, str):
        raise ValueError("html must be a string.")
    parser = _Collector()
    parser.feed(markup)
    parser.close()
    return parser.nodes


def _parse_inline_style(style_str: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in style_str.split(";"):
        if ":" not in part:
            continue
        k, v = part.split(":", 1)
        key = k.strip().lower()
        val = v.strip().lower()
        if key and val:
            out[key] = val
    return out


def _has_reserved_dimension(node: _Node) -> tuple[bool, bool, bool]:
    style = _parse_inline_style(node.attrs.get("style", ""))
    has_w = bool(node.attrs.get("width", "").strip()) or ("width" in style and style["width"] != "auto")
    has_h = bool(node.attrs.get("height", "").strip()) or ("height" in style and style["height"] != "auto")
    has_ar = "aspect-ratio" in style and style["aspect-ratio"] not in {"auto", "none"}
    return has_w, has_h, has_ar


def _looks_dynamic_slot(node: _Node) -> bool:
    if node.tag not in {"div", "section", "aside", "header"}:
        return False
    for attr in ("data-slot", "data-ad", "data-widget", "data-banner", "data-async"):
        if attr in node.attrs:
            return True
    blob = " ".join([
        node.attrs.get("id", ""),
        node.attrs.get("class", ""),
        node.attrs.get("aria-label", ""),
    ]).lower()
    return any(tok in blob for tok in DYNAMIC_TOKENS)


def _issue(rule: str, severity: str, weight: float, line: int, tag: str, message: str, fix: str) -> dict[str, Any]:
    return {
        "rule": rule,
        "severity": severity,
        "cls_weight": weight,
        "line": line,
        "tag": tag,
        "message": message,
        "fix": fix,
    }


def audit_media_dimensions(html_markup: str) -> dict[str, Any]:
    """Check media tags for explicit width/height or aspect-ratio reservation."""
    nodes = _parse_html(html_markup)
    issues: list[dict[str, Any]] = []
    media_nodes = [n for n in nodes if n.tag in MEDIA_TAGS]

    for node in media_nodes:
        has_w, has_h, has_ar = _has_reserved_dimension(node)
        style = _parse_inline_style(node.attrs.get("style", ""))
        pos = style.get("position", "")
        if pos in {"absolute", "fixed"}:
            continue
        if not (has_w and has_h) and not has_ar:
            missing = []
            if not has_w:
                missing.append("width")
            if not has_h:
                missing.append("height")
            miss_txt = "/".join(missing) if missing else "dimensions"
            sev = "high" if node.tag in {"img", "video", "iframe"} else "medium"
            weight = 0.08 if sev == "high" else 0.04
            issues.append(_issue(
                "media-missing-dimensions", sev, weight, node.line, node.tag,
                f"<{node.tag}> is missing explicit {miss_txt} (and no inline aspect-ratio).",
                f"Add explicit width and height attributes (or CSS aspect-ratio) to <{node.tag}>.",
            ))
        if node.tag == "img" and node.attrs.get("loading", "").lower() == "lazy":
            if node.attrs.get("fetchpriority", "").lower() == "high":
                issues.append(_issue(
                    "img-lazy-high-priority", "medium", 0.03, node.line, node.tag,
                    "<img> combines loading='lazy' with fetchpriority='high'.",
                    "Remove loading='lazy' on above-the-fold hero images.",
                ))
        if node.tag == "img" and not node.attrs.get("decoding"):
            if node.attrs.get("loading", "").lower() != "lazy" and not (has_w and has_h):
                issues.append(_issue(
                    "img-missing-decoding-hint", "low", 0.01, node.line, node.tag,
                    "Unsized eager <img> lacks decoding hint.",
                    "Set decoding='async' alongside explicit width/height.",
                ))

    est_cls = round(min(1.0, sum(i["cls_weight"] for i in issues)), 3)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "media_elements": len(media_nodes),
            "issue_count": len(issues),
            "estimated_cls_risk": est_cls,
            "passed": not any(i["severity"] == "high" for i in issues),
        },
        "issues": issues,
    }


def audit_dynamic_slots(html_markup: str) -> dict[str, Any]:
    """Flag empty or dynamic banner/ad/widget slots without reserved height."""
    nodes = _parse_html(html_markup)
    issues: list[dict[str, Any]] = []
    slot_count = 0

    for node in nodes:
        if not _looks_dynamic_slot(node):
            continue
        slot_count += 1
        style = _parse_inline_style(node.attrs.get("style", ""))
        pos = style.get("position", "")
        has_height = ("min-height" in style and style["min-height"] not in {"0", "0px", "auto"}) or (
            "height" in style and style["height"] not in {"0", "0px", "auto"}
        ) or ("aspect-ratio" in style)
        if pos in {"fixed", "sticky"}:
            continue
        if node.is_empty() and not has_height:
            issues.append(_issue(
                "dynamic-slot-unreserved-empty", "high", 0.10, node.line, node.tag,
                f"Empty dynamic container <{node.tag}> has no min-height or aspect-ratio reservation.",
                "Reserve expected space with min-height (e.g. min-height: 90px) or contain-intrinsic-size.",
            ))
        elif not has_height and node.attrs.get("role", "").lower() in {"banner", "alert", "status"}:
            issues.append(_issue(
                "late-banner-no-reservation", "medium", 0.06, node.line, node.tag,
                f"Dynamic banner/status <{node.tag}> lacks reserved height or fixed positioning.",
                "Use position: fixed/sticky overlay or reserve a fixed banner slot height.",
            ))
        elif not has_height and ("data-async" in node.attrs or "data-ad" in node.attrs):
            issues.append(_issue(
                "async-slot-missing-min-height", "medium", 0.05, node.line, node.tag,
                f"Async slot <{node.tag}> lacks min-height reservation.",
                "Apply min-height matching the expected loaded widget height.",
            ))

    est_cls = round(min(1.0, sum(i["cls_weight"] for i in issues)), 3)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "slots_found": slot_count,
            "issue_count": len(issues),
            "estimated_cls_risk": est_cls,
            "passed": not any(i["severity"] == "high" for i in issues),
        },
        "issues": issues,
    }


def _audit_head_fonts(nodes: list[_Node]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    preloaded_fonts = 0
    for node in nodes:
        if node.tag == "link":
            rel = node.attrs.get("rel", "").lower()
            as_attr = node.attrs.get("as", "").lower()
            href = node.attrs.get("href", "").lower()
            if "preload" in rel and as_attr == "font":
                preloaded_fonts += 1
            if "stylesheet" in rel and "fonts" in href and preloaded_fonts == 0:
                issues.append(_issue(
                    "font-stylesheet-without-preload", "low", 0.02, node.line, node.tag,
                    "External font stylesheet detected without font preload hints (FOUT/CLS risk).",
                    "Add font-display: swap with metric overrides or system font fallbacks.",
                ))
        if node.tag == "style":
            css_text = " ".join(node.text_parts).lower()
            if "@font-face" in css_text and "font-display" not in css_text:
                issues.append(_issue(
                    "font-face-missing-display", "low", 0.02, node.line, node.tag,
                    "@font-face rule omits font-display descriptor.",
                    "Set font-display: optional or swap with size-adjust metric overrides.",
                ))
            if re.search(r"transition\s*:\s*(all|height|width|margin|padding)", css_text):
                issues.append(_issue(
                    "layout-property-transition", "low", 0.02, node.line, node.tag,
                    "CSS transition animates layout-affecting geometry properties.",
                    "Prefer transform/opacity animations to avoid triggering layout shifts.",
                ))
    return issues


def audit_html_cls(html_markup: str) -> dict[str, Any]:
    """Run full static CLS audit combining media, slots, and head font checks."""
    nodes = _parse_html(html_markup)
    media_res = audit_media_dimensions(html_markup)
    slot_res = audit_dynamic_slots(html_markup)
    head_issues = _audit_head_fonts(nodes)
    all_issues = media_res["issues"] + slot_res["issues"] + head_issues
    est_cls = round(min(1.0, sum(i["cls_weight"] for i in all_issues)), 3)
    if est_cls <= 0.1:
        rating = "good"
    elif est_cls <= 0.25:
        rating = "needs-improvement"
    else:
        rating = "poor"
    score = round(max(0.0, 100.0 - est_cls * 180.0), 1)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "media_elements": media_res["summary"]["media_elements"],
            "slots_found": slot_res["summary"]["slots_found"],
            "issue_count": len(all_issues),
            "estimated_cls_risk": est_cls,
            "rating": rating,
            "score": score,
            "passed": rating == "good",
        },
        "issues": all_issues,
    }


def generate_cls_fix_suggestions(html_markup: str) -> dict[str, Any]:
    """Generate copy-paste HTML/CSS remediation snippets from CLS audit findings."""
    audit = audit_html_cls(html_markup)
    snippets: list[dict[str, Any]] = []
    for item in audit["issues"]:
        rule = item["rule"]
        if rule == "media-missing-dimensions":
            if item["tag"] == "img":
                code = '<img src="..." width="800" height="450" style="width:100%;height:auto;" alt="...">'
            elif item["tag"] == "video":
                code = '<video width="1280" height="720" style="width:100%;height:auto;aspect-ratio:16/9;"></video>'
            elif item["tag"] == "iframe":
                code = '<iframe src="..." width="640" height="360" style="width:100%;aspect-ratio:16/9;border:0;"></iframe>'
            else:
                code = f'<{item["tag"]} width="400" height="240" style="aspect-ratio:5/3;"></{item["tag"]}>'
        elif rule in {"dynamic-slot-unreserved-empty", "async-slot-missing-min-height"}:
            code = f'<{item["tag"]} style="min-height:90px;contain:layout size;">...</{item["tag"]}>'
        elif rule == "late-banner-no-reservation":
            code = f'<{item["tag"]} style="position:fixed;top:0;left:0;right:0;min-height:48px;">...</{item["tag"]}>'
        elif rule == "font-face-missing-display":
            code = "@font-face { font-family: 'AppSans'; font-display: swap; size-adjust: 100%; }"
        else:
            code = item["fix"]
        snippets.append({
            "line": item["line"],
            "rule": rule,
            "severity": item["severity"],
            "snippet": code,
        })
    return {
        "plugin_id": PLUGIN_ID,
        "fix_count": len(snippets),
        "rating": audit["summary"]["rating"],
        "suggestions": snippets,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_media_dimensions":
        return audit_media_dimensions(args.get("html", ""))
    if name == "audit_dynamic_slots":
        return audit_dynamic_slots(args.get("html", ""))
    if name == "audit_html_cls":
        return audit_html_cls(args.get("html", ""))
    if name == "generate_cls_fix_suggestions":
        return generate_cls_fix_suggestions(args.get("html", ""))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Static HTML Cumulative Layout Shift QA CLI")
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
