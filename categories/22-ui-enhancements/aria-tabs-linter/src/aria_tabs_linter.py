"""Tabs, Accordion & Disclosure ARIA Auditor (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from html.parser import HTMLParser
from typing import Any

PLUGIN_ID = "superai-aria-tabs-linter"

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}
HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_tabs_aria",
        "description": (
            "Audit HTML markup for WAI-ARIA tablist, tab, and tabpanel role nesting, "
            "aria-selected state, aria-controls/aria-labelledby links, and roving tabindex."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {
                    "type": "string",
                    "description": "HTML markup containing tablist/tab/tabpanel elements.",
                },
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_disclosure_aria",
        "description": (
            "Audit HTML accordion and disclosure triggers for aria-expanded boolean validity, "
            "aria-controls target existence, native button semantics, and hidden state parity."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {
                    "type": "string",
                    "description": "HTML markup containing accordion or disclosure widgets.",
                },
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_widget_markup",
        "description": (
            "Run combined tabs, disclosure, and duplicate-ID ARIA checks over HTML markup "
            "and compute an overall compliance score."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {
                    "type": "string",
                    "description": "HTML snippet to inspect.",
                },
            },
            "required": ["html"],
        },
    },
    {
        "name": "generate_accessible_tabs_html",
        "description": (
            "Generate clean zero-CDN WAI-ARIA tablist/tab/tabpanel HTML markup with valid "
            "bidirectional id, aria-controls, aria-labelledby, and aria-selected attributes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tabs": {
                    "type": "array",
                    "description": "List of tab definitions with id, label, and content.",
                    "items": {"type": "object"},
                },
                "group_label": {
                    "type": "string",
                    "description": "Accessible label for the tablist container.",
                },
                "active_index": {
                    "type": "integer",
                    "description": "Zero-based index of the initially selected tab (default 0).",
                },
            },
            "required": ["tabs"],
        },
    },
]


class _DomNode:
    """Lightweight DOM node captured by stdlib HTMLParser."""

    def __init__(self, tag: str, attrs: dict[str, str], line: int, parent: _DomNode | None) -> None:
        self.tag = tag.lower()
        self.attrs = attrs
        self.line = line
        self.parent = parent
        self.children: list[_DomNode] = []
        self.text_parts: list[str] = []

    def text_content(self) -> str:
        parts = list(self.text_parts)
        for child in self.children:
            parts.append(child.text_content())
        return " ".join(p.strip() for p in parts if p.strip())

    def ancestor_with_role(self, role: str) -> _DomNode | None:
        cur = self.parent
        while cur is not None:
            if cur.attrs.get("role", "").strip().lower() == role:
                return cur
            cur = cur.parent
        return None

    def has_ancestor_tag(self, tags: set[str]) -> bool:
        cur = self.parent
        while cur is not None:
            if cur.tag in tags:
                return True
            cur = cur.parent
        return False

    def accessible_name(self) -> str:
        for attr in ("aria-label", "title"):
            val = self.attrs.get(attr, "").strip()
            if val:
                return val
        return self.text_content()


class _DomCollector(HTMLParser):
    """Collects all HTML elements with parent pointers and line numbers."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.nodes: list[_DomNode] = []
        self.stack: list[_DomNode] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map: dict[str, str] = {}
        for k, v in attrs:
            key = k.lower()
            attr_map[key] = "" if v is None else str(v)
        parent = self.stack[-1] if self.stack else None
        line, _ = self.getpos()
        node = _DomNode(tag, attr_map, line, parent)
        if parent is not None:
            parent.children.append(node)
        self.nodes.append(node)
        if tag.lower() not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map: dict[str, str] = {}
        for k, v in attrs:
            attr_map[k.lower()] = "" if v is None else str(v)
        parent = self.stack[-1] if self.stack else None
        line, _ = self.getpos()
        node = _DomNode(tag, attr_map, line, parent)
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


def _parse_dom(markup: str) -> tuple[list[_DomNode], dict[str, list[_DomNode]]]:
    if not isinstance(markup, str):
        raise ValueError("html must be a string.")
    collector = _DomCollector()
    collector.feed(markup)
    collector.close()
    by_id: dict[str, list[_DomNode]] = {}
    for node in collector.nodes:
        el_id = node.attrs.get("id", "").strip()
        if el_id:
            by_id.setdefault(el_id, []).append(node)
    return collector.nodes, by_id


def _issue(rule: str, severity: str, line: int, tag: str, message: str, fix: str) -> dict[str, Any]:
    return {
        "rule": rule,
        "severity": severity,
        "line": line,
        "tag": tag,
        "message": message,
        "fix": fix,
    }


def _severity_counts(issues: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"error": 0, "warning": 0}
    for item in issues:
        sev = item["severity"]
        if sev in counts:
            counts[sev] += 1
    return counts


