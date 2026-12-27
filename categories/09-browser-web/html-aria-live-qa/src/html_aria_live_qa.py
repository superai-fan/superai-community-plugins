"""Pure-stdlib HTML ARIA live-region, dialog, and focus-management auditor."""

from __future__ import annotations

import argparse
from collections import Counter
from html import escape as html_escape
from html.parser import HTMLParser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-html-aria-live-qa"

_VALID_LIVE: frozenset[str] = frozenset({"off", "polite", "assertive"})
_LIVE_ROLES: frozenset[str] = frozenset({"status", "alert", "log", "marquee", "timer"})
_DIALOG_ROLES: frozenset[str] = frozenset({"dialog", "alertdialog"})
_ID_REF_ATTRS: tuple[str, ...] = ("aria-labelledby", "aria-describedby", "aria-controls")
_INTERACTIVE_TAGS: frozenset[str] = frozenset({"a", "button", "input", "select", "textarea", "summary"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_aria_regions",
        "description": "Extract aria-live regions, dialog roles, tabindex nodes, and ARIA ID references from HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_aria_live_and_focus",
        "description": "Audit HTML dynamic regions, dialogs, tabindex traps, and ARIA ID references with a 0-100 score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "check_tabindex_order",
        "description": "Inspect all tabindex attributes and flag positive values or malformed integers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "verify_aria_id_refs",
        "description": "Verify aria-labelledby, aria-describedby, and aria-controls references resolve to real IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "generate_live_region",
        "description": "Generate an accessible HTML live-region or modal dialog snippet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["status", "alert", "dialog"]},
                "element_id": {"type": "string"},
                "label": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["kind", "element_id", "content"],
        },
    },
]


class _AriaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: list[str] = []
        self.live_regions: list[dict[str, Any]] = []
        self.dialogs: list[dict[str, Any]] = []
        self.tabindex_nodes: list[dict[str, Any]] = []
        self.id_refs: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lt = tag.lower()
        amap = {k.lower(): (v or "").strip() for k, v in attrs if k}
        el_id = amap.get("id", "")
        if el_id:
            self.ids.append(el_id)

        role = amap.get("role", "").lower()
        live = amap.get("aria-live", "").lower()
        if live or role in _LIVE_ROLES:
            self.live_regions.append({
                "tag": lt,
                "id": el_id or None,
                "role": role or None,
                "aria_live": live or None,
                "aria_atomic": amap.get("aria-atomic", "").lower() or None,
                "aria_relevant": amap.get("aria-relevant", "").lower() or None,
            })

        if role in _DIALOG_ROLES or lt == "dialog":
            self.dialogs.append({
                "tag": lt,
                "id": el_id or None,
                "role": role or "dialog",
                "aria_modal": amap.get("aria-modal", "").lower() or None,
                "aria_label": amap.get("aria-label", "") or None,
                "aria_labelledby": amap.get("aria-labelledby", "") or None,
            })

        if "tabindex" in amap:
            self.tabindex_nodes.append({
                "tag": lt,
                "id": el_id or None,
                "role": role or None,
                "tabindex_raw": amap["tabindex"],
                "interactive": lt in _INTERACTIVE_TAGS,
            })

        for ref_attr in _ID_REF_ATTRS:
            val = amap.get(ref_attr, "")
            if val:
                self.id_refs.append({
                    "tag": lt,
                    "id": el_id or None,
                    "attr": ref_attr,
                    "targets": val.split(),
                })

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)


def _parse(html: str) -> _AriaParser:
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _AriaParser()
    parser.feed(html)
    parser.close()
    return parser


def extract_aria_regions(html: str) -> dict[str, Any]:
    """Extract dynamic ARIA regions, dialogs, tabindex elements, and ID references."""
    p = _parse(html)
    dup_ids = sorted(k for k, c in Counter(p.ids).items() if c > 1)
    return {
        "live_region_count": len(p.live_regions),
        "dialog_count": len(p.dialogs),
        "tabindex_count": len(p.tabindex_nodes),
        "id_ref_count": len(p.id_refs),
        "duplicate_ids": dup_ids,
        "live_regions": p.live_regions,
        "dialogs": p.dialogs,
        "tabindex_nodes": p.tabindex_nodes,
        "id_refs": p.id_refs,
    }


def check_tabindex_order(html: str) -> dict[str, Any]:
    """Audit tabindex declarations for positive focus-order traps and invalid values."""
    p = _parse(html)
    positive: list[dict[str, Any]] = []
    invalid: list[dict[str, Any]] = []
    non_interactive_zero: list[dict[str, Any]] = []

    for node in p.tabindex_nodes:
        raw = node["tabindex_raw"]
        try:
            val = int(raw)
        except ValueError:
            invalid.append(node)
            continue
        if val > 0:
            positive.append({**node, "tabindex": val})
        elif val == 0 and not node["interactive"] and not node["role"]:
            non_interactive_zero.append({**node, "tabindex": val})

    return {
        "total_tabindex_nodes": len(p.tabindex_nodes),
        "positive_traps": positive,
        "invalid_values": invalid,
        "non_interactive_without_role": non_interactive_zero,
    }


