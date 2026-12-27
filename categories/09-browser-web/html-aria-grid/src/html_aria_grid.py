"""Offline HTML/ARIA complex widget and focus-contract auditor."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-html-aria-grid"

_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

_WIDGET_SPECS: dict[str, dict[str, Any]] = {
    "grid": {
        "required_children": {"row", "rowgroup"},
        "item_roles": {"gridcell", "columnheader", "rowheader"},
        "required_attrs": (),
        "requires_label": True,
        "uses_roving_or_active": True,
    },
    "treegrid": {
        "required_children": {"row", "rowgroup"},
        "item_roles": {"gridcell", "columnheader", "rowheader"},
        "required_attrs": (),
        "requires_label": True,
        "uses_roving_or_active": True,
    },
    "tablist": {
        "required_children": {"tab"},
        "item_roles": {"tab"},
        "required_attrs": (),
        "requires_label": True,
        "uses_roving_or_active": True,
    },
    "tree": {
        "required_children": {"treeitem", "group"},
        "item_roles": {"treeitem"},
        "required_attrs": (),
        "requires_label": True,
        "uses_roving_or_active": True,
    },
    "combobox": {
        "required_children": set(),
        "item_roles": set(),
        "required_attrs": ("aria-expanded", "aria-controls"),
        "requires_label": True,
        "uses_roving_or_active": False,
    },
    "listbox": {
        "required_children": {"option", "group"},
        "item_roles": {"option"},
        "required_attrs": (),
        "requires_label": True,
        "uses_roving_or_active": True,
    },
    "menu": {
        "required_children": {"menuitem", "menuitemcheckbox", "menuitemradio", "group"},
        "item_roles": {"menuitem", "menuitemcheckbox", "menuitemradio"},
        "required_attrs": (),
        "requires_label": False,
        "uses_roving_or_active": True,
    },
    "menubar": {
        "required_children": {"menuitem", "menuitemcheckbox", "menuitemradio", "group"},
        "item_roles": {"menuitem", "menuitemcheckbox", "menuitemradio"},
        "required_attrs": (),
        "requires_label": True,
        "uses_roving_or_active": True,
    },
}

_ITEM_REQUIRED_ATTRS: dict[str, tuple[str, ...]] = {
    "tab": ("aria-selected",),
    "option": ("aria-selected",),
    "menuitemcheckbox": ("aria-checked",),
    "menuitemradio": ("aria-checked",),
}

_ID_REF_ATTRS = ("aria-controls", "aria-labelledby", "aria-describedby", "aria-activedescendant", "aria-owns")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_aria_widgets",
        "description": "Extract composite ARIA widget containers, descendant roles, ARIA attributes, and tabindex metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_widget_contracts",
        "description": "Audit complex ARIA widgets for required child roles, required attributes, labels, and broken ID refs.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_focus_contracts",
        "description": "Check roving-tabindex and aria-activedescendant focus hygiene inside composite ARIA widgets.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "list_widget_requirements",
        "description": "Return supported composite ARIA widget contract specifications.",
        "inputSchema": {
            "type": "object",
            "properties": {"role": {"type": "string"}},
        },
    },
    {
        "name": "aria_grid_summary",
        "description": "Run combined ARIA widget contract and focus-management audits and emit a readiness score.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
]


class _AriaWidgetParser(HTMLParser):
    """Parse HTML into composite ARIA widget records and a global ID index."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.all_ids: dict[str, str] = {}
        self.widgets: list[dict[str, Any]] = []
        self.elements_with_refs: list[dict[str, Any]] = []
        self._stack: list[dict[str, Any]] = []
        self._widget_stack: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): ("" if v is None else v.strip()) for k, v in attrs}
        role = attr_map.get("role", "").lower() or None
        el_id = attr_map.get("id", "")
        if el_id:
            self.all_ids[el_id] = role or t

        refs = {attr: attr_map[attr] for attr in _ID_REF_ATTRS if attr in attr_map and attr_map[attr]}
        if refs:
            self.elements_with_refs.append({"tag": t, "id": el_id or None, "role": role, "refs": refs})

        tabindex_raw = attr_map.get("tabindex")
        tabindex: int | None = None
        if tabindex_raw is not None:
            try:
                tabindex = int(tabindex_raw)
            except ValueError:
                tabindex = None

        node_summary = {
            "tag": t,
            "id": el_id or None,
            "role": role,
            "attrs": attr_map,
            "tabindex": tabindex,
        }

        if self._widget_stack:
            parent_w = self._widget_stack[-1]
            parent_w["descendants"].append(node_summary)
            if role:
                parent_w["descendant_roles"].add(role)

        is_widget = role in _WIDGET_SPECS
        widget_obj: dict[str, Any] | None = None
        if is_widget and role:
            widget_obj = {
                "index": len(self.widgets) + 1,
                "role": role,
                "tag": t,
                "id": el_id or None,
                "attrs": attr_map,
                "tabindex": tabindex,
                "descendants": [],
                "descendant_roles": set(),
            }
            self.widgets.append(widget_obj)

        if t not in _VOID_TAGS:
            self._stack.append({"tag": t, "is_widget": is_widget})
            if widget_obj is not None:
                self._widget_stack.append(widget_obj)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() not in _VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        match_idx = -1
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i]["tag"] == t:
                match_idx = i
                break
        if match_idx == -1:
            return
        while len(self._stack) > match_idx:
            frame = self._stack.pop()
            if frame["is_widget"] and self._widget_stack:
                self._widget_stack.pop()


