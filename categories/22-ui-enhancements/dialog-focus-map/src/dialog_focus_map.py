"""Pure-stdlib ARIA landmark and heading outline extractor, auditor, and Mermaid visualizer."""

from __future__ import annotations

import argparse
from collections import Counter
from html.parser import HTMLParser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-dialog-focus-map"

_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
_TAG_TO_LANDMARK = {
    "header": "banner",
    "nav": "navigation",
    "main": "main",
    "aside": "complementary",
    "footer": "contentinfo",
    "dialog": "dialog",
}
_ARIA_LANDMARKS = {"banner", "navigation", "main", "complementary", "contentinfo", "search", "region", "dialog", "alertdialog", "form"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_heading_outline",
        "description": "Extract h1-h6 headings from HTML and detect hierarchy issues.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "extract_landmark_tree",
        "description": "Extract nested ARIA/HTML5 landmark regions and flag duplicate unlabeled landmarks.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_page_structure",
        "description": "Run combined heading and landmark accessibility audits and compute a score.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "render_outline_mermaid",
        "description": "Export a Mermaid flowchart TD diagram of page landmarks and headings.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
]


class _StructureParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.headings: list[dict[str, Any]] = []
        self.landmark_root: dict[str, Any] = {"role": "document", "tag": "document", "label": "Page", "children": []}
        self._lm_stack: list[dict[str, Any]] = [self.landmark_root]
        self._tag_stack: list[tuple[str, bool]] = []
        self._active_heading: dict[str, Any] | None = None
        self.flat_landmarks: list[dict[str, Any]] = []

    def _detect_landmark(self, tag: str, amap: dict[str, str]) -> str | None:
        role = amap.get("role", "").lower().strip()
        if role in _ARIA_LANDMARKS:
            return role
        if tag in _TAG_TO_LANDMARK:
            return _TAG_TO_LANDMARK[tag]
        if tag == "section" and (amap.get("aria-label") or amap.get("aria-labelledby")):
            return "region"
        return None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        amap = {k.lower(): ("" if v is None else v) for k, v in attrs}
        lm_role = self._detect_landmark(t, amap)
        is_lm = lm_role is not None
        if is_lm and lm_role is not None:
            node: dict[str, Any] = {
                "role": lm_role,
                "tag": t,
                "id": amap.get("id", ""),
                "label": amap.get("aria-label", "").strip(),
                "labelledby": amap.get("aria-labelledby", "").strip(),
                "children": [],
            }
            self._lm_stack[-1]["children"].append(node)
            self.flat_landmarks.append(node)
            if t not in _VOID_TAGS:
                self._lm_stack.append(node)

        if t in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._active_heading = {
                "level": int(t[1]),
                "tag": t,
                "text": "",
                "landmark": self._lm_stack[-1]["role"],
            }

        if t not in _VOID_TAGS:
            self._tag_stack.append((t, is_lm))

    def handle_data(self, data: str) -> None:
        if self._active_heading is not None:
            self._active_heading["text"] += data

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if self._active_heading is not None and t == self._active_heading["tag"]:
            self._active_heading["text"] = " ".join(self._active_heading["text"].split())
            self.headings.append(self._active_heading)
            self._active_heading = None
        for idx in range(len(self._tag_stack) - 1, -1, -1):
            st_tag, was_lm = self._tag_stack[idx]
            if st_tag == t:
                for _, popped_lm in self._tag_stack[idx:]:
                    if popped_lm and len(self._lm_stack) > 1:
                        self._lm_stack.pop()
                del self._tag_stack[idx:]
                break


def _parse(markup: str) -> _StructureParser:
    if not isinstance(markup, str) or not markup.strip():
        raise ValueError("html must be a non-empty string")
    parser = _StructureParser()
    parser.feed(markup)
    return parser


