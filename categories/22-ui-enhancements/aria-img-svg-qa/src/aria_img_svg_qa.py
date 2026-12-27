"""Decorative vs Informative Img/SVG A11y (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from html.parser import HTMLParser
from typing import Any

PLUGIN_ID = "superai-aria-img-svg-qa"

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}
GENERIC_ALT_WORDS = {
    "image", "img", "photo", "picture", "icon", "graphic", "banner",
    "logo", "spacer", "placeholder", "图片", "图标", "照片", "插图",
}
REDUNDANT_PREFIXES = ("image of ", "picture of ", "photo of ", "graphic of ", "icon of ", "screenshot of ")
FILENAME_EXT_PAT = r"\.(png|jpe?g|gif|webp|svg|bmp|ico|avif)$"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_img_a11y",
        "description": (
            "Audit HTML <img> elements for missing alt attributes, generic or filename-like "
            "alt text, redundant prefixes, and aria-hidden conflicts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML markup containing img tags."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_svg_a11y",
        "description": (
            "Audit inline <svg> elements verifying decorative icons use aria-hidden='true' "
            "and informative graphics expose role='img' plus title or aria-label."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML markup containing inline SVG tags."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_media_a11y",
        "description": (
            "Run combined WCAG 1.1.1 audit for both <img> and inline <svg> elements "
            "with compliance score and remediation guidance."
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
        "name": "generate_accessible_svg_tag",
        "description": (
            "Wrap SVG child primitives inside a WCAG-compliant decorative or informative "
            "inline <svg> element."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "inner": {"type": "string", "description": "Inner SVG shape markup."},
                "decorative": {"type": "boolean", "description": "True for decorative icon (default false)."},
                "title": {"type": "string", "description": "Accessible title for informative SVG."},
                "viewbox": {"type": "string", "description": "SVG viewBox (default '0 0 24 24')."},
            },
            "required": ["inner"],
        },
    },
]


class _MediaNode:
    def __init__(self, tag: str, attrs: dict[str, str], line: int, parent: _MediaNode | None) -> None:
        self.tag = tag.lower()
        self.attrs = attrs
        self.line = line
        self.parent = parent
        self.children: list[_MediaNode] = []
        self.text_parts: list[str] = []

    def text_content(self) -> str:
        return " ".join(p.strip() for p in self.text_parts if p.strip())

    def direct_title(self) -> str:
        for ch in self.children:
            if ch.tag == "title":
                return ch.text_content()
        return ""

    def has_aria_hidden_ancestor(self) -> bool:
        cur = self.parent
        while cur is not None:
            if cur.attrs.get("aria-hidden", "").strip().lower() == "true":
                return True
            cur = cur.parent
        return False


class _MediaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.nodes: list[_MediaNode] = []
        self.stack: list[_MediaNode] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        amap = {k.lower(): ("" if v is None else str(v)) for k, v in attrs}
        parent = self.stack[-1] if self.stack else None
        line, _ = self.getpos()
        node = _MediaNode(tag, amap, line, parent)
        if parent is not None:
            parent.children.append(node)
        self.nodes.append(node)
        if tag.lower() not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        amap = {k.lower(): ("" if v is None else str(v)) for k, v in attrs}
        parent = self.stack[-1] if self.stack else None
        line, _ = self.getpos()
        node = _MediaNode(tag, amap, line, parent)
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


def _parse(markup: str) -> tuple[list[_MediaNode], dict[str, _MediaNode]]:
    if not isinstance(markup, str):
        raise ValueError("html must be a string.")
    p = _MediaParser()
    p.feed(markup)
    p.close()
    by_id: dict[str, _MediaNode] = {}
    for n in p.nodes:
        el_id = n.attrs.get("id", "").strip()
        if el_id:
            by_id[el_id] = n
    return p.nodes, by_id


def _issue(rule: str, severity: str, line: int, tag: str, message: str, fix: str) -> dict[str, Any]:
    return {"rule": rule, "severity": severity, "line": line, "tag": tag, "message": message, "fix": fix}


def audit_img_a11y(html_markup: str) -> dict[str, Any]:
    """Audit all <img> tags for WCAG 1.1.1 alt text quality."""
    nodes, _ = _parse(html_markup)
    imgs = [n for n in nodes if n.tag == "img"]
    issues: list[dict[str, Any]] = []
    decorative_count = 0

    for img in imgs:
        has_alt = "alt" in img.attrs
        alt = img.attrs.get("alt", "").strip()
        aria_hidden = img.attrs.get("aria-hidden", "").strip().lower() == "true"
        role = img.attrs.get("role", "").strip().lower()

        if not has_alt:
            issues.append(_issue(
                "img-missing-alt", "error", img.line, "img",
                "<img> is missing the alt attribute (screen readers read the raw filename).",
                'Add descriptive alt="..." for informative images or alt="" for decorative ones.',
            ))
            continue

        if alt == "" and (role in {"presentation", "none"} or aria_hidden or not img.parent or img.parent.tag != "a"):
            decorative_count += 1
        if alt == "" and img.parent is not None and img.parent.tag in {"a", "button"}:
            if not (img.parent.text_content() or img.parent.attrs.get("aria-label", "").strip()):
                issues.append(_issue(
                    "img-empty-alt-sole-control", "error", img.line, "img",
                    f"Decorative alt='' used on the sole <img> inside <{img.parent.tag}> with no text.",
                    "Describe the link destination or button action in alt text.",
                ))

        if alt and aria_hidden:
            issues.append(_issue(
                "img-alt-with-aria-hidden", "warning", img.line, "img",
                "<img> has informative alt text but is hidden via aria-hidden='true'.",
                'Remove aria-hidden="true" or clear alt="" if purely decorative.',
            ))
        if alt:
            low = alt.lower()
            if low in GENERIC_ALT_WORDS:
                issues.append(_issue(
                    "img-generic-alt", "warning", img.line, "img",
                    f"Generic alt text '{alt}' does not convey image meaning.",
                    "Replace with a concise description of what the image shows.",
                ))
            if re.search(FILENAME_EXT_PAT, alt, re.IGNORECASE) or re.fullmatch(r"IMG[_-]?\d+", alt, re.IGNORECASE):
                issues.append(_issue(
                    "img-filename-alt", "error", img.line, "img",
                    f"alt='{alt}' looks like a raw filename rather than meaningful description.",
                    "Write human-readable alt text describing the visual content.",
                ))
            if any(low.startswith(pref) for pref in REDUNDANT_PREFIXES):
                issues.append(_issue(
                    "img-redundant-prefix", "warning", img.line, "img",
                    f"alt='{alt}' starts with a redundant phrase (screen readers already announce 'image').",
                    "Drop leading 'image of' / 'picture of' / 'photo of'.",
                ))
            if len(alt) > 125:
                issues.append(_issue(
                    "img-alt-too-long", "warning", img.line, "img",
                    f"alt text length ({len(alt)}) exceeds 125 characters.",
                    "Keep alt concise and move detailed explanation into body copy or figcaption.",
                ))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "images": len(imgs),
            "decorative": decorative_count,
            "errors": errors,
            "warnings": warnings,
            "passed": errors == 0,
        },
        "issues": issues,
    }


def audit_svg_a11y(html_markup: str) -> dict[str, Any]:
    """Audit inline <svg> tags for decorative vs informative accessibility."""
    nodes, by_id = _parse(html_markup)
    svgs = [n for n in nodes if n.tag == "svg"]
    issues: list[dict[str, Any]] = []
    decorative_count = 0

    for svg in svgs:
        role = svg.attrs.get("role", "").strip().lower()
        aria_hidden = svg.attrs.get("aria-hidden", "").strip().lower() == "true" or svg.has_aria_hidden_ancestor()
        aria_label = svg.attrs.get("aria-label", "").strip()
        labelled_by = svg.attrs.get("aria-labelledby", "").strip()
        title_txt = svg.direct_title()
        has_name = bool(aria_label or title_txt or (labelled_by and all(r in by_id for r in labelled_by.split())))

        if aria_hidden or role in {"presentation", "none"}:
            decorative_count += 1
            if aria_label or title_txt:
                issues.append(_issue(
                    "svg-hidden-but-labelled", "warning", svg.line, "svg",
                    "Decorative <svg> has aria-hidden='true' alongside a label/title.",
                    "Remove aria-label/<title> for decorative icons, or remove aria-hidden for informative SVGs.",
                ))
            continue

        if role != "img":
            issues.append(_issue(
                "svg-missing-role-or-hidden", "error", svg.line, "svg",
                "Inline <svg> lacks both aria-hidden='true' (decorative) and role='img' (informative).",
                "Add aria-hidden='true' focusable='false' for icons, or role='img' with <title>/aria-label.",
            ))
        if not has_name:
            issues.append(_issue(
                "svg-missing-accessible-name", "error", svg.line, "svg",
                "Non-hidden <svg> has no aria-label, valid aria-labelledby, or direct <title>.",
                "Add a concise aria-label or child <title> element.",
            ))
        if labelled_by:
            missing = [r for r in labelled_by.split() if r not in by_id]
            if missing:
                issues.append(_issue(
                    "svg-dangling-labelledby", "error", svg.line, "svg",
                    f"aria-labelledby references missing id(s): {', '.join(missing)}.",
                    "Ensure the referenced <title>/<desc> element id exists inside the SVG.",
                ))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "svgs": len(svgs),
            "decorative": decorative_count,
            "errors": errors,
            "warnings": warnings,
            "passed": errors == 0,
        },
        "issues": issues,
    }


def audit_media_a11y(html_markup: str) -> dict[str, Any]:
    """Run combined img and inline SVG accessibility checks."""
    img_res = audit_img_a11y(html_markup)
    svg_res = audit_svg_a11y(html_markup)
    all_issues = img_res["issues"] + svg_res["issues"]
    errors = sum(1 for i in all_issues if i["severity"] == "error")
    warnings = sum(1 for i in all_issues if i["severity"] == "warning")
    score = round(max(0.0, 100.0 - errors * 18 - warnings * 6), 1)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "images": img_res["summary"]["images"],
            "svgs": svg_res["summary"]["svgs"],
            "errors": errors,
            "warnings": warnings,
            "score": score,
            "passed": errors == 0,
        },
        "issues": all_issues,
    }


def generate_accessible_svg_tag(
    inner: str,
    decorative: bool = False,
    title: str = "",
    viewbox: str = "0 0 24 24",
) -> dict[str, Any]:
    """Wrap SVG primitives inside a WCAG-compliant <svg> container."""
    vb = html.escape(str(viewbox or "0 0 24 24"))
    if decorative:
        markup = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" '
            f'aria-hidden="true" focusable="false">{inner}</svg>'
        )
    else:
        if not title.strip():
            raise ValueError("Informative SVG requires a non-empty title.")
        safe_t = html.escape(title.strip())
        markup = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" '
            f'role="img" aria-label="{safe_t}"><title>{safe_t}</title>{inner}</svg>'
        )
    return {
        "plugin_id": PLUGIN_ID,
        "decorative": decorative,
        "svg": markup,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_img_a11y":
        return audit_img_a11y(args.get("html", ""))
    if name == "audit_svg_a11y":
        return audit_svg_a11y(args.get("html", ""))
    if name == "audit_media_a11y":
        return audit_media_a11y(args.get("html", ""))
    if name == "generate_accessible_svg_tag":
        return generate_accessible_svg_tag(
            inner=str(args.get("inner", "")),
            decorative=bool(args.get("decorative", False)),
            title=str(args.get("title", "")),
            viewbox=str(args.get("viewbox", "0 0 24 24")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Decorative vs Informative Img/SVG A11y CLI")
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