def _score_issues(issues: list[dict[str, Any]]) -> float:
    penalty = sum(18 if i["severity"] == "error" else 6 for i in issues)
    return round(max(0.0, 100.0 - penalty), 1)


def audit_tabs_aria(html_markup: str) -> dict[str, Any]:
    """Audit tablist, tab, and tabpanel ARIA semantics and ID wiring."""
    nodes, by_id = _parse_dom(html_markup)
    issues: list[dict[str, Any]] = []

    tablists = [n for n in nodes if n.attrs.get("role", "").strip().lower() == "tablist"]
    tabs = [n for n in nodes if n.attrs.get("role", "").strip().lower() == "tab"]
    panels = [n for n in nodes if n.attrs.get("role", "").strip().lower() == "tabpanel"]

    for tl in tablists:
        if not (tl.attrs.get("aria-label", "").strip() or tl.attrs.get("aria-labelledby", "").strip()):
            issues.append(_issue(
                "tablist-missing-label", "warning", tl.line, tl.tag,
                "role='tablist' has neither aria-label nor aria-labelledby.",
                "Add aria-label or aria-labelledby referencing a visible heading.",
            ))
        tl_tabs = [t for t in tabs if t.ancestor_with_role("tablist") is tl]
        if not tl_tabs:
            issues.append(_issue(
                "tablist-empty", "error", tl.line, tl.tag,
                "role='tablist' contains no descendant role='tab' elements.",
                "Place at least one role='tab' button inside the tablist.",
            ))
            continue
        selected_tabs = [t for t in tl_tabs if t.attrs.get("aria-selected", "").strip().lower() == "true"]
        if len(selected_tabs) == 0:
            issues.append(_issue(
                "tablist-no-selected-tab", "error", tl.line, tl.tag,
                "No tab inside tablist has aria-selected='true'.",
                "Mark exactly one active tab with aria-selected='true' and tabindex='0'.",
            ))
        elif len(selected_tabs) > 1:
            issues.append(_issue(
                "tablist-multiple-selected", "error", tl.line, tl.tag,
                f"Tablist has {len(selected_tabs)} tabs with aria-selected='true'.",
                "Only one tab in a single-select tablist may be aria-selected='true'.",
            ))

    panel_ids = {p.attrs.get("id", "").strip() for p in panels if p.attrs.get("id", "").strip()}
    for tab in tabs:
        if tab.ancestor_with_role("tablist") is None:
            issues.append(_issue(
                "tab-outside-tablist", "error", tab.line, tab.tag,
                "role='tab' is not nested inside a role='tablist' container.",
                "Wrap related tabs inside a parent element with role='tablist'.",
            ))
        sel = tab.attrs.get("aria-selected", "").strip().lower()
        if sel not in {"true", "false"}:
            issues.append(_issue(
                "tab-invalid-aria-selected", "error", tab.line, tab.tag,
                f"role='tab' has missing or invalid aria-selected='{sel}'.",
                "Set aria-selected to 'true' for the active tab and 'false' for inactive tabs.",
            ))
        controls = tab.attrs.get("aria-controls", "").strip()
        if not controls:
            issues.append(_issue(
                "tab-missing-aria-controls", "error", tab.line, tab.tag,
                "role='tab' is missing aria-controls pointing to its tabpanel.",
                "Add aria-controls='<panel-id>' matching the controlled tabpanel id.",
            ))
        elif controls not in by_id:
            issues.append(_issue(
                "tab-dangling-aria-controls", "error", tab.line, tab.tag,
                f"aria-controls='{controls}' does not match any element id.",
                "Ensure a role='tabpanel' element exists with that exact id.",
            ))
        elif controls not in panel_ids:
            issues.append(_issue(
                "tab-controls-not-tabpanel", "warning", tab.line, tab.tag,
                f"aria-controls='{controls}' targets an element without role='tabpanel'.",
                "Add role='tabpanel' to the target panel element.",
            ))
        if not tab.accessible_name():
            issues.append(_issue(
                "tab-missing-name", "error", tab.line, tab.tag,
                "role='tab' has no accessible name.",
                "Provide visible tab label text or aria-label.",
            ))
        tabindex = tab.attrs.get("tabindex", "").strip()
        if sel == "false" and tabindex == "0":
            issues.append(_issue(
                "tab-roving-tabindex-inactive", "warning", tab.line, tab.tag,
                "Inactive tab has tabindex='0'; expected '-1' for roving tabindex.",
                "Use tabindex='0' on the active tab and tabindex='-1' on inactive tabs.",
            ))
        if sel == "true" and tabindex == "-1":
            issues.append(_issue(
                "tab-roving-tabindex-active", "warning", tab.line, tab.tag,
                "Active tab has tabindex='-1' and cannot be reached by Tab key.",
                "Set tabindex='0' on the active tab.",
            ))

    tab_ids = {t.attrs.get("id", "").strip() for t in tabs if t.attrs.get("id", "").strip()}
    for panel in panels:
        labelled_by = panel.attrs.get("aria-labelledby", "").strip()
        aria_label = panel.attrs.get("aria-label", "").strip()
        if not labelled_by and not aria_label:
            issues.append(_issue(
                "tabpanel-missing-label", "error", panel.line, panel.tag,
                "role='tabpanel' has neither aria-labelledby nor aria-label.",
                "Add aria-labelledby='<tab-id>' linking back to its controlling tab.",
            ))
        elif labelled_by:
            refs = [r for r in labelled_by.split() if r]
            missing = [r for r in refs if r not in by_id]
            if missing:
                issues.append(_issue(
                    "tabpanel-dangling-labelledby", "error", panel.line, panel.tag,
                    f"aria-labelledby references missing id(s): {', '.join(missing)}.",
                    "Match aria-labelledby with the exact id of the controlling role='tab'.",
                ))
            elif not any(r in tab_ids for r in refs):
                issues.append(_issue(
                    "tabpanel-labelledby-not-tab", "warning", panel.line, panel.tag,
                    f"aria-labelledby='{labelled_by}' does not reference a role='tab' element.",
                    "Point aria-labelledby to the tab button controlling this panel.",
                ))

    counts = _severity_counts(issues)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "tablists": len(tablists),
            "tabs": len(tabs),
            "tabpanels": len(panels),
            "errors": counts["error"],
            "warnings": counts["warning"],
            "score": _score_issues(issues),
            "passed": counts["error"] == 0,
        },
        "issues": issues,
    }


