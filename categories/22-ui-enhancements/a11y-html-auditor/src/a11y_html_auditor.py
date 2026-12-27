"""Static HTML Accessibility Auditor (pure Python 3.12 stdlib html.parser)."""

from __future__ import annotations

import argparse
from collections import Counter
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-a11y-html-auditor"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_html",
        "description": "Audit HTML statically for accessibility issues (lang, title, heading order, alt, labels, ARIA, duplicate IDs, link clarity, tap targets, inline contrast) with 0-100 score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML document or fragment to audit."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "check_contrast",
        "description": "Calculate WCAG 2.1 contrast ratio and AA/AAA compliance for two hex colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "foreground": {"type": "string", "description": "Hex color like #111827 or #000."},
                "background": {"type": "string", "description": "Hex color like #ffffff or #fff."},
            },
            "required": ["foreground", "background"],
        },
    },
    {
        "name": "summarize_landmarks",
        "description": "Extract semantic HTML landmarks and heading outline tree.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
]

_VALID_ROLES = {
    "alert", "alertdialog", "application", "article", "banner", "button",
    "checkbox", "columnheader", "combobox", "complementary", "contentinfo",
    "definition", "dialog", "document", "feed", "figure", "form", "grid",
    "gridcell", "group", "heading", "img", "link", "list", "listbox",
    "listitem", "log", "main", "marquee", "math", "menu", "menubar",
    "menuitem", "meter", "navigation", "none", "note", "option",
    "presentation", "progressbar", "radio", "radiogroup", "region", "row",
    "rowgroup", "rowheader", "scrollbar", "search", "searchbox", "separator",
    "slider", "spinbutton", "status", "switch", "tab", "table", "tablist",
    "tabpanel", "term", "textbox", "timer", "toolbar", "tooltip", "tree",
    "treeitem",
}
_LANDMARK_TAGS = {"header", "nav", "main", "aside", "footer", "section", "article", "form"}
_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "meta", "param", "source", "track", "wbr"}
_GENERIC_LINK_TEXT = {"click here", "here", "read more", "more", "learn more", "点击这里", "点击此处", "更多", "查看详情"}
_HEX_RE = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_STYLE_DIM_RE = re.compile(r"\b(width|height)\s*:\s*(\d+(?:\.\d+)?)px", re.IGNORECASE)
_STYLE_COLOR_RE = re.compile(r"(?:^|;)\s*(color|background(?:-color)?)\s*:\s*(#[0-9a-fA-F]{3,6})\b", re.IGNORECASE)


def _parse_hex(color: str) -> tuple[int, int, int]:
    s = color.strip()
    m = _HEX_RE.match(s)
    if not m:
        raise ValueError(f"Invalid hex color: {color!r}")
    h = m.group(1)
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rel_luminance(rgb: tuple[int, int, int]) -> float:
    def _chan(c: int) -> float:
        v = c / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * _chan(r) + 0.7152 * _chan(g) + 0.0722 * _chan(b)


def contrast_ratio(fg: str, bg: str) -> dict[str, Any]:
    l1 = _rel_luminance(_parse_hex(fg))
    l2 = _rel_luminance(_parse_hex(bg))
    hi, lo = max(l1, l2), min(l1, l2)
    ratio = round((hi + 0.05) / (lo + 0.05), 2)
    return {
        "foreground": fg.strip(),
        "background": bg.strip(),
        "ratio": ratio,
        "aa_normal": ratio >= 4.5,
        "aa_large": ratio >= 3.0,
        "aaa_normal": ratio >= 7.0,
        "aaa_large": ratio >= 4.5,
    }