def _serialize_widget(w: dict[str, Any]) -> dict[str, Any]:
    return {
        "index": w["index"],
        "role": w["role"],
        "tag": w["tag"],
        "id": w["id"],
        "tabindex": w["tabindex"],
        "has_label": bool(w["attrs"].get("aria-label") or w["attrs"].get("aria-labelledby")),
        "aria_activedescendant": w["attrs"].get("aria-activedescendant") or None,
        "descendant_count": len(w["descendants"]),
        "descendant_roles": sorted(w["descendant_roles"]),
    }


def _parse_html(html: str) -> _AriaWidgetParser:
    parser = _AriaWidgetParser()
    parser.feed(html)
    parser.close()
    return parser


def _extract_aria_widgets(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _parse_html(html)
    return {
        "widget_count": len(parser.widgets),
        "widgets": [_serialize_widget(w) for w in parser.widgets],
    }


def _audit_widget_contracts(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _parse_html(html)
    findings: list[dict[str, Any]] = []
    penalty = 0

    for w in parser.widgets:
        role = w["role"]
        spec = _WIDGET_SPECS[role]
        attrs = w["attrs"]

        if spec["requires_label"] and not (attrs.get("aria-label") or attrs.get("aria-labelledby")):
            findings.append(
                {
                    "code": "widget_missing_label",
                    "severity": "medium",
                    "widget_index": w["index"],
                    "role": role,
                    "message": f"Widget role='{role}' lacks aria-label or aria-labelledby.",
                }
            )
            penalty += 10

        for req_attr in spec["required_attrs"]:
            if req_attr not in attrs or not attrs[req_attr]:
                findings.append(
                    {
                        "code": "missing_required_aria_attr",
                        "severity": "high",
                        "widget_index": w["index"],
                        "role": role,
                        "attribute": req_attr,
                        "message": f"Widget role='{role}' is missing required attribute '{req_attr}'.",
                    }
                )
                penalty += 14

        req_children = spec["required_children"]
        if req_children and not (w["descendant_roles"] & req_children):
            findings.append(
                {
                    "code": "missing_required_child_role",
                    "severity": "high",
                    "widget_index": w["index"],
                    "role": role,
                    "expected": sorted(req_children),
                    "message": f"Widget role='{role}' contains none of expected child roles: {', '.join(sorted(req_children))}.",
                }
            )
            penalty += 16

        if role == "tablist":
            selected_tabs = [
                d for d in w["descendants"] if d["role"] == "tab" and d["attrs"].get("aria-selected", "").lower() == "true"
            ]
            if w["descendant_roles"] & {"tab"} and len(selected_tabs) != 1:
                findings.append(
                    {
                        "code": "tablist_selected_count",
                        "severity": "medium",
                        "widget_index": w["index"],
                        "role": role,
                        "selected_count": len(selected_tabs),
                        "message": f"tablist should have exactly 1 tab with aria-selected='true' (found {len(selected_tabs)}).",
                    }
                )
                penalty += 8

        for desc in w["descendants"]:
            d_role = desc["role"]
            if d_role in _ITEM_REQUIRED_ATTRS:
                for req_attr in _ITEM_REQUIRED_ATTRS[d_role]:
                    if req_attr not in desc["attrs"]:
                        findings.append(
                            {
                                "code": "item_missing_state_attr",
                                "severity": "medium",
                                "widget_index": w["index"],
                                "role": d_role,
                                "attribute": req_attr,
                                "message": f"Descendant role='{d_role}' is missing '{req_attr}'.",
                            }
                        )
                        penalty += 6

    for el in parser.elements_with_refs:
        for attr, raw_val in el["refs"].items():
            ref_ids = [tok for tok in raw_val.split() if tok]
            missing = [rid for rid in ref_ids if rid not in parser.all_ids]
            if missing:
                findings.append(
                    {
                        "code": "broken_aria_ref",
                        "severity": "high",
                        "attribute": attr,
                        "missing_ids": missing,
                        "message": f"{attr} references missing ID(s): {', '.join(missing)}.",
                    }
                )
                penalty += 14

    score = max(0, 100 - penalty)
    return {
        "widget_count": len(parser.widgets),
        "finding_count": len(findings),
        "score": score,
        "findings": findings,
    }


def _audit_focus_contracts(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _parse_html(html)
    findings: list[dict[str, Any]] = []
    penalty = 0

    for w in parser.widgets:
        role = w["role"]
        spec = _WIDGET_SPECS[role]
        if not spec["uses_roving_or_active"]:
            continue
        items = [d for d in w["descendants"] if d["role"] in spec["item_roles"]]
        if not items:
            continue
        active_desc = w["attrs"].get("aria-activedescendant", "")
        if active_desc:
            if active_desc not in parser.all_ids:
                findings.append(
                    {
                        "code": "invalid_activedescendant",
                        "severity": "high",
                        "widget_index": w["index"],
                        "role": role,
                        "message": f"aria-activedescendant='{active_desc}' does not match any element ID.",
                    }
                )
                penalty += 15
            continue

        zero_items = [it for it in items if it["tabindex"] == 0]
        positive_items = [it for it in items if it["tabindex"] is not None and it["tabindex"] > 0]
        if positive_items:
            findings.append(
                {
                    "code": "positive_tabindex_in_widget",
                    "severity": "medium",
                    "widget_index": w["index"],
                    "role": role,
                    "message": f"Widget role='{role}' contains positive tabindex values; use roving tabindex=0/-1.",
                }
            )
            penalty += 10
        if len(zero_items) > 1:
            findings.append(
                {
                    "code": "multiple_tabstops_in_widget",
                    "severity": "medium",
                    "widget_index": w["index"],
                    "role": role,
                    "count": len(zero_items),
                    "message": f"Widget role='{role}' has {len(zero_items)} items with tabindex='0'; expected 1 roving tab stop.",
                }
            )
            penalty += 10
        elif len(zero_items) == 0 and w["tabindex"] != 0:
            findings.append(
                {
                    "code": "no_keyboard_entry_point",
                    "severity": "high",
                    "widget_index": w["index"],
                    "role": role,
                    "message": f"Widget role='{role}' has no tabindex='0' item and no aria-activedescendant.",
                }
            )
            penalty += 14

    score = max(0, 100 - penalty)
    return {
        "widget_count": len(parser.widgets),
        "finding_count": len(findings),
        "score": score,
        "findings": findings,
    }


def _list_widget_requirements(args: dict[str, Any]) -> dict[str, Any]:
    role_filter = args.get("role")
    if role_filter is not None:
        key = str(role_filter).strip().lower()
        if key not in _WIDGET_SPECS:
            raise ValueError(f"Unsupported ARIA widget role: {key}")
        spec = _WIDGET_SPECS[key]
        return {
            "role": key,
            "required_children": sorted(spec["required_children"]),
            "required_attrs": list(spec["required_attrs"]),
            "requires_label": spec["requires_label"],
            "uses_roving_or_active": spec["uses_roving_or_active"],
        }
    return {
        "supported_roles": sorted(_WIDGET_SPECS.keys()),
        "specs": {
            role: {
                "required_children": sorted(spec["required_children"]),
                "required_attrs": list(spec["required_attrs"]),
                "requires_label": spec["requires_label"],
                "uses_roving_or_active": spec["uses_roving_or_active"],
            }
            for role, spec in sorted(_WIDGET_SPECS.items())
        },
    }


def _aria_grid_summary(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    extracted = _extract_aria_widgets({"html": html})
    contracts = _audit_widget_contracts({"html": html})
    focus = _audit_focus_contracts({"html": html})
    overall = round((contracts["score"] * 0.65) + (focus["score"] * 0.35))
    recommendations: list[str] = []
    codes = {f["code"] for f in contracts["findings"]} | {f["code"] for f in focus["findings"]}
    if "missing_required_child_role" in codes:
        recommendations.append("Ensure every composite widget contains its required owned child roles.")
    if "broken_aria_ref" in codes or "invalid_activedescendant" in codes:
        recommendations.append("Fix broken ARIA ID references so assistive technologies can locate controls.")
    if "multiple_tabstops_in_widget" in codes or "no_keyboard_entry_point" in codes:
        recommendations.append("Implement roving tabindex (one tabindex='0', others '-1') or aria-activedescendant.")
    if "widget_missing_label" in codes:
        recommendations.append("Add aria-label or aria-labelledby to every interactive composite widget.")
    return {
        "overall_score": overall,
        "widget_count": extracted["widget_count"],
        "contract_audit": contracts,
        "focus_audit": focus,
        "recommendations": recommendations,
    }


_HANDLERS = {
    "extract_aria_widgets": _extract_aria_widgets,
    "audit_widget_contracts": _audit_widget_contracts,
    "audit_focus_contracts": _audit_focus_contracts,
    "list_widget_requirements": _list_widget_requirements,
    "aria_grid_summary": _aria_grid_summary,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        result = handler(args)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline HTML/ARIA complex widget auditor.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool <name>"}))
        return 1
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
