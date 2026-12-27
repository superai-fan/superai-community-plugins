"""Pure-stdlib HTML form accessibility and UX auditor using html.parser."""

from __future__ import annotations

import argparse
from collections import Counter
from html import escape as html_escape
from html.parser import HTMLParser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-form-a11y-checker"

_NON_LABELED_TYPES: frozenset[str] = frozenset({"hidden", "submit", "reset", "button", "image"})
_IDENTITY_AUTOCOMPLETE_NAMES: dict[str, str] = {
    "email": "email",
    "username": "username",
    "user": "username",
    "phone": "tel",
    "tel": "tel",
    "name": "name",
    "full_name": "name",
    "fullname": "name",
    "password": "current-password",
}
_INPUTMODE_HINTS: dict[str, str] = {
    "tel": "tel",
    "number": "numeric",
    "email": "email",
    "url": "url",
    "search": "search",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_forms",
        "description": "Extract HTML <form> elements, controls, labels, fieldsets, and element IDs via html.parser.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_form_a11y",
        "description": "Audit HTML forms for label linkage, duplicate IDs, ARIA refs, autocomplete, and button types.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_form_ux",
        "description": "Audit form UX ergonomics including inputmode, GET password risks, and fieldset grouping.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "check_label_linkage",
        "description": "Return a control-to-label linkage table and list orphaned <label for=...> elements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "generate_accessible_field",
        "description": "Generate an accessible HTML form field snippet with linked label, help text, and hints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "field_id": {"type": "string"},
                "label": {"type": "string"},
                "input_type": {"type": "string"},
                "name": {"type": "string"},
                "required": {"type": "boolean"},
                "autocomplete": {"type": "string"},
                "inputmode": {"type": "string"},
                "help_text": {"type": "string"},
            },
            "required": ["field_id", "label"],
        },
    },
]


class _FormParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.forms: list[dict[str, Any]] = []
        self.labels: list[dict[str, Any]] = []
        self.all_ids: list[str] = []
        self.controls: list[dict[str, Any]] = []
        self.buttons: list[dict[str, Any]] = []
        self._form_idx: int | None = None
        self._label_depth = 0
        self._fieldset_depth = 0
        self._active_label: dict[str, Any] | None = None
        self._active_button: dict[str, Any] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lt = tag.lower()
        amap = {k.lower(): (v if v is not None else "") for k, v in attrs if k}
        el_id = amap.get("id", "").strip()
        if el_id:
            self.all_ids.append(el_id)

        if lt == "form":
            form_obj = {
                "index": len(self.forms),
                "id": el_id or None,
                "action": amap.get("action", ""),
                "method": (amap.get("method") or "GET").upper(),
                "novalidate": "novalidate" in amap,
                "fieldset_count": 0,
                "legend_count": 0,
                "control_count": 0,
                "has_password": False,
            }
            self.forms.append(form_obj)
            self._form_idx = form_obj["index"]
        elif lt == "fieldset":
            self._fieldset_depth += 1
            if self._form_idx is not None:
                self.forms[self._form_idx]["fieldset_count"] += 1
        elif lt == "legend":
            if self._form_idx is not None:
                self.forms[self._form_idx]["legend_count"] += 1
        elif lt == "label":
            self._label_depth += 1
            lbl = {"for": amap.get("for", "").strip(), "text_parts": [], "form_index": self._form_idx}
            self.labels.append(lbl)
            self._active_label = lbl
        elif lt in ("input", "select", "textarea"):
            itype = amap.get("type", "text").lower() if lt == "input" else lt
            ctrl = {
                "tag": lt,
                "type": itype,
                "id": el_id,
                "name": amap.get("name", "").strip(),
                "placeholder": amap.get("placeholder", "").strip(),
                "autocomplete": amap.get("autocomplete", "").strip().lower(),
                "inputmode": amap.get("inputmode", "").strip().lower(),
                "aria_label": amap.get("aria-label", "").strip(),
                "aria_labelledby": amap.get("aria-labelledby", "").strip(),
                "aria_describedby": amap.get("aria-describedby", "").strip(),
                "required": "required" in amap or amap.get("aria-required", "").lower() == "true",
                "wrapped_by_label": self._label_depth > 0,
                "in_fieldset": self._fieldset_depth > 0,
                "form_index": self._form_idx,
            }
            self.controls.append(ctrl)
            if self._form_idx is not None:
                self.forms[self._form_idx]["control_count"] += 1
                if itype == "password":
                    self.forms[self._form_idx]["has_password"] = True
        elif lt == "button":
            btn = {
                "type": amap.get("type", "").strip().lower(),
                "aria_label": amap.get("aria-label", "").strip(),
                "text_parts": [],
                "form_index": self._form_idx,
            }
            self.buttons.append(btn)
            self._active_button = btn

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        lt = tag.lower()
        if lt == "form":
            self._form_idx = None
        elif lt == "fieldset":
            self._fieldset_depth = max(0, self._fieldset_depth - 1)
        elif lt == "label":
            self._label_depth = max(0, self._label_depth - 1)
            self._active_label = None
        elif lt == "button":
            self._active_button = None

    def handle_data(self, data: str) -> None:
        if self._active_label is not None:
            self._active_label["text_parts"].append(data)
        if self._active_button is not None:
            self._active_button["text_parts"].append(data)


