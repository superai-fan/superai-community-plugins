"""Pure-stdlib static WAI-ARIA APG auditor for dialogs, drawers, tabs, accordions, and comboboxes."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-aria-dialog-lint"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_dialog_pattern",
        "description": "Audit dialog, alertdialog, and drawer markup against WAI-ARIA APG guidelines.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_tabs_pattern",
        "description": "Audit tablist, tab, and tabpanel wiring and roving tabindex.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_combobox_accordion",
        "description": "Audit combobox and accordion disclosure ARIA attributes.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_aria_components",
        "description": "Run all WAI-ARIA component audits on an HTML snippet and compute an overall score.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
]

_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


class _DOMNode:
    def __init__(self, tag: str, attrs: dict[str, str], parent: _DOMNode | None = None) -> None:
        self.tag = tag
        self.attrs = attrs
        self.parent = parent
        self.children: list[_DOMNode] = []
        self.text_parts: list[str] = []

    def all_nodes(self) -> list[_DOMNode]:
        out = [self]
        for ch in self.children:
            out.extend(ch.all_nodes())
        return out

    def text_content(self) -> str:
        parts = list(self.text_parts)
        for ch in self.children:
            parts.append(ch.text_content())
        return " ".join(p.strip() for p in parts if p.strip())


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.root = _DOMNode("root", {})
        self.stack: list[_DOMNode] = [self.root]
        self.ids: set[str] = set()
        self.duplicate_ids: list[str] = []
        self.label_fors: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        amap = {k.lower(): (v or "") for k, v in attrs}
        node_id = amap.get("id", "").strip()
        if node_id:
            if node_id in self.ids:
                self.duplicate_ids.append(node_id)
            self.ids.add(node_id)
        if t == "label" and amap.get("for"):
            self.label_fors.add(amap["for"])
        node = _DOMNode(t, amap, parent=self.stack[-1])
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


def _parse_html(markup: str) -> _TreeBuilder:
    if not isinstance(markup, str) or not markup.strip():
        raise ValueError("html must be a non-empty string")
    builder = _TreeBuilder()
    builder.feed(markup)
    return builder


def _add_issue(
    issues: list[dict[str, str]],
    severity: str,
    rule: str,
    target: str,
    en: str,
    zh: str,
) -> None:
    issues.append(
        {
            "severity": severity,
            "rule": rule,
            "target": target,
            "message_en": en,
            "message_zh": zh,
        }
    )


def _has_valid_name(node: _DOMNode, tree: _TreeBuilder) -> bool:
    if node.attrs.get("aria-label", "").strip():
        return True
    labelledby = node.attrs.get("aria-labelledby", "").strip()
    if labelledby:
        refs = labelledby.split()
        return all(ref in tree.ids for ref in refs)
    nid = node.attrs.get("id", "")
    if nid and nid in tree.label_fors:
        return True
    return False


def _score_issues(issues: list[dict[str, str]]) -> int:
    penalty = 0
    for item in issues:
        if item["severity"] == "error":
            penalty += 20
        elif item["severity"] == "warning":
            penalty += 10
        else:
            penalty += 4
    return max(0, 100 - penalty)


def _audit_dialogs_from_tree(tree: _TreeBuilder) -> tuple[int, list[dict[str, str]]]:
    issues: list[dict[str, str]] = []
    dialogs = [
        n for n in tree.root.all_nodes()
        if n.tag == "dialog" or n.attrs.get("role", "").lower() in {"dialog", "alertdialog"}
    ]
    for node in dialogs:
        target = node.attrs.get("id") or node.attrs.get("role") or node.tag
        labelledby = node.attrs.get("aria-labelledby", "").strip()
        if labelledby:
            missing_refs = [r for r in labelledby.split() if r not in tree.ids]
            if missing_refs:
                _add_issue(
                    issues,
                    "error",
                    "dialog-broken-labelledby",
                    target,
                    f"aria-labelledby references missing id(s): {', '.join(missing_refs)}.",
                    f"aria-labelledby 引用了不存在的 ID：{', '.join(missing_refs)}。",
                )
        elif not node.attrs.get("aria-label", "").strip():
            _add_issue(
                issues,
                "error",
                "dialog-missing-name",
                target,
                "Dialog must define aria-labelledby or aria-label.",
                "弹窗/抽屉必须设置 aria-labelledby 或 aria-label。",
            )

        if node.tag != "dialog" and node.attrs.get("aria-modal", "").lower() != "true":
            _add_issue(
                issues,
                "warning",
                "dialog-missing-aria-modal",
                target,
                "Non-native role=\"dialog\" should declare aria-modal=\"true\" for modal behavior.",
                "非原生 role=\"dialog\" 建议声明 aria-modal=\"true\"。",
            )

        desc = node.attrs.get("aria-describedby", "").strip()
        if desc:
            missing_desc = [r for r in desc.split() if r not in tree.ids]
            if missing_desc:
                _add_issue(
                    issues,
                    "warning",
                    "dialog-broken-describedby",
                    target,
                    f"aria-describedby references missing id(s): {', '.join(missing_desc)}.",
                    f"aria-describedby 引用了不存在的 ID：{', '.join(missing_desc)}。",
                )

        descendants = node.all_nodes()
        has_close = any(
            d.tag == "button"
            and any(tok in (d.attrs.get("aria-label", "") + " " + d.text_content()).lower() for tok in ("close", "cancel", "关闭", "取消", "dismiss"))
            for d in descendants
        )
        if not has_close:
            _add_issue(
                issues,
                "warning",
                "dialog-missing-close",
                target,
                "Include a clearly labeled close/dismiss button inside the dialog.",
                "建议在弹窗内部提供语义明确的关闭/取消按钮。",
            )

        has_focusable = any(
            d.tag in {"button", "input", "select", "textarea", "a"} or d.attrs.get("tabindex") == "0"
            for d in descendants[1:]
        )
        if not has_focusable:
            _add_issue(
                issues,
                "warning",
                "dialog-no-focusable",
                target,
                "Dialog contains no focusable element to trap keyboard focus inside.",
                "弹窗内部缺少可聚焦元素，可能导致键盘焦点丢失。",
            )
    return len(dialogs), issues


def _audit_tabs_from_tree(tree: _TreeBuilder) -> tuple[int, list[dict[str, str]]]:
    issues: list[dict[str, str]] = []
    all_nodes = tree.root.all_nodes()
    tablists = [n for n in all_nodes if n.attrs.get("role", "").lower() == "tablist"]
    panels = {n.attrs["id"]: n for n in all_nodes if n.attrs.get("role", "").lower() == "tabpanel" and n.attrs.get("id")}

    for tl in tablists:
        tl_target = tl.attrs.get("id") or "tablist"
        tabs = [n for n in tl.all_nodes() if n.attrs.get("role", "").lower() == "tab"]
        if not tabs:
            _add_issue(
                issues,
                "error",
                "tablist-empty",
                tl_target,
                "role=\"tablist\" contains no role=\"tab\" controls.",
                "role=\"tablist\" 中未找到任何 role=\"tab\" 元素。",
            )
            continue

        selected_count = 0
        for tab in tabs:
            t_target = tab.attrs.get("id") or tab.text_content()[:20] or "tab"
            sel = tab.attrs.get("aria-selected", "").lower()
            if sel not in {"true", "false"}:
                _add_issue(
                    issues,
                    "error",
                    "tab-missing-aria-selected",
                    t_target,
                    "Each tab must specify aria-selected=\"true\" or \"false\".",
                    "每个标签页按钮必须设置 aria-selected=\"true\" 或 \"false\"。",
                )
            elif sel == "true":
                selected_count += 1
                if tab.attrs.get("tabindex", "0") == "-1":
                    _add_issue(
                        issues,
                        "warning",
                        "tab-roving-tabindex",
                        t_target,
                        "Selected tab should not have tabindex=\"-1\".",
                        "当前选中的标签页不应设置 tabindex=\"-1\"。",
                    )
            else:
                if tab.attrs.get("tabindex") not in {"-1", None}:
                    _add_issue(
                        issues,
                        "info",
                        "tab-inactive-tabindex",
                        t_target,
                        "Inactive tabs typically use tabindex=\"-1\" for roving focus.",
                        "未选中标签页通常建议设置 tabindex=\"-1\" 实现 roving focus。",
                    )

            ctrl = tab.attrs.get("aria-controls", "").strip()
            if not ctrl:
                _add_issue(
                    issues,
                    "warning",
                    "tab-missing-controls",
                    t_target,
                    "Link each tab to its tabpanel via aria-controls.",
                    "请通过 aria-controls 将标签页与对应 tabpanel 关联。",
                )
            elif ctrl not in panels:
                _add_issue(
                    issues,
                    "error",
                    "tab-broken-controls",
                    t_target,
                    f"aria-controls target '{ctrl}' is not a role=\"tabpanel\" id.",
                    f"aria-controls 指向的 '{ctrl}' 不是有效的 role=\"tabpanel\" ID。",
                )
        if selected_count != 1:
            _add_issue(
                issues,
                "warning",
                "tablist-selection-count",
                tl_target,
                f"Expected exactly 1 selected tab, found {selected_count}.",
                f"tablist 中应恰好有 1 个选中标签页，当前检测到 {selected_count} 个。",
            )
    return len(tablists), issues


def _audit_combobox_accordion_from_tree(tree: _TreeBuilder) -> tuple[int, list[dict[str, str]]]:
    issues: list[dict[str, str]] = []
    all_nodes = tree.root.all_nodes()
    count = 0

    for node in all_nodes:
        role = node.attrs.get("role", "").lower()
        if role == "combobox":
            count += 1
            target = node.attrs.get("id") or "combobox"
            if node.attrs.get("aria-expanded", "").lower() not in {"true", "false"}:
                _add_issue(
                    issues,
                    "error",
                    "combobox-missing-expanded",
                    target,
                    "Combobox must expose aria-expanded=\"true\" or \"false\".",
                    "组合下拉框必须声明 aria-expanded=\"true\" 或 \"false\"。",
                )
            ctrl = node.attrs.get("aria-controls", "").strip()
            if not ctrl or ctrl not in tree.ids:
                _add_issue(
                    issues,
                    "error",
                    "combobox-invalid-controls",
                    target,
                    "Combobox aria-controls must reference an existing listbox/popup id.",
                    "组合下拉框的 aria-controls 必须指向存在的列表面板 ID。",
                )
            if not _has_valid_name(node, tree):
                _add_issue(
                    issues,
                    "error",
                    "combobox-missing-label",
                    target,
                    "Combobox lacks a linked <label>, aria-label, or valid aria-labelledby.",
                    "组合下拉框缺少关联的 <label>、aria-label 或有效的 aria-labelledby。",
                )
        elif node.tag == "button" and "aria-expanded" in node.attrs:
            count += 1
            target = node.attrs.get("id") or node.text_content()[:20] or "disclosure"
            if node.attrs["aria-expanded"].lower() not in {"true", "false"}:
                _add_issue(
                    issues,
                    "error",
                    "accordion-invalid-expanded",
                    target,
                    "Disclosure/accordion button aria-expanded must be 'true' or 'false'.",
                    "手风琴/展开按钮的 aria-expanded 必须为 'true' 或 'false'。",
                )
            ctrl = node.attrs.get("aria-controls", "").strip()
            if not ctrl or ctrl not in tree.ids:
                _add_issue(
                    issues,
                    "warning",
                    "accordion-missing-controls",
                    target,
                    "Disclosure/accordion button should reference its controlled panel via aria-controls.",
                    "建议通过 aria-controls 将展开按钮与受控内容面板关联。",
                )
    return count, issues


def audit_dialog_pattern(markup: str) -> dict[str, Any]:
    tree = _parse_html(markup)
    count, issues = _audit_dialogs_from_tree(tree)
    score = _score_issues(issues)
    return {
        "component": "dialog",
        "dialog_count": count,
        "score": score,
        "passed": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_tabs_pattern(markup: str) -> dict[str, Any]:
    tree = _parse_html(markup)
    count, issues = _audit_tabs_from_tree(tree)
    score = _score_issues(issues)
    return {
        "component": "tabs",
        "tablist_count": count,
        "score": score,
        "passed": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_combobox_accordion(markup: str) -> dict[str, Any]:
    tree = _parse_html(markup)
    count, issues = _audit_combobox_accordion_from_tree(tree)
    score = _score_issues(issues)
    return {
        "component": "combobox_accordion",
        "widget_count": count,
        "score": score,
        "passed": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_aria_components(markup: str) -> dict[str, Any]:
    """Run all WAI-ARIA component checks and compute an aggregate score."""
    tree = _parse_html(markup)
    all_issues: list[dict[str, str]] = []
    for dup in tree.duplicate_ids:
        _add_issue(
            all_issues,
            "error",
            "duplicate-id",
            dup,
            f"Duplicate id '{dup}' breaks ARIA reference integrity.",
            f"重复的 ID '{dup}' 会破坏 ARIA 引用完整性。",
        )
    d_cnt, d_issues = _audit_dialogs_from_tree(tree)
    t_cnt, t_issues = _audit_tabs_from_tree(tree)
    c_cnt, c_issues = _audit_combobox_accordion_from_tree(tree)
    all_issues.extend(d_issues)
    all_issues.extend(t_issues)
    all_issues.extend(c_issues)
    score = _score_issues(all_issues)
    return {
        "score": score,
        "passed": not any(i["severity"] == "error" for i in all_issues),
        "counts": {"dialogs": d_cnt, "tablists": t_cnt, "combobox_accordion": c_cnt},
        "issue_count": len(all_issues),
        "issues": all_issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-aria-dialog-lint."""
    args = arguments or {}
    if "html" not in args:
        if name in {"audit_dialog_pattern", "audit_tabs_pattern", "audit_combobox_accordion", "audit_aria_components"}:
            raise ValueError("Missing required argument: html")
    if name == "audit_dialog_pattern":
        return audit_dialog_pattern(str(args["html"]))
    if name == "audit_tabs_pattern":
        return audit_tabs_pattern(str(args["html"]))
    if name == "audit_combobox_accordion":
        return audit_combobox_accordion(str(args["html"]))
    if name == "audit_aria_components":
        return audit_aria_components(str(args["html"]))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Modal, Drawer & Combobox ARIA Pattern Auditor")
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