class _A11yParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.has_html = False
        self.html_lang: str | None = None
        self.has_title = False
        self.title_text = ""
        self.in_title = False
        self.ids: list[tuple[str, int]] = []
        self.label_fors: set[str] = set()
        self.label_depth = 0
        self.headings: list[dict[str, Any]] = []
        self.landmarks: list[dict[str, Any]] = []
        self.controls: list[dict[str, Any]] = []
        self.images: list[dict[str, Any]] = []
        self.aria_refs: list[dict[str, Any]] = []
        self.aria_issues: list[dict[str, Any]] = []
        self.tap_issues: list[dict[str, Any]] = []
        self.contrast_issues: list[dict[str, Any]] = []
        self.interactive_stack: list[dict[str, Any]] = []
        self.interactive_done: list[dict[str, Any]] = []
        self.heading_stack: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        line = self.getpos()[0]
        adict = {k.lower(): (v if v is not None else "") for k, v in attrs}

        if t == "html":
            self.has_html = True
            self.html_lang = adict.get("lang", "").strip()
        elif t == "title":
            self.has_title = True
            self.in_title = True
        elif t == "label":
            self.label_depth += 1
            if adict.get("for", "").strip():
                self.label_fors.add(adict["for"].strip())

        elem_id = adict.get("id", "").strip()
        if elem_id:
            self.ids.append((elem_id, line))

        role = adict.get("role", "").strip().lower()
        if role:
            if role not in _VALID_ROLES:
                self.aria_issues.append({
                    "rule": "aria-invalid-role",
                    "severity": "error",
                    "line": line,
                    "message": f"Invalid ARIA role '{role}' on <{t}>.",
                })
        if "aria-label" in adict and not adict["aria-label"].strip():
            self.aria_issues.append({
                "rule": "aria-empty-label",
                "severity": "warning",
                "line": line,
                "message": f"Empty aria-label on <{t}>.",
            })
        for ref_attr in ("aria-labelledby", "aria-describedby"):
            raw = adict.get(ref_attr, "").strip()
            if raw:
                for target in raw.split():
                    self.aria_refs.append({"attr": ref_attr, "target": target, "tag": t, "line": line})

        if t in _LANDMARK_TAGS or role in {"banner", "navigation", "main", "complementary", "contentinfo", "search", "region"}:
            self.landmarks.append({
                "tag": t,
                "role": role or t,
                "label": adict.get("aria-label", "").strip(),
                "line": line,
            })

        if len(t) == 2 and t[0] == "h" and t[1] in "123456":
            entry = {"level": int(t[1]), "line": line, "text": ""}
            self.heading_stack.append(entry)

        if t == "img":
            self.images.append({"line": line, "has_alt": "alt" in adict, "alt": adict.get("alt", "")})

        if t in {"input", "select", "textarea"}:
            itype = adict.get("type", "text").lower()
            if itype not in {"hidden", "submit", "button", "reset", "image"}:
                self.controls.append({
                    "tag": t,
                    "type": itype,
                    "id": elem_id,
                    "wrapped": self.label_depth > 0,
                    "aria_label": adict.get("aria-label", "").strip(),
                    "aria_labelledby": adict.get("aria-labelledby", "").strip(),
                    "title": adict.get("title", "").strip(),
                    "line": line,
                })

        if t in {"a", "button"}:
            self.interactive_stack.append({
                "tag": t,
                "line": line,
                "text": "",
                "aria_label": adict.get("aria-label", "").strip(),
                "href": adict.get("href", ""),
            })

        style = adict.get("style", "")
        if style:
            if t in {"a", "button"}:
                for prop, num in _STYLE_DIM_RE.findall(style):
                    if float(num) < 24.0:
                        self.tap_issues.append({
                            "rule": "tap-target-size",
                            "severity": "info",
                            "line": line,
                            "message": f"<{t}> has {prop}:{num}px (< 24px recommended tap target).",
                        })
            colors = {k.lower(): v for k, v in _STYLE_COLOR_RE.findall(style)}
            fg = colors.get("color")
            bg = colors.get("background-color") or colors.get("background")
            if fg and bg:
                try:
                    res = contrast_ratio(fg, bg)
                    if not res["aa_normal"]:
                        self.contrast_issues.append({
                            "rule": "color-contrast-low",
                            "severity": "warning",
                            "line": line,
                            "message": f"Inline contrast {res['ratio']}:1 ({fg} on {bg}) fails WCAG AA normal text (4.5:1).",
                        })
                except ValueError:
                    self.contrast_issues.append({
                        "rule": "color-contrast-invalid",
                        "severity": "info",
                        "line": line,
                        "message": f"Unable to evaluate inline color pair ({fg}, {bg}).",
                    })

        if t in _VOID_TAGS and t == "label":
            self.label_depth = max(0, self.label_depth - 1)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self.in_title = False
        elif t == "label" and self.label_depth > 0:
            self.label_depth -= 1
        elif len(t) == 2 and t[0] == "h" and t[1] in "123456" and self.heading_stack:
            entry = self.heading_stack.pop()
            entry["text"] = " ".join(entry["text"].split())
            self.headings.append(entry)
        elif t in {"a", "button"} and self.interactive_stack:
            item = self.interactive_stack.pop()
            item["text"] = " ".join(item["text"].split())
            self.interactive_done.append(item)

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_text += data
        for item in self.interactive_stack:
            item["text"] += data
        for item in self.heading_stack:
            item["text"] += data