def extract_forms(html: str) -> dict[str, Any]:
    """Extract forms, controls, labels, buttons, and IDs from raw HTML."""
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _FormParser()
    parser.feed(html)
    parser.close()

    labels = [
        {"for": lbl["for"] or None, "text": " ".join(" ".join(lbl["text_parts"]).split()), "form_index": lbl["form_index"]}
        for lbl in parser.labels
    ]
    buttons = [
        {"type": b["type"] or None, "text": " ".join(" ".join(b["text_parts"]).split()), "aria_label": b["aria_label"], "form_index": b["form_index"]}
        for b in parser.buttons
    ]
    id_counts = Counter(parser.all_ids)
    duplicate_ids = sorted(k for k, c in id_counts.items() if c > 1)
    return {
        "form_count": len(parser.forms),
        "control_count": len(parser.controls),
        "label_count": len(labels),
        "button_count": len(buttons),
        "duplicate_ids": duplicate_ids,
        "all_ids": sorted(set(parser.all_ids)),
        "forms": parser.forms,
        "controls": parser.controls,
        "labels": labels,
        "buttons": buttons,
    }


def check_label_linkage(html: str) -> dict[str, Any]:
    """Map each interactive control to its accessible label source and list orphan labels."""
    data = extract_forms(html)
    label_for_map = {lbl["for"]: lbl["text"] for lbl in data["labels"] if lbl["for"]}
    control_ids = {c["id"] for c in data["controls"] if c["id"]}
    mappings: list[dict[str, Any]] = []

    for c in data["controls"]:
        if c["type"] in _NON_LABELED_TYPES:
            continue
        if c["id"] and c["id"] in label_for_map:
            source = "label_for"
            label_text = label_for_map[c["id"]]
        elif c["wrapped_by_label"]:
            source = "wrapping_label"
            label_text = "(wrapped)"
        elif c["aria_label"]:
            source = "aria_label"
            label_text = c["aria_label"]
        elif c["aria_labelledby"]:
            source = "aria_labelledby"
            label_text = f"ref:{c['aria_labelledby']}"
        else:
            source = "none"
            label_text = ""
        mappings.append({
            "id": c["id"] or None,
            "name": c["name"] or None,
            "type": c["type"],
            "label_source": source,
            "label_text": label_text,
        })

    orphans = [lbl["for"] for lbl in data["labels"] if lbl["for"] and lbl["for"] not in control_ids]
    return {
        "mapped_count": len(mappings),
        "unlabeled_count": sum(1 for m in mappings if m["label_source"] == "none"),
        "orphan_label_fors": sorted(set(orphans)),
        "mappings": mappings,
    }


def audit_form_a11y(html: str) -> dict[str, Any]:
    """Audit HTML forms for WCAG accessibility compliance and score 0-100."""
    data = extract_forms(html)
    linkage = check_label_linkage(html)
    id_set = set(data["all_ids"])
    findings: list[dict[str, str]] = []

    for dup in data["duplicate_ids"]:
        findings.append({"severity": "error", "code": "duplicate_id", "target": dup, "message": f"Duplicate id '{dup}' breaks label/ARIA linkage"})

    for orph in linkage["orphan_label_fors"]:
        findings.append({"severity": "warning", "code": "orphan_label_for", "target": orph, "message": f"<label for='{orph}'> has no matching form control"})

    map_by_ref = {(m["id"], m["name"], m["type"]): m for m in linkage["mappings"]}
    for c in data["controls"]:
        if c["type"] in _NON_LABELED_TYPES:
            continue
        ref = c["id"] or c["name"] or c["type"]
        m = map_by_ref.get((c["id"] or None, c["name"] or None, c["type"]))
        if m and m["label_source"] == "none":
            if c["placeholder"]:
                findings.append({"severity": "error", "code": "placeholder_only_label", "target": ref, "message": f"Control '{ref}' relies solely on placeholder instead of a label"})
            else:
                findings.append({"severity": "error", "code": "missing_label", "target": ref, "message": f"Control '{ref}' has no accessible label"})
        if c["aria_describedby"]:
            for desc_id in c["aria_describedby"].split():
                if desc_id not in id_set:
                    findings.append({"severity": "warning", "code": "broken_aria_describedby", "target": ref, "message": f"aria-describedby references missing id '{desc_id}'"})
        if c["aria_labelledby"]:
            for lbl_id in c["aria_labelledby"].split():
                if lbl_id not in id_set:
                    findings.append({"severity": "warning", "code": "broken_aria_labelledby", "target": ref, "message": f"aria-labelledby references missing id '{lbl_id}'"})
        nlow = c["name"].lower()
        if not c["autocomplete"] and (nlow in _IDENTITY_AUTOCOMPLETE_NAMES or c["type"] in ("email", "password", "tel")):
            hint = _IDENTITY_AUTOCOMPLETE_NAMES.get(nlow, _IDENTITY_AUTOCOMPLETE_NAMES.get(c["type"], c["type"]))
            findings.append({"severity": "info", "code": "missing_autocomplete", "target": ref, "message": f"Add autocomplete='{hint}' to improve assistive autofill"})

    for b in data["buttons"]:
        if b["form_index"] is not None and not b["type"]:
            findings.append({"severity": "warning", "code": "missing_button_type", "target": b["text"] or "button", "message": "Specify explicit type='submit'|'button'|'reset' on <button>"})
        if not b["text"] and not b["aria_label"]:
            findings.append({"severity": "error", "code": "empty_button_label", "target": "button", "message": "Button has no visible text or aria-label"})

    weights = {"error": 18, "warning": 8, "info": 3}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
        "linkage": linkage,
    }


