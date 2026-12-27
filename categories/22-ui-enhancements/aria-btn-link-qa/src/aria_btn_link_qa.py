"""Button vs Link Semantics & Clickable QA (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from html.parser import HTMLParser
from typing import Any

PLUGIN_ID = "superai-aria-btn-link-qa"

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}
NON_INTERACTIVE_TAGS = {"div", "span", "p", "li", "section", "article", "td", "tr", "img", "svg", "i"}
VAGUE_LINK_TEXTS = {"click here", "here", "more", "read more", "learn more", "details", "link", "点击这里", "了解更多", "详情"}
ACTION_VERB_HINTS = {"save", "delete", "remove", "submit", "cancel", "close", "open", "toggle", "copy", "reset", "confirm"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_interactive_semantics",
        "description": (
            "Audit HTML for href='#' button misuse, javascript: links, clickable divs/spans, "
            "nested interactive elements, and buttons missing explicit type."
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
        "name": "audit_accessible_names",
        "description": (
            "Check interactive buttons and links for empty accessible names (e.g. icon-only "
            "buttons) and vague generic link labels."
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
        "name": "audit_controls_markup",
        "description": (
            "Run combined interactive-semantics and accessible-name checks with a "
            "compliance score and remediation guidance."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML markup to audit."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "classify_action_element",
        "description": (
            "Recommend native <a href>, <button type='button'>, or <button type='submit'> "
            "semantics for a UI action specification."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "changes_url": {"type": "boolean", "description": "Action navigates to a new URL."},
                "submits_form": {"type": "boolean", "description": "Action submits an HTML form."},
                "opens_modal": {"type": "boolean", "description": "Action opens a modal/menu/drawer."},
                "mutates_state": {"type": "boolean", "description": "Action triggers state change."},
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

    def img_alt_text(self) -> str:
        alts: list[str] = []
        for ch in self.children:
            if ch.tag == "img" and ch.attrs.get("alt", "").strip():
                alts.append(ch.attrs["alt"].strip())
            alts.append(ch.img_alt_text())
        return " ".join(a for a in alts if a)

    def accessible_name(self) -> str:
        for attr in ("aria-label", "title"):
            val = self.attrs.get(attr, "").strip()
            if val:
                return val
        if self.attrs.get("aria-labelledby", "").strip():
            return self.attrs["aria-labelledby"].strip()
        txt = self.text_content()
        if txt:
            return txt
        return self.img_alt_text()

    def is_native_interactive(self) -> bool:
        if self.tag == "button":
            return True
        if self.tag == "a" and "href" in self.attrs:
            return True
        if self.tag in {"input", "select", "textarea", "summary"}:
            return True
        return False

    def is_interactive(self) -> bool:
        if self.is_native_interactive():
            return True
        role = self.attrs.get("role", "").strip().lower()
        return role in {"button", "link", "checkbox", "radio", "switch", "tab", "menuitem"}

    def interactive_ancestor(self) -> _Node | None:
        cur = self.parent
        while cur is not None:
            if cur.is_interactive():
                return cur
            cur = cur.parent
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


def _parse(markup: str) -> list[_Node]:
    if not isinstance(markup, str):
        raise ValueError("html must be a string.")
    col = _Collector()
    col.feed(markup)
    col.close()
    return col.nodes


def _issue(rule: str, severity: str, line: int, tag: str, message: str, fix: str) -> dict[str, Any]:
    return {"rule": rule, "severity": severity, "line": line, "tag": tag, "message": message, "fix": fix}


def audit_interactive_semantics(html_markup: str) -> dict[str, Any]:
    """Audit button vs link semantics, clickable containers, and nesting."""
    nodes = _parse(html_markup)
    issues: list[dict[str, Any]] = []

    for node in nodes:
        role = node.attrs.get("role", "").strip().lower()
        has_onclick = "onclick" in node.attrs or "@click" in node.attrs or "v-on:click" in node.attrs

        if node.is_interactive():
            anc = node.interactive_ancestor()
            if anc is not None:
                issues.append(_issue(
                    "nested-interactive", "error", node.line, node.tag,
                    f"Interactive <{node.tag}> is nested inside interactive <{anc.tag}>.",
                    "Separate interactive controls as siblings rather than nesting them.",
                ))

        if node.tag == "a":
            href = node.attrs.get("href", "").strip()
            low_href = href.lower().replace(" ", "")
            if "href" not in node.attrs and has_onclick:
                issues.append(_issue(
                    "anchor-no-href-onclick", "error", node.line, "a",
                    "<a> without href uses a click handler; not keyboard-focusable.",
                    "Use <button type='button'> for in-page actions.",
                ))
            elif low_href in {"#", "#!", ""} and "href" in node.attrs:
                issues.append(_issue(
                    "anchor-hash-button-misuse", "error", node.line, "a",
                    f"<a href='{href}'> acts as a placeholder button instead of a navigation link.",
                    "Replace with <button type='button'> unless navigating to a real fragment/URL.",
                ))
            elif low_href.startswith("javascript:"):
                issues.append(_issue(
                    "anchor-javascript-href", "error", node.line, "a",
                    "<a> uses javascript: pseudo-URL.",
                    "Replace with <button type='button'> and an event listener.",
                ))
            elif role == "button":
                issues.append(_issue(
                    "anchor-role-button", "warning", node.line, "a",
                    "<a role='button'> overrides native link semantics (Space key won't activate).",
                    "Use a native <button type='button'> element instead.",
                ))
            else:
                txt = node.text_content().strip().lower()
                if txt in ACTION_VERB_HINTS and has_onclick:
                    issues.append(_issue(
                        "link-looks-like-action", "warning", node.line, "a",
                        f"Link text '{txt}' with click handler looks like a button action.",
                        "Verify whether <button type='button'> is more semantically accurate.",
                    ))

        if node.tag == "button":
            btn_type = node.attrs.get("type", "").strip().lower()
            if not btn_type:
                issues.append(_issue(
                    "button-missing-type", "warning", node.line, "button",
                    "<button> omits explicit type attribute (defaults to 'submit' inside forms).",
                    "Add type='button' for non-submit buttons or type='submit' explicitly.",
                ))
            elif btn_type not in {"button", "submit", "reset"}:
                issues.append(_issue(
                    "button-invalid-type", "error", node.line, "button",
                    f"Invalid button type='{btn_type}'.",
                    "Use 'button', 'submit', or 'reset'.",
                ))
            if role == "link":
                issues.append(_issue(
                    "button-role-link", "warning", node.line, "button",
                    "<button role='link'> overrides native button semantics.",
                    "Use a native <a href='...'> for navigation.",
                ))

        if node.tag in NON_INTERACTIVE_TAGS and (has_onclick or role in {"button", "link"}):
            if has_onclick and role not in {"button", "link"}:
                issues.append(_issue(
                    "clickable-non-interactive", "error", node.line, node.tag,
                    f"<{node.tag}> has a click handler without button/link semantics.",
                    "Replace with <button type='button'> or <a href='...'>.",
                ))
            elif role in {"button", "link"} and node.attrs.get("tabindex") is None:
                issues.append(_issue(
                    "aria-control-missing-tabindex", "error", node.line, node.tag,
                    f"<{node.tag} role='{role}'> is missing tabindex='0' for keyboard focus.",
                    "Prefer native <button>/<a>, or add tabindex='0' plus Enter/Space handlers.",
                ))
            elif role == "button":
                issues.append(_issue(
                    "non-native-role-button", "warning", node.line, node.tag,
                    f"<{node.tag} role='button'> simulates a native button.",
                    "Prefer native <button type='button'> for free keyboard & focus support.",
                ))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "elements_scanned": len(nodes),
            "errors": errors,
            "warnings": warnings,
            "passed": errors == 0,
        },
        "issues": issues,
    }


def audit_accessible_names(html_markup: str) -> dict[str, Any]:
    """Check interactive elements for missing names and vague link labels."""
    nodes = _parse(html_markup)
    issues: list[dict[str, Any]] = []
    controls = 0

    for node in nodes:
        if not node.is_interactive():
            continue
        controls += 1
        name = node.accessible_name().strip()
        if not name:
            is_icon = any(ch.tag in {"svg", "i", "img"} for ch in node.children)
            rule = "icon-button-missing-label" if (node.tag == "button" and is_icon) else "interactive-missing-name"
            issues.append(_issue(
                rule, "error", node.line, node.tag,
                f"Interactive <{node.tag}> has no accessible name.",
                "Add descriptive visible text or aria-label.",
            ))
        elif node.tag == "a" and name.lower() in VAGUE_LINK_TEXTS:
            issues.append(_issue(
                "link-vague-label", "warning", node.line, "a",
                f"Link text '{name}' is non-descriptive out of context.",
                "Use specific link text describing the destination (e.g. 'View pricing plans').",
            ))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "controls_checked": controls,
            "errors": errors,
            "warnings": warnings,
            "passed": errors == 0,
        },
        "issues": issues,
    }


def audit_controls_markup(html_markup: str) -> dict[str, Any]:
    """Run combined semantic and accessible-name checks."""
    sem = audit_interactive_semantics(html_markup)
    names = audit_accessible_names(html_markup)
    all_issues = sem["issues"] + names["issues"]
    errors = sum(1 for i in all_issues if i["severity"] == "error")
    warnings = sum(1 for i in all_issues if i["severity"] == "warning")
    score = round(max(0.0, 100.0 - errors * 18 - warnings * 6), 1)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "controls_checked": names["summary"]["controls_checked"],
            "errors": errors,
            "warnings": warnings,
            "score": score,
            "passed": errors == 0,
        },
        "issues": all_issues,
    }


def classify_action_element(
    changes_url: bool = False,
    submits_form: bool = False,
    opens_modal: bool = False,
    mutates_state: bool = False,
) -> dict[str, Any]:
    """Recommend native HTML element semantics for a UI action."""
    if submits_form:
        elem = '<button type="submit">'
        reason = "Form submission requires a submit button for Enter-key and native validation."
    elif changes_url and not opens_modal and not mutates_state:
        elem = '<a href="/target-path">'
        reason = "Pure URL navigation should use a native anchor so middle-click and history work."
    else:
        elem = '<button type="button">'
        reason = "In-page state changes, toggles, or modals belong on a native button."
    return {
        "plugin_id": PLUGIN_ID,
        "recommended_element": elem,
        "reason": reason,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_interactive_semantics":
        return audit_interactive_semantics(args.get("html", ""))
    if name == "audit_accessible_names":
        return audit_accessible_names(args.get("html", ""))
    if name == "audit_controls_markup":
        return audit_controls_markup(args.get("html", ""))
    if name == "classify_action_element":
        return classify_action_element(
            changes_url=bool(args.get("changes_url", False)),
            submits_form=bool(args.get("submits_form", False)),
            opens_modal=bool(args.get("opens_modal", False)),
            mutates_state=bool(args.get("mutates_state", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Button vs Link Semantics & Clickable QA CLI")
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