def verify_aria_id_refs(html: str) -> dict[str, Any]:
    """Verify ARIA ID reference attributes point to existing element IDs."""
    p = _parse(html)
    id_set = set(p.ids)
    broken: list[dict[str, Any]] = []

    for ref in p.id_refs:
        missing = [t for t in ref["targets"] if t not in id_set]
        if missing:
            broken.append({
                "tag": ref["tag"],
                "id": ref["id"],
                "attr": ref["attr"],
                "missing_ids": missing,
            })

    return {
        "checked_count": len(p.id_refs),
        "broken_count": len(broken),
        "all_valid": len(broken) == 0,
        "broken_refs": broken,
    }


def audit_aria_live_and_focus(html: str) -> dict[str, Any]:
    """Run full ARIA live-region, dialog, focus, and ID-ref audit."""
    p = _parse(html)
    findings: list[dict[str, str]] = []

    for dup in sorted(k for k, c in Counter(p.ids).items() if c > 1):
        findings.append({"severity": "error", "code": "duplicate_id", "target": dup, "message": f"Duplicate id '{dup}' breaks ARIA references"})

    for lr in p.live_regions:
        lv = lr["aria_live"]
        if lv and lv not in _VALID_LIVE:
            findings.append({"severity": "error", "code": "invalid_aria_live", "target": lr["id"] or lr["tag"], "message": f"Invalid aria-live='{lv}' (use off/polite/assertive)"})
        if lr["role"] == "alert" and lv == "off":
            findings.append({"severity": "warning", "code": "alert_silenced", "target": lr["id"] or lr["tag"], "message": "role='alert' conflicts with aria-live='off'"})
        if lr["role"] == "status" and lv == "assertive":
            findings.append({"severity": "warning", "code": "status_too_assertive", "target": lr["id"] or lr["tag"], "message": "role='status' should typically use aria-live='polite'"})

    for dlg in p.dialogs:
        if not dlg["aria_label"] and not dlg["aria_labelledby"]:
            findings.append({"severity": "error", "code": "dialog_missing_name", "target": dlg["id"] or dlg["tag"], "message": "Dialog lacks aria-label or aria-labelledby accessible name"})
        if dlg["aria_modal"] != "true" and dlg["tag"] != "dialog":
            findings.append({"severity": "info", "code": "dialog_missing_aria_modal", "target": dlg["id"] or dlg["tag"], "message": "Consider adding aria-modal='true' on modal dialogs"})

    tab_res = check_tabindex_order(html)
    for tr in tab_res["positive_traps"]:
        findings.append({"severity": "error", "code": "positive_tabindex", "target": tr["id"] or tr["tag"], "message": f"tabindex='{tr['tabindex']}' disrupts natural keyboard focus order"})
    for inv in tab_res["invalid_values"]:
        findings.append({"severity": "error", "code": "invalid_tabindex", "target": inv["id"] or inv["tag"], "message": f"Non-integer tabindex='{inv['tabindex_raw']}'"})
    for ni in tab_res["non_interactive_without_role"]:
        findings.append({"severity": "warning", "code": "focusable_non_interactive", "target": ni["id"] or ni["tag"], "message": f"Non-interactive <{ni['tag']}> has tabindex='0' without a role"})

    ref_res = verify_aria_id_refs(html)
    for br in ref_res["broken_refs"]:
        findings.append({"severity": "error", "code": "broken_aria_ref", "target": br["id"] or br["tag"], "message": f"{br['attr']} references missing id(s): {br['missing_ids']}"})

    weights = {"error": 20, "warning": 8, "info": 2}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
        "live_region_count": len(p.live_regions),
        "dialog_count": len(p.dialogs),
    }


def generate_live_region(
    kind: str,
    element_id: str,
    content: str,
    label: str | None = None,
) -> dict[str, Any]:
    """Generate accessible HTML markup for status, alert, or dialog regions."""
    eid = html_escape(element_id.strip(), quote=True)
    body = html_escape(content.strip())
    if not eid or not body:
        raise ValueError("element_id and content must be non-empty")
    if kind == "status":
        snippet = f'<div id="{eid}" role="status" aria-live="polite" aria-atomic="true">{body}</div>'
    elif kind == "alert":
        snippet = f'<div id="{eid}" role="alert" aria-live="assertive" aria-atomic="true">{body}</div>'
    elif kind == "dialog":
        title_id = f"{eid}-title"
        title_txt = html_escape((label or "Dialog").strip())
        snippet = (
            f'<div id="{eid}" role="dialog" aria-modal="true" aria-labelledby="{title_id}">\n'
            f'  <h2 id="{title_id}">{title_txt}</h2>\n'
            f'  <p>{body}</p>\n'
            f'</div>'
        )
    else:
        raise ValueError("kind must be status, alert, or dialog")
    return {"kind": kind, "html": snippet, "audit": audit_aria_live_and_focus(snippet)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_aria_regions":
            res = extract_aria_regions(args["html"])
        elif tool_name == "audit_aria_live_and_focus":
            res = audit_aria_live_and_focus(args["html"])
        elif tool_name == "check_tabindex_order":
            res = check_tabindex_order(args["html"])
        elif tool_name == "verify_aria_id_refs":
            res = verify_aria_id_refs(args["html"])
        elif tool_name == "generate_live_region":
            res = generate_live_region(
                kind=str(args["kind"]),
                element_id=str(args["element_id"]),
                content=str(args["content"]),
                label=args.get("label"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HTML ARIA live and focus auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
