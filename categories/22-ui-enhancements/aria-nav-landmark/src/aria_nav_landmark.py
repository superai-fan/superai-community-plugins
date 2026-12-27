"""Header/Nav/Main/Aside/Footer Landmark QA (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from html.parser import HTMLParser
from typing import Any

PLUGIN_ID = "superai-aria-nav-landmark"

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}
SECTIONING_TAGS = {"article", "aside", "main", "nav", "section"}
LANDMARK_ROLES = {"banner", "complementary", "contentinfo", "form", "main", "navigation", "region", "search"}
IMPLICIT_ROLE_MAP = {
    "main": "main",
    "nav": "navigation",
    "aside": "complementary",
    "search": "search",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_landmark_tree",
        "description": (
            "Extract all implicit and explicit ARIA landmark regions (banner, navigation, "
            "main, complementary, contentinfo, search, region) with nesting and names."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML document or fragment to inspect."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_landmarks_aria",
        "description": (
            "Audit HTML5 landmarks for main uniqueness, distinct labels on multiple nav/aside "
            "regions, proper banner/contentinfo nesting, and redundant role attributes."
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
        "name": "audit_skip_link",
        "description": (
            "Verify that an HTML document includes a valid skip-to-content anchor link "
            "referencing an existing main content target (WCAG 2.4.1)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML document to check."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "generate_landmark_skeleton_html",
        "description": (
            "Generate a clean zero-CDN WCAG-compliant HTML5 landmark skeleton with skip link, "
            "labeled navigation, unique main region, optional aside, and footer."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Page title."},
                "lang": {"type": "string", "description": "Document BCP 47 lang code (default en)."},
                "include_aside": {"type": "boolean", "description": "Include complementary aside landmark."},
            },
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

    def text_content(self) -> str:
        parts = list(self.text_parts)
        for ch in self.children:
            parts.append(ch.text_content())
        return " ".join(p.strip() for p in parts if p.strip())

    def inside_tags(self, tags: set[str]) -> bool:
        cur = self.parent
        while cur is not None:
            if cur.tag in tags:
                return True
            cur = cur.parent
        return False

    def accessible_label(self) -> str:
        if self.attrs.get("aria-label", "").strip():
            return self.attrs["aria-label"].strip()
        if self.attrs.get("aria-labelledby", "").strip():
            return f"ref:{self.attrs['aria-labelledby'].strip()}"
        return ""

    def effective_landmark_role(self) -> str | None:
        explicit = self.attrs.get("role", "").strip().lower()
        if explicit in LANDMARK_ROLES:
            return explicit
        if self.tag in IMPLICIT_ROLE_MAP:
            return IMPLICIT_ROLE_MAP[self.tag]
        if self.tag == "header" and not self.inside_tags(SECTIONING_TAGS):
            return "banner"
        if self.tag == "footer" and not self.inside_tags(SECTIONING_TAGS):
            return "contentinfo"
        if self.tag == "section" and self.accessible_label():
            return "region"
        if self.tag == "form" and self.accessible_label():
            return "form"
        return None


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


def _parse(markup: str) -> tuple[list[_Node], dict[str, _Node]]:
    if not isinstance(markup, str):
        raise ValueError("html must be a string.")
    col = _Collector()
    col.feed(markup)
    col.close()
    by_id: dict[str, _Node] = {}
    for n in col.nodes:
        el_id = n.attrs.get("id", "").strip()
        if el_id and el_id not in by_id:
            by_id[el_id] = n
    return col.nodes, by_id


def extract_landmark_tree(html_markup: str) -> dict[str, Any]:
    """Extract ordered landmark list with nesting depth and accessible labels."""
    nodes, _ = _parse(html_markup)
    landmarks: list[dict[str, Any]] = []
    for node in nodes:
        role = node.effective_landmark_role()
        if not role:
            continue
        depth = 0
        cur = node.parent
        while cur is not None:
            if cur.effective_landmark_role():
                depth += 1
            cur = cur.parent
        landmarks.append({
            "role": role,
            "tag": node.tag,
            "id": node.attrs.get("id", "").strip(),
            "label": node.accessible_label(),
            "line": node.line,
            "depth": depth,
            "explicit_role": node.attrs.get("role", "").strip().lower() == role,
        })
    return {
        "plugin_id": PLUGIN_ID,
        "count": len(landmarks),
        "landmarks": landmarks,
    }


def _issue(rule: str, severity: str, line: int, tag: str, message: str, fix: str) -> dict[str, Any]:
    return {"rule": rule, "severity": severity, "line": line, "tag": tag, "message": message, "fix": fix}


def audit_landmarks_aria(html_markup: str) -> dict[str, Any]:
    """Audit landmark uniqueness, labeling, nesting, and redundant roles."""
    nodes, _ = _parse(html_markup)
    issues: list[dict[str, Any]] = []
    by_role: dict[str, list[_Node]] = {}

    for node in nodes:
        role = node.effective_landmark_role()
        if not role:
            continue
        by_role.setdefault(role, []).append(node)
        explicit = node.attrs.get("role", "").strip().lower()
        implicit = IMPLICIT_ROLE_MAP.get(node.tag)
        if explicit and implicit == explicit:
            issues.append(_issue(
                "redundant-landmark-role", "warning", node.line, node.tag,
                f"<{node.tag} role='{explicit}'> repeats its implicit HTML5 role.",
                f"Remove redundant role='{explicit}' from <{node.tag}>.",
            ))
        if node.tag == "main" and node.inside_tags({"header", "footer", "nav", "aside", "article"}):
            issues.append(_issue(
                "main-nested-inside-landmark", "error", node.line, node.tag,
                "<main> must not be nested inside header, footer, nav, aside, or article.",
                "Move <main> to the top level of <body>.",
            ))
        if explicit in {"banner", "contentinfo"} and node.inside_tags(SECTIONING_TAGS):
            issues.append(_issue(
                "nested-banner-or-contentinfo", "error", node.line, node.tag,
                f"role='{explicit}' must not be nested inside sectioning content.",
                "Place banner/contentinfo roles at the document top level only.",
            ))

    mains = [n for n in by_role.get("main", []) if "hidden" not in n.attrs]
    if len(mains) == 0:
        issues.append(_issue(
            "missing-main-landmark", "error", 1, "document",
            "Document lacks a visible <main> (or role='main') landmark.",
            "Wrap primary page content inside a single <main> element.",
        ))
    elif len(mains) > 1:
        issues.append(_issue(
            "multiple-main-landmarks", "error", mains[1].line, mains[1].tag,
            f"Found {len(mains)} visible main landmarks; only one is allowed.",
            "Keep exactly one visible <main> element per page.",
        ))

    for singleton in ("banner", "contentinfo"):
        group = by_role.get(singleton, [])
        if len(group) > 1:
            issues.append(_issue(
                f"multiple-{singleton}-landmarks", "warning", group[1].line, group[1].tag,
                f"Found {len(group)} top-level '{singleton}' landmarks; expected at most one.",
                f"Use only one top-level <{'header' if singleton == 'banner' else 'footer'}> per page.",
            ))

    for dup_role in ("navigation", "complementary", "region", "search", "form"):
        group = by_role.get(dup_role, [])
        if len(group) > 1:
            seen_labels: dict[str, int] = {}
            for node in group:
                lbl = node.accessible_label().lower()
                if not lbl:
                    issues.append(_issue(
                        "duplicate-landmark-missing-label", "error", node.line, node.tag,
                        f"Multiple '{dup_role}' landmarks exist, but <{node.tag}> has no aria-label/aria-labelledby.",
                        f"Add a unique aria-label to distinguish each '{dup_role}' landmark.",
                    ))
                else:
                    seen_labels[lbl] = seen_labels.get(lbl, 0) + 1
                    if seen_labels[lbl] > 1:
                        issues.append(_issue(
                            "duplicate-landmark-same-label", "error", node.line, node.tag,
                            f"Multiple '{dup_role}' landmarks share the same label '{lbl}'.",
                            "Give each landmark a distinct, descriptive aria-label.",
                        ))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    score = round(max(0.0, 100.0 - errors * 18 - warnings * 5), 1)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "total_landmarks": sum(len(v) for v in by_role.values()),
            "main_count": len(mains),
            "nav_count": len(by_role.get("navigation", [])),
            "errors": errors,
            "warnings": warnings,
            "score": score,
            "passed": errors == 0,
        },
        "issues": issues,
    }


def audit_skip_link(html_markup: str) -> dict[str, Any]:
    """Check for a valid skip-to-content link targeting main content."""
    nodes, by_id = _parse(html_markup)
    anchors = [n for n in nodes if n.tag == "a" and n.attrs.get("href", "").strip().startswith("#")]
    skip_candidates = []
    for a in anchors[:5]:
        txt = a.text_content().lower()
        href = a.attrs["href"].strip()
        target_id = href[1:]
        if not target_id:
            continue
        if any(kw in txt for kw in ("skip", "jump", "main", "content", "跳过", "主内容")):
            skip_candidates.append((a, target_id))

    if not skip_candidates:
        return {
            "plugin_id": PLUGIN_ID,
            "has_skip_link": False,
            "valid": False,
            "issue": "No skip-to-content anchor link found near the start of the document.",
            "fix": 'Add <a class="skip-link" href="#main-content">Skip to main content</a> before navigation.',
        }

    anchor, target_id = skip_candidates[0]
    target = by_id.get(target_id)
    if target is None:
        return {
            "plugin_id": PLUGIN_ID,
            "has_skip_link": True,
            "valid": False,
            "href": f"#{target_id}",
            "issue": f"Skip link targets '#{target_id}', which does not exist in the document.",
            "fix": f"Add id='{target_id}' (and tabindex='-1' if needed) to the <main> element.",
        }

    targets_main = target.effective_landmark_role() == "main" or target.inside_tags({"main"})
    return {
        "plugin_id": PLUGIN_ID,
        "has_skip_link": True,
        "valid": True,
        "href": f"#{target_id}",
        "target_tag": target.tag,
        "targets_main": targets_main,
        "warning": None if targets_main else f"Skip link target '#{target_id}' is <{target.tag}> rather than <main>.",
    }


def generate_landmark_skeleton_html(
    title: str = "Document Title",
    lang: str = "en",
    include_aside: bool = False,
) -> dict[str, Any]:
    """Generate a clean zero-CDN WCAG-compliant HTML5 landmark skeleton."""
    aside_block = (
        '\n  <aside aria-label="Related resources">\n'
        '    <h2>Related</h2>\n'
        '    <p>Supplementary links or context.</p>\n'
        '  </aside>'
        if include_aside
        else ""
    )
    doc = (
        f'<!DOCTYPE html>\n<html lang="{html.escape(lang)}">\n'
        f'<head>\n  <meta charset="utf-8">\n'
        f'  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'  <title>{html.escape(title)}</title>\n</head>\n<body>\n'
        f'  <a href="#main-content" class="skip-link">Skip to main content</a>\n'
        f'  <header>\n'
        f'    <nav aria-label="Primary">\n'
        f'      <a href="/">Home</a>\n'
        f'    </nav>\n'
        f'  </header>\n'
        f'  <main id="main-content" tabindex="-1">\n'
        f'    <h1>{html.escape(title)}</h1>\n'
        f'    <p>Primary page content.</p>\n'
        f'  </main>{aside_block}\n'
        f'  <footer>\n'
        f'    <nav aria-label="Footer">\n'
        f'      <a href="/privacy">Privacy</a>\n'
        f'    </nav>\n'
        f'  </footer>\n</body>\n</html>'
    )
    return {
        "plugin_id": PLUGIN_ID,
        "include_aside": include_aside,
        "html": doc,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "extract_landmark_tree":
        return extract_landmark_tree(args.get("html", ""))
    if name == "audit_landmarks_aria":
        return audit_landmarks_aria(args.get("html", ""))
    if name == "audit_skip_link":
        return audit_skip_link(args.get("html", ""))
    if name == "generate_landmark_skeleton_html":
        return generate_landmark_skeleton_html(
            title=str(args.get("title", "Document Title")),
            lang=str(args.get("lang", "en")),
            include_aside=bool(args.get("include_aside", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Header/Nav/Main/Aside/Footer Landmark QA CLI")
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