def _audit_html(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get("html")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("html must be a non-empty string")
    parser = _A11yParser()
    parser.feed(raw)
    parser.close()

    findings: list[dict[str, Any]] = []

    if parser.has_html and not parser.html_lang:
        findings.append({
            "rule": "html-has-lang",
            "severity": "error",
            "line": 1,
            "message": "<html> element is missing a non-empty lang attribute.",
        })
    if parser.has_html and (not parser.has_title or not parser.title_text.strip()):
        findings.append({
            "rule": "document-title",
            "severity": "warning",
            "line": 1,
            "message": "Document is missing a non-empty <title> element.",
        })

    # Headings
    h1_count = sum(1 for h in parser.headings if h["level"] == 1)
    if parser.headings and h1_count == 0:
        findings.append({
            "rule": "heading-missing-h1",
            "severity": "warning",
            "line": parser.headings[0]["line"],
            "message": "Page has headings but no <h1>.",
        })
    elif h1_count > 1:
        findings.append({
            "rule": "heading-multiple-h1",
            "severity": "info",
            "line": next(h["line"] for h in parser.headings if h["level"] == 1),
            "message": f"Document contains {h1_count} <h1> elements; prefer a single main <h1>.",
        })
    prev_lvl = 0
    for h in parser.headings:
        if prev_lvl and h["level"] > prev_lvl + 1:
            findings.append({
                "rule": "heading-order",
                "severity": "warning",
                "line": h["line"],
                "message": f"Heading level skipped from <h{prev_lvl}> to <h{h['level']}>.",
            })
        prev_lvl = h["level"]

    # Images
    for img in parser.images:
        if not img["has_alt"]:
            findings.append({
                "rule": "image-alt",
                "severity": "error",
                "line": img["line"],
                "message": "<img> is missing an alt attribute.",
            })

    # Form labels
    for ctrl in parser.controls:
        has_label = bool(
            ctrl["wrapped"]
            or (ctrl["id"] and ctrl["id"] in parser.label_fors)
            or ctrl["aria_label"]
            or ctrl["aria_labelledby"]
            or ctrl["title"]
        )
        if not has_label:
            findings.append({
                "rule": "form-label",
                "severity": "error",
                "line": ctrl["line"],
                "message": f"<{ctrl['tag']} type='{ctrl['type']}'> lacks an associated label or aria-label.",
            })

    # Duplicate IDs & dangling ARIA refs
    id_counts = Counter(eid for eid, _ in parser.ids)
    id_set = set(id_counts.keys())
    reported_dups: set[str] = set()
    for eid, line in parser.ids:
        if id_counts[eid] > 1 and eid not in reported_dups:
            reported_dups.add(eid)
            findings.append({
                "rule": "duplicate-id",
                "severity": "error",
                "line": line,
                "message": f"Duplicate id='{eid}' found ({id_counts[eid]} occurrences).",
            })
    for ref in parser.aria_refs:
        if ref["target"] not in id_set:
            findings.append({
                "rule": "aria-dangling-ref",
                "severity": "error",
                "line": ref["line"],
                "message": f"{ref['attr']} on <{ref['tag']}> references missing id '{ref['target']}'.",
            })

    # Links & buttons
    for item in parser.interactive_done:
        label = item["aria_label"] or item["text"]
        if not label:
            findings.append({
                "rule": f"{item['tag']}-name",
                "severity": "error",
                "line": item["line"],
                "message": f"<{item['tag']}> has no accessible text or aria-label.",
            })
        elif item["tag"] == "a" and label.lower() in _GENERIC_LINK_TEXT:
            findings.append({
                "rule": "link-text-clarity",
                "severity": "warning",
                "line": item["line"],
                "message": f"Generic link text '{label}'; use descriptive text.",
            })

    findings.extend(parser.aria_issues)
    findings.extend(parser.tap_issues)
    findings.extend(parser.contrast_issues)
    findings.sort(key=lambda f: (f["line"], f["rule"]))

    counts = Counter(f["severity"] for f in findings)
    penalty = counts["error"] * 12 + counts["warning"] * 5 + counts["info"] * 2
    score = max(0, 100 - penalty)
    if score >= 90:
        grade = "A"
    elif score >= 80:
        grade = "B"
    elif score >= 70:
        grade = "C"
    elif score >= 60:
        grade = "D"
    else:
        grade = "F"

    return {
        "score": score,
        "grade": grade,
        "counts": {
            "total": len(findings),
            "error": counts["error"],
            "warning": counts["warning"],
            "info": counts["info"],
        },
        "findings": findings,
    }


def _summarize_landmarks(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get("html")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("html must be a non-empty string")
    parser = _A11yParser()
    parser.feed(raw)
    parser.close()
    return {
        "has_main": any(lm["role"] == "main" for lm in parser.landmarks),
        "landmarks": parser.landmarks,
        "headings": parser.headings,
    }


def _check_contrast(args: dict[str, Any]) -> dict[str, Any]:
    fg = args.get("foreground")
    bg = args.get("background")
    if not isinstance(fg, str) or not isinstance(bg, str):
        raise ValueError("foreground and background must be hex color strings")
    return contrast_ratio(fg, bg)


_HANDLERS = {
    "audit_html": _audit_html,
    "check_contrast": _check_contrast,
    "summarize_landmarks": _summarize_landmarks,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        return {"ok": True, "result": handler(arguments)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="HTML Accessibility Auditor MCP plugin")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    res = handle_tool(ns.tool, parsed_args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
