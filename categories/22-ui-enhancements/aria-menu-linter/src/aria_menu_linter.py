"""Dropdown Menu, Menubar & Combobox QA plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from html.parser import HTMLParser
from typing import Any

PLUGIN_ID = "superai-aria-menu-linter"

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}
MENU_CONTAINER_ROLES = {"menu", "menubar"}
MENU_ITEM_ROLES = {"menuitem", "menuitemcheckbox", "menuitemradio"}
CHECKABLE_ITEM_ROLES = {"menuitemcheckbox", "menuitemradio"}
VALID_HASPOPUP = {"true", "false", "menu", "listbox", "tree", "grid", "dialog"}
VALID_AUTOCOMPLETE = {"none", "inline", "list", "both"}
COMBOBOX_POPUP_ROLES = {"listbox", "tree", "grid", "dialog"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_menu_aria",
        "description": (
            "Audit HTML dropdown menu and menubar widgets for valid menu/menuitem roles, "
            "aria-haspopup, aria-expanded, aria-controls, and checkable item states."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML markup containing menu/menubar widgets."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_combobox_aria",
        "description": (
            "Audit HTML combobox widgets for accessible name, aria-expanded, aria-controls "
            "popup linkage, aria-activedescendant validity, and aria-autocomplete values."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML markup containing combobox widgets."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_nav_widgets",
        "description": (
            "Run combined menu, combobox, and duplicate-ID ARIA checks over HTML markup "
            "and compute an overall compliance score."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML snippet to inspect."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "generate_accessible_menu_html",
        "description": (
            "Generate a zero-CDN accessible dropdown menu button and role='menu' HTML "
            "snippet with matching aria-controls and roving tabindex."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "button_label": {"type": "string", "description": "Trigger button text."},
                "items": {
                    "type": "array",
                    "description": "Menu item definitions with label and optional role/checked.",
                    "items": {"type": "object"},
                },
                "menu_id": {"type": "string", "description": "Optional DOM id prefix."},
            },
            "required": ["button_label", "items"],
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

    def role(self) -> str:
        return self.attrs.get("role", "").strip().lower()

    def text_content(self) -> str:
        parts = list(self.text_parts)
        for ch in self.children:
            parts.append(ch.text_content())
        return " ".join(p.strip() for p in parts if p.strip())

    def ancestor_roles(self, roles: set[str]) -> _Node | None:
        cur = self.parent
        while cur is not None:
            if cur.role() in roles:
                return cur
            cur = cur.parent
        return None

    def label_text(self, label_for: set[str]) -> str:
        for attr in ("aria-label", "title"):
            if self.attrs.get(attr, "").strip():
                return self.attrs[attr].strip()
        if self.attrs.get("aria-labelledby", "").strip():
            return self.attrs["aria-labelledby"].strip()
        el_id = self.attrs.get("id", "").strip()
        if el_id and el_id in label_for:
            return f"label:{el_id}"
        return self.text_content()


class _DomBuilder(HTMLParser):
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


def _parse(markup: str) -> tuple[list[_Node], dict[str, list[_Node]], set[str]]:
    if not isinstance(markup, str):
        raise ValueError("html must be a string.")
    builder = _DomBuilder()
    builder.feed(markup)
    builder.close()
    by_id: dict[str, list[_Node]] = {}
    label_for: set[str] = set()
    for node in builder.nodes:
        el_id = node.attrs.get("id", "").strip()
        if el_id:
            by_id.setdefault(el_id, []).append(node)
        if node.tag == "label" and node.attrs.get("for", "").strip():
            label_for.add(node.attrs["for"].strip())
    return builder.nodes, by_id, label_for


def _issue(rule: str, severity: str, line: int, tag: str, message: str, fix: str) -> dict[str, Any]:
    return {"rule": rule, "severity": severity, "line": line, "tag": tag, "message": message, "fix": fix}


def _score(issues: list[dict[str, Any]]) -> float:
    penalty = sum(18 if i["severity"] == "error" else 6 for i in issues)
    return round(max(0.0, 100.0 - penalty), 1)


def audit_menu_aria(html_markup: str) -> dict[str, Any]:
    """Audit menu, menubar, menuitem, and aria-haspopup triggers."""
    nodes, by_id, label_for = _parse(html_markup)
    issues: list[dict[str, Any]] = []

    menus = [n for n in nodes if n.role() in MENU_CONTAINER_ROLES]
    items = [n for n in nodes if n.role() in MENU_ITEM_ROLES]
    triggers = [n for n in nodes if "aria-haspopup" in n.attrs and n.role() != "combobox"]

    for menu in menus:
        desc_items = [i for i in items if i.ancestor_roles(MENU_CONTAINER_ROLES) is menu]
        if not desc_items:
            issues.append(_issue(
                "menu-empty", "error", menu.line, menu.tag,
                f"role='{menu.role()}' contains no menuitem descendants.",
                "Add role='menuitem', menuitemcheckbox, or menuitemradio children.",
            ))
        if menu.role() == "menubar" and not (menu.attrs.get("aria-label", "").strip() or menu.attrs.get("aria-labelledby", "").strip()):
            issues.append(_issue(
                "menubar-missing-label", "warning", menu.line, menu.tag,
                "role='menubar' lacks aria-label or aria-labelledby.",
                "Provide a concise aria-label such as 'Main menu'.",
            ))

    for item in items:
        if item.ancestor_roles(MENU_CONTAINER_ROLES) is None:
            issues.append(_issue(
                "menuitem-outside-menu", "error", item.line, item.tag,
                f"role='{item.role()}' is outside any role='menu' or role='menubar'.",
                "Place menu items inside a role='menu' or role='menubar' container.",
            ))
        if not item.label_text(label_for):
            issues.append(_issue(
                "menuitem-missing-name", "error", item.line, item.tag,
                f"role='{item.role()}' has no accessible name.",
                "Add visible label text or aria-label.",
            ))
        if item.role() in CHECKABLE_ITEM_ROLES:
            chk = item.attrs.get("aria-checked", "").strip().lower()
            if chk not in {"true", "false"}:
                issues.append(_issue(
                    "menuitem-invalid-checked", "error", item.line, item.tag,
                    f"role='{item.role()}' requires aria-checked='true' or 'false' (got '{chk}').",
                    "Set aria-checked to 'true' or 'false'.",
                ))
        if item.tag not in {"button", "a", "li", "div", "span"}:
            issues.append(_issue(
                "menuitem-unusual-host", "warning", item.line, item.tag,
                f"<{item.tag}> is an unusual host element for role='{item.role()}'.",
                "Prefer <button> or <li> elements with keyboard handlers.",
            ))

    for trg in triggers:
        hp = trg.attrs.get("aria-haspopup", "").strip().lower()
        if hp not in VALID_HASPOPUP:
            issues.append(_issue(
                "trigger-invalid-haspopup", "error", trg.line, trg.tag,
                f"Invalid aria-haspopup='{hp}'.",
                "Use 'menu', 'listbox', 'tree', 'grid', 'dialog', 'true', or 'false'.",
            ))
        if "aria-expanded" not in trg.attrs:
            issues.append(_issue(
                "trigger-missing-expanded", "warning", trg.line, trg.tag,
                "Element with aria-haspopup lacks aria-expanded state.",
                "Add aria-expanded='false' (or 'true' when open).",
            ))
        else:
            exp = trg.attrs.get("aria-expanded", "").strip().lower()
            if exp not in {"true", "false"}:
                issues.append(_issue(
                    "trigger-invalid-expanded", "error", trg.line, trg.tag,
                    f"aria-expanded='{exp}' must be 'true' or 'false'.",
                    "Set aria-expanded to 'true' or 'false'.",
                ))
        controls = trg.attrs.get("aria-controls", "").strip()
        if controls:
            targets = by_id.get(controls, [])
            if not targets:
                issues.append(_issue(
                    "trigger-dangling-controls", "error", trg.line, trg.tag,
                    f"aria-controls='{controls}' does not match any element id.",
                    "Add the target menu/popup id attribute.",
                ))
            elif hp == "menu" and targets[0].role() not in MENU_CONTAINER_ROLES:
                issues.append(_issue(
                    "trigger-controls-role-mismatch", "warning", trg.line, trg.tag,
                    f"aria-haspopup='menu' targets element with role='{targets[0].role()}'.",
                    "Ensure the controlled element has role='menu'.",
                ))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "menus": len(menus),
            "menuitems": len(items),
            "triggers": len(triggers),
            "errors": errors,
            "warnings": warnings,
            "score": _score(issues),
            "passed": errors == 0,
        },
        "issues": issues,
    }


def audit_combobox_aria(html_markup: str) -> dict[str, Any]:
    """Audit role='combobox' controls for ARIA state, popup, and activedescendant."""
    nodes, by_id, label_for = _parse(html_markup)
    issues: list[dict[str, Any]] = []
    combos = [n for n in nodes if n.role() == "combobox"]

    for cb in combos:
        if not cb.label_text(label_for):
            issues.append(_issue(
                "combobox-missing-label", "error", cb.line, cb.tag,
                "role='combobox' has no accessible name.",
                "Associate a <label for='...'> or add aria-label.",
            ))
        exp = cb.attrs.get("aria-expanded", "").strip().lower()
        if exp not in {"true", "false"}:
            issues.append(_issue(
                "combobox-invalid-expanded", "error", cb.line, cb.tag,
                f"role='combobox' requires aria-expanded='true' or 'false' (got '{exp}').",
                "Set aria-expanded to 'false' when closed and 'true' when open.",
            ))
        controls = cb.attrs.get("aria-controls", "").strip()
        if not controls:
            issues.append(_issue(
                "combobox-missing-controls", "error", cb.line, cb.tag,
                "role='combobox' is missing aria-controls referencing its popup listbox.",
                "Add aria-controls='<listbox-id>'.",
            ))
        else:
            targets = by_id.get(controls, [])
            if not targets:
                issues.append(_issue(
                    "combobox-dangling-controls", "error", cb.line, cb.tag,
                    f"aria-controls='{controls}' does not match any element id.",
                    "Ensure the popup element exists with that id.",
                ))
            elif targets[0].role() not in COMBOBOX_POPUP_ROLES:
                issues.append(_issue(
                    "combobox-controls-invalid-role", "error", cb.line, cb.tag,
                    f"Combobox controls element with role='{targets[0].role()}'; expected listbox/tree/grid/dialog.",
                    "Set role='listbox' (or tree/grid/dialog) on the popup container.",
                ))
        active_desc = cb.attrs.get("aria-activedescendant", "").strip()
        if active_desc:
            targets = by_id.get(active_desc, [])
            if not targets:
                issues.append(_issue(
                    "combobox-dangling-activedescendant", "error", cb.line, cb.tag,
                    f"aria-activedescendant='{active_desc}' does not match any option id.",
                    "Point aria-activedescendant to the currently highlighted option id.",
                ))
            elif targets[0].role() not in {"option", "treeitem", "gridcell", "row"}:
                issues.append(_issue(
                    "combobox-activedescendant-role", "warning", cb.line, cb.tag,
                    f"aria-activedescendant target has role='{targets[0].role()}'.",
                    "Reference an element with role='option' (or treeitem/gridcell).",
                ))
        if "aria-autocomplete" in cb.attrs:
            ac = cb.attrs.get("aria-autocomplete", "").strip().lower()
            if ac not in VALID_AUTOCOMPLETE:
                issues.append(_issue(
                    "combobox-invalid-autocomplete", "warning", cb.line, cb.tag,
                    f"Invalid aria-autocomplete='{ac}'.",
                    "Use 'none', 'inline', 'list', or 'both'.",
                ))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "comboboxes": len(combos),
            "errors": errors,
            "warnings": warnings,
            "score": _score(issues),
            "passed": errors == 0,
        },
        "issues": issues,
    }


def audit_nav_widgets(html_markup: str) -> dict[str, Any]:
    """Run combined menu, combobox, and duplicate-ID checks."""
    _, by_id, _ = _parse(html_markup)
    menu_res = audit_menu_aria(html_markup)
    combo_res = audit_combobox_aria(html_markup)
    dup_issues: list[dict[str, Any]] = []
    for el_id, matches in by_id.items():
        if len(matches) > 1:
            dup_issues.append(_issue(
                "duplicate-id", "error", matches[1].line, matches[1].tag,
                f"Duplicate id='{el_id}' ({len(matches)} elements) breaks ARIA linkage.",
                "Ensure every element id is unique.",
            ))
    all_issues = menu_res["issues"] + combo_res["issues"] + dup_issues
    errors = sum(1 for i in all_issues if i["severity"] == "error")
    warnings = sum(1 for i in all_issues if i["severity"] == "warning")
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "menus": menu_res["summary"]["menus"],
            "comboboxes": combo_res["summary"]["comboboxes"],
            "duplicate_ids": len(dup_issues),
            "errors": errors,
            "warnings": warnings,
            "score": _score(all_issues),
            "passed": errors == 0,
        },
        "issues": all_issues,
    }


def generate_accessible_menu_html(
    button_label: str,
    items: list[dict[str, Any]],
    menu_id: str = "actions-menu",
) -> dict[str, Any]:
    """Generate clean zero-CDN WAI-ARIA dropdown menu HTML."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list.")
    safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in str(menu_id).strip()) or "menu"
    btn_id = f"{safe_id}-button"
    li_parts: list[str] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"items[{idx}] must be an object.")
        label = html.escape(str(item.get("label") or f"Item {idx + 1}"))
        role = str(item.get("role") or "menuitem").strip().lower()
        if role not in MENU_ITEM_ROLES:
            role = "menuitem"
        extra = ""
        if role in CHECKABLE_ITEM_ROLES:
            chk = "true" if item.get("checked") else "false"
            extra = f' aria-checked="{chk}"'
        ti = "0" if idx == 0 else "-1"
        li_parts.append(f'    <li role="{role}" id="{safe_id}-item-{idx + 1}" tabindex="{ti}"{extra}>{label}</li>')

    snippet = (
        f'<div class="menu-widget">\n'
        f'  <button type="button" id="{btn_id}" aria-haspopup="menu" aria-expanded="false" aria-controls="{safe_id}">'
        f'{html.escape(str(button_label))}</button>\n'
        f'  <ul role="menu" id="{safe_id}" aria-labelledby="{btn_id}" hidden>\n'
        + "\n".join(li_parts)
        + "\n  </ul>\n</div>"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "menu_id": safe_id,
        "item_count": len(items),
        "html": snippet,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_menu_aria":
        return audit_menu_aria(args.get("html", ""))
    if name == "audit_combobox_aria":
        return audit_combobox_aria(args.get("html", ""))
    if name == "audit_nav_widgets":
        return audit_nav_widgets(args.get("html", ""))
    if name == "generate_accessible_menu_html":
        return generate_accessible_menu_html(
            button_label=str(args.get("button_label", "Menu")),
            items=args.get("items", []),
            menu_id=str(args.get("menu_id", "actions-menu")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Dropdown Menu, Menubar & Combobox QA CLI")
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