def _nest_headings(headings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    root: list[dict[str, Any]] = []
    stack: list[dict[str, Any]] = []
    for h in headings:
        node = {"level": h["level"], "text": h["text"], "landmark": h["landmark"], "children": []}
        while stack and stack[-1]["level"] >= node["level"]:
            stack.pop()
        if stack:
            stack[-1]["children"].append(node)
        else:
            root.append(node)
        stack.append(node)
    return root


def extract_heading_outline(markup: str) -> dict[str, Any]:
    """Extract heading outline and flag skipped levels, empty titles, or h1 issues."""
    parser = _parse(markup)
    hs = parser.headings
    issues: list[dict[str, str]] = []
    h1_count = sum(1 for h in hs if h["level"] == 1)

    if hs and h1_count == 0:
        issues.append({"severity": "warning", "rule": "missing-h1", "message": "Document has headings but lacks an <h1>."})
    if h1_count > 1:
        issues.append({"severity": "warning", "rule": "multiple-h1", "message": f"Found {h1_count} <h1> elements; prefer a single primary <h1>."})

    prev_level = 0
    for h in hs:
        if not h["text"]:
            issues.append({"severity": "error", "rule": "empty-heading", "message": f"Empty <{h['tag']}> element breaks outline navigation."})
        if prev_level > 0 and h["level"] > prev_level + 1:
            issues.append(
                {
                    "severity": "warning",
                    "rule": "skipped-heading-level",
                    "message": f"Heading jumped from h{prev_level} to h{h['level']} ('{h['text'][:30]}').",
                }
            )
        prev_level = h["level"]

    return {
        "heading_count": len(hs),
        "h1_count": h1_count,
        "headings": hs,
        "outline": _nest_headings(hs),
        "issue_count": len(issues),
        "issues": issues,
    }


def extract_landmark_tree(markup: str) -> dict[str, Any]:
    """Extract nested ARIA/HTML5 landmarks and flag missing main or duplicate unlabeled regions."""
    parser = _parse(markup)
    lms = parser.flat_landmarks
    issues: list[dict[str, str]] = []
    role_counts = Counter(lm["role"] for lm in lms)

    if role_counts.get("main", 0) == 0:
        issues.append({"severity": "warning", "rule": "missing-main-landmark", "message": "Add a <main> landmark for primary page content."})
    if role_counts.get("main", 0) > 1:
        issues.append({"severity": "error", "rule": "multiple-main-landmarks", "message": f"Found {role_counts['main']} main landmarks; keep exactly one visible <main>."})

    for role, cnt in role_counts.items():
        if cnt > 1 and role in {"navigation", "complementary", "region", "banner", "contentinfo"}:
            unlabeled = sum(1 for lm in lms if lm["role"] == role and not (lm["label"] or lm["labelledby"]))
            if unlabeled > 0:
                issues.append(
                    {
                        "severity": "warning",
                        "rule": "duplicate-unlabeled-landmark",
                        "message": f"Found {cnt} '{role}' landmarks with {unlabeled} lacking aria-label or aria-labelledby.",
                    }
                )

    return {
        "landmark_count": len(lms),
        "role_counts": dict(role_counts),
        "tree": parser.landmark_root,
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_page_structure(markup: str) -> dict[str, Any]:
    """Run combined heading and landmark audits and compute an accessibility score."""
    h_report = extract_heading_outline(markup)
    l_report = extract_landmark_tree(markup)
    all_issues = h_report["issues"] + l_report["issues"]
    penalty = sum(20 if i["severity"] == "error" else 10 for i in all_issues)
    score = max(0, 100 - penalty)
    return {
        "score": score,
        "passed": score >= 80 and not any(i["severity"] == "error" for i in all_issues),
        "heading_count": h_report["heading_count"],
        "landmark_count": l_report["landmark_count"],
        "issue_count": len(all_issues),
        "issues": all_issues,
    }


def _safe_label(text: str) -> str:
    return text.replace('"', "'").replace("[", "(").replace("]", ")")


def render_outline_mermaid(markup: str) -> dict[str, Any]:
    """Render a Mermaid flowchart TD graph of landmarks and headings."""
    parser = _parse(markup)
    lines = ["flowchart TD", '    doc["Document"]']
    counter = 0

    def emit_lm(node: dict[str, Any], parent_id: str) -> None:
        nonlocal counter
        for ch in node["children"]:
            counter += 1
            nid = f"lm_{counter}"
            lbl = ch["role"] + (f": {ch['label']}" if ch["label"] else "")
            lines.append(f'    {nid}["{_safe_label(lbl)}"]')
            lines.append(f"    {parent_id} --> {nid}")
            emit_lm(ch, nid)

    emit_lm(parser.landmark_root, "doc")
    for idx, h in enumerate(parser.headings, start=1):
        hid = f"h_{idx}"
        lbl = f"h{h['level']}: {h['text'][:28] or '(empty)'}"
        lines.append(f'    {hid}(["{_safe_label(lbl)}"])')
        lines.append(f"    doc -.-> {hid}")

    return {
        "landmark_count": len(parser.flat_landmarks),
        "heading_count": len(parser.headings),
        "mermaid": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-dialog-focus-map."""
    args = arguments or {}
    if name in {"extract_heading_outline", "extract_landmark_tree", "audit_page_structure", "render_outline_mermaid"}:
        if "html" not in args:
            raise ValueError("Missing required argument: html")
    if name == "extract_heading_outline":
        return extract_heading_outline(str(args["html"]))
    if name == "extract_landmark_tree":
        return extract_landmark_tree(str(args["html"]))
    if name == "audit_page_structure":
        return audit_page_structure(str(args["html"]))
    if name == "render_outline_mermaid":
        return render_outline_mermaid(str(args["html"]))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ARIA Landmark & Heading Outline Visualizer")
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