def audit_form_ux(html: str) -> dict[str, Any]:
    """Audit form UX ergonomics such as inputmode, password GET risks, and grouping."""
    data = extract_forms(html)
    issues: list[dict[str, str]] = []

    for form in data["forms"]:
        if form["has_password"] and form["method"] == "GET":
            issues.append({"severity": "critical", "code": "password_form_get", "target": f"form[{form['index']}]", "message": "Password form must use method='POST', never GET"})
        if form["control_count"] > 6 and form["fieldset_count"] == 0:
            issues.append({"severity": "warning", "code": "long_ungrouped_form", "target": f"form[{form['index']}]", "message": f"Form has {form['control_count']} controls without <fieldset>/<legend> grouping"})
        if form["fieldset_count"] > form["legend_count"]:
            issues.append({"severity": "warning", "code": "fieldset_missing_legend", "target": f"form[{form['index']}]", "message": "Every <fieldset> should include a descriptive <legend>"})

    for c in data["controls"]:
        if c["type"] in _INPUTMODE_HINTS and not c["inputmode"]:
            issues.append({"severity": "info", "code": "missing_inputmode", "target": c["id"] or c["name"] or c["type"], "message": f"Add inputmode='{_INPUTMODE_HINTS[c['type']]}' for optimized mobile keyboards"})

    return {
        "form_count": data["form_count"],
        "issue_count": len(issues),
        "issues": issues,
    }


def generate_accessible_field(
    field_id: str,
    label: str,
    input_type: str = "text",
    name: str | None = None,
    required: bool = False,
    autocomplete: str | None = None,
    inputmode: str | None = None,
    help_text: str | None = None,
) -> dict[str, Any]:
    """Generate a clean, accessible HTML form field snippet."""
    fid = field_id.strip()
    lbl = label.strip()
    if not fid or not lbl:
        raise ValueError("field_id and label must be non-empty strings")
    fname = (name or fid).strip()
    help_id = f"{fid}-help" if help_text else None
    attrs = [
        f'id="{html_escape(fid, quote=True)}"',
        f'name="{html_escape(fname, quote=True)}"',
        f'type="{html_escape(input_type.strip().lower(), quote=True)}"',
    ]
    if autocomplete:
        attrs.append(f'autocomplete="{html_escape(autocomplete.strip(), quote=True)}"')
    if inputmode:
        attrs.append(f'inputmode="{html_escape(inputmode.strip(), quote=True)}"')
    if required:
        attrs.append("required")
    if help_id:
        attrs.append(f'aria-describedby="{html_escape(help_id, quote=True)}"')

    lines = [
        f'<div class="field">',
        f'  <label for="{html_escape(fid, quote=True)}">{html_escape(lbl)}</label>',
        f'  <input {" ".join(attrs)} />',
    ]
    if help_text and help_id:
        lines.append(f'  <p id="{html_escape(help_id, quote=True)}" class="field-help">{html_escape(help_text.strip())}</p>')
    lines.append("</div>")
    html_snippet = "\n".join(lines)
    return {
        "field_id": fid,
        "html": html_snippet,
        "audit": audit_form_a11y(html_snippet),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_forms":
            res = extract_forms(args["html"])
        elif tool_name == "audit_form_a11y":
            res = audit_form_a11y(args["html"])
        elif tool_name == "audit_form_ux":
            res = audit_form_ux(args["html"])
        elif tool_name == "check_label_linkage":
            res = check_label_linkage(args["html"])
        elif tool_name == "generate_accessible_field":
            res = generate_accessible_field(
                field_id=str(args["field_id"]),
                label=str(args["label"]),
                input_type=str(args.get("input_type", "text")),
                name=args.get("name"),
                required=bool(args.get("required", False)),
                autocomplete=args.get("autocomplete"),
                inputmode=args.get("inputmode"),
                help_text=args.get("help_text"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HTML form accessibility checker")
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