def audit_disclosure_aria(html_markup: str) -> dict[str, Any]:
    """Audit accordion and disclosure triggers using aria-expanded."""
    nodes, by_id = _parse_dom(html_markup)
    issues: list[dict[str, Any]] = []
    triggers = [n for n in nodes if "aria-expanded" in n.attrs]

    for trg in triggers:
        expanded = trg.attrs.get("aria-expanded", "").strip().lower()
        if expanded not in {"true", "false"}:
            issues.append(_issue(
                "disclosure-invalid-expanded", "error", trg.line, trg.tag,
                f"aria-expanded='{expanded}' must be 'true' or 'false'.",
                "Set aria-expanded to the literal boolean string 'true' or 'false'.",
            ))
        if trg.tag not in {"button", "a", "summary"} and trg.attrs.get("role", "").lower() != "button":
            issues.append(_issue(
                "disclosure-non-button", "warning", trg.line, trg.tag,
                f"<{trg.tag}> uses aria-expanded without native button semantics.",
                "Use a <button type='button'> element for accordion/disclosure triggers.",
            ))
        if not trg.accessible_name():
            issues.append(_issue(
                "disclosure-missing-name", "error", trg.line, trg.tag,
                "Disclosure trigger has no accessible name.",
                "Add visible trigger text or aria-label.",
            ))
        controls = trg.attrs.get("aria-controls", "").strip()
        if not controls:
            issues.append(_issue(
                "disclosure-missing-controls", "warning", trg.line, trg.tag,
                "Element with aria-expanded is missing aria-controls.",
                "Link trigger to its collapsible panel via aria-controls='<panel-id>'.",
            ))
        else:
            targets = by_id.get(controls, [])
            if not targets:
                issues.append(_issue(
                    "disclosure-dangling-controls", "error", trg.line, trg.tag,
                    f"aria-controls='{controls}' does not match any element id.",
                    "Add the matching id attribute to the controlled content region.",
                ))
            else:
                panel = targets[0]
                is_hidden = "hidden" in panel.attrs or panel.attrs.get("aria-hidden", "").lower() == "true"
                if expanded == "false" and not is_hidden:
                    issues.append(_issue(
                        "disclosure-collapsed-but-visible", "warning", panel.line, panel.tag,
                        f"Trigger aria-expanded='false' but target '#{controls}' lacks hidden/aria-hidden.",
                        "Add hidden attribute when the panel is collapsed.",
                    ))
                if expanded == "true" and is_hidden:
                    issues.append(_issue(
                        "disclosure-expanded-but-hidden", "error", panel.line, panel.tag,
                        f"Trigger aria-expanded='true' while target '#{controls}' is hidden.",
                        "Remove hidden / aria-hidden='true' when the panel is expanded.",
                    ))
                if panel.attrs.get("role", "").lower() == "region":
                    if not (panel.attrs.get("aria-labelledby", "").strip() or panel.attrs.get("aria-label", "").strip()):
                        issues.append(_issue(
                            "accordion-region-missing-label", "warning", panel.line, panel.tag,
                            f"Accordion region '#{controls}' lacks aria-labelledby or aria-label.",
                            "Reference the accordion header button id via aria-labelledby.",
                        ))
        if trg.tag == "button" and trg.parent is not None and trg.parent.tag in HEADING_TAGS:
            pass
        elif trg.has_ancestor_tag({"p", "li"}):
            issues.append(_issue(
                "disclosure-inside-text-block", "warning", trg.line, trg.tag,
                "Accordion/disclosure trigger appears inside <p> or <li> instead of a heading wrapper.",
                "For accordion headers, wrap the trigger button inside <h2>–<h6>.",
            ))

    counts = _severity_counts(issues)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "triggers": len(triggers),
            "errors": counts["error"],
            "warnings": counts["warning"],
            "score": _score_issues(issues),
            "passed": counts["error"] == 0,
        },
        "issues": issues,
    }


def audit_widget_markup(html_markup: str) -> dict[str, Any]:
    """Run tabs, disclosure, and duplicate-ID ARIA checks in one pass."""
    _, by_id = _parse_dom(html_markup)
    tabs_res = audit_tabs_aria(html_markup)
    disc_res = audit_disclosure_aria(html_markup)

    dup_issues: list[dict[str, Any]] = []
    for el_id, matches in by_id.items():
        if len(matches) > 1:
            dup_issues.append(_issue(
                "duplicate-id", "error", matches[1].line, matches[1].tag,
                f"Duplicate id='{el_id}' found {len(matches)} times; breaks ARIA linkage.",
                "Make every id unique across tabs, tabpanels, and disclosure regions.",
            ))

    all_issues = tabs_res["issues"] + disc_res["issues"] + dup_issues
    counts = _severity_counts(all_issues)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "tabs": tabs_res["summary"]["tabs"],
            "tabpanels": tabs_res["summary"]["tabpanels"],
            "disclosure_triggers": disc_res["summary"]["triggers"],
            "duplicate_ids": len(dup_issues),
            "errors": counts["error"],
            "warnings": counts["warning"],
            "score": _score_issues(all_issues),
            "passed": counts["error"] == 0,
        },
        "issues": all_issues,
    }


def generate_accessible_tabs_html(
    tabs: list[dict[str, Any]],
    group_label: str = "Content sections",
    active_index: int = 0,
) -> dict[str, Any]:
    """Generate clean zero-CDN WAI-ARIA tablist/tab/tabpanel HTML."""
    if not isinstance(tabs, list) or not tabs:
        raise ValueError("tabs must be a non-empty list.")
    if active_index < 0 or active_index >= len(tabs):
        active_index = 0

    buttons: list[str] = []
    panels: list[str] = []
    for idx, item in enumerate(tabs):
        if not isinstance(item, dict):
            raise ValueError(f"Tab entry at index {idx} must be an object.")
        raw_id = str(item.get("id") or f"tab-{idx + 1}").strip()
        safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in raw_id)
        label = html.escape(str(item.get("label") or f"Tab {idx + 1}"))
        content = html.escape(str(item.get("content") or ""))
        selected = "true" if idx == active_index else "false"
        tabindex = "0" if idx == active_index else "-1"
        hidden_attr = "" if idx == active_index else " hidden"
        buttons.append(
            f'  <button type="button" role="tab" id="tab-{safe_id}" '
            f'aria-selected="{selected}" aria-controls="panel-{safe_id}" '
            f'tabindex="{tabindex}">{label}</button>'
        )
        panels.append(
            f'<div role="tabpanel" id="panel-{safe_id}" '
            f'aria-labelledby="tab-{safe_id}" tabindex="0"{hidden_attr}>\n'
            f'  <p>{content}</p>\n'
            f'</div>'
        )

    snippet = (
        f'<div class="tabs-widget">\n'
        f'<div role="tablist" aria-label="{html.escape(group_label)}">\n'
        + "\n".join(buttons)
        + "\n</div>\n"
        + "\n".join(panels)
        + "\n</div>"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "tab_count": len(tabs),
        "active_index": active_index,
        "html": snippet,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_tabs_aria":
        return audit_tabs_aria(args.get("html", ""))
    if name == "audit_disclosure_aria":
        return audit_disclosure_aria(args.get("html", ""))
    if name == "audit_widget_markup":
        return audit_widget_markup(args.get("html", ""))
    if name == "generate_accessible_tabs_html":
        return generate_accessible_tabs_html(
            tabs=args.get("tabs", []),
            group_label=str(args.get("group_label", "Content sections")),
            active_index=int(args.get("active_index", 0)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Tabs, Accordion & Disclosure ARIA Auditor CLI")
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
