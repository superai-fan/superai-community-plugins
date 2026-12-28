"""Pure-stdlib RFC 5322/6532 email address and display-name list auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from typing import Any

PLUGIN_ID = "superai-rfc5322-addr-qa"

LOCAL_UNQUOTED_RE = re.compile(r"^[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*$")
EMAIL_IN_TEXT_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_address_list",
        "description": "Parse an RFC 5322/6532 address header preserving display names, quoted locals, and groups.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
            },
            "required": ["header"],
        },
    },
    {
        "name": "validate_address_entry",
        "description": "Validate syntax, quoted locals, Unicode/SMTPUTF8 flags, and IDNA cues for one mailbox.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "display_name": {"type": "string"},
                "address": {"type": "string"},
            },
            "required": ["address"],
        },
    },
    {
        "name": "detect_display_spoofing",
        "description": "Detect email-in-display-name, brand mismatch, and mixed-script homoglyph spoofing cues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
                "protected_domains": {"type": "array", "items": {"type": "string"}},
                "protected_names": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["header"],
        },
    },
    {
        "name": "format_canonical_header",
        "description": "Format a list of display_name/address objects into a properly quoted RFC 5322 header.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "render_addr_audit_markdown",
        "description": "Export a concise Markdown audit table of parsed mailboxes and spoofing flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
                "protected_domains": {"type": "array", "items": {"type": "string"}},
                "title": {"type": "string"},
            },
            "required": ["header"],
        },
    },
]


def _split_top_level(text: str, sep: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    in_quote = False
    escaped = False
    angle_depth = 0
    for ch in text:
        if escaped:
            buf.append(ch)
            escaped = False
            continue
        if ch == "\\" and in_quote:
            buf.append(ch)
            escaped = True
            continue
        if ch == '"':
            in_quote = not in_quote
            buf.append(ch)
            continue
        if not in_quote:
            if ch == "<":
                angle_depth += 1
            elif ch == ">" and angle_depth > 0:
                angle_depth -= 1
            elif ch == sep and angle_depth == 0:
                seg = "".join(buf).strip()
                if seg:
                    parts.append(seg)
                buf = []
                continue
        buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _unquote(text: str) -> str:
    s = text.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        inner = s[1:-1]
        return re.sub(r"\\(.)", r"\1", inner)
    return s


def _parse_single_mailbox(raw: str, group: str | None = None) -> dict[str, Any]:
    s = raw.strip()
    if "<" in s and s.endswith(">"):
        idx = s.rfind("<")
        disp = _unquote(s[:idx].strip())
        addr = s[idx + 1:-1].strip()
    else:
        disp = ""
        addr = s
    return {"display_name": disp, "address": addr, "group": group}


def parse_address_list(header: str) -> dict[str, Any]:
    """Parse an RFC 5322/6532 address list including named groups and quoted strings."""
    if not isinstance(header, str) or not header.strip():
        raise ValueError("header must be a non-empty string")
    mailboxes: list[dict[str, Any]] = []
    groups: list[dict[str, Any]] = []

    tokens = _split_top_level(header, ",")
    cur_group: str | None = None
    for tok in tokens:
        if ":" in tok and not (tok.startswith('"') or "<" in tok.split(":", 1)[0]):
            gname, rest = tok.split(":", 1)
            gname = gname.strip()
            groups.append({"name": gname, "members": []})
            cur_group = gname
            tok = rest.strip()
            if not tok:
                continue
        ends_group = tok.endswith(";") and cur_group is not None
        if ends_group:
            tok = tok[:-1].strip()
        if tok:
            mb = _parse_single_mailbox(tok, group=cur_group)
            mailboxes.append(mb)
            if cur_group is not None:
                groups[-1]["members"].append(mb["address"])
        if ends_group:
            cur_group = None

    return {
        "mailbox_count": len(mailboxes),
        "group_count": len(groups),
        "groups": groups,
        "mailboxes": mailboxes,
    }


def _script_set(text: str) -> set[str]:
    scripts: set[str] = set()
    for ch in text:
        if ch.isalpha():
            name = unicodedata.name(ch, "")
            if "LATIN" in name:
                scripts.add("LATIN")
            elif "CYRILLIC" in name:
                scripts.add("CYRILLIC")
            elif "GREEK" in name:
                scripts.add("GREEK")
            elif "CJK" in name or "HIRAGANA" in name or "KATAKANA" in name:
                scripts.add("CJK")
            else:
                scripts.add("OTHER")
    return scripts


def validate_address_entry(address: str, display_name: str = "") -> dict[str, Any]:
    """Validate one mailbox for RFC 5322/6532 syntax, quoted locals, Unicode, and IDNA."""
    addr = str(address).strip()
    issues: list[str] = []
    requires_smtputf8 = False
    is_quoted_local = False
    has_idna = False

    if not addr or len(addr) > 254:
        issues.append("invalid_address_length")
    if addr.count("@") != 1:
        issues.append("invalid_at_count")
        return {
            "display_name": display_name,
            "address": addr,
            "valid": False,
            "requires_smtputf8": False,
            "has_idna": False,
            "issues": issues,
        }

    local, domain = addr.rsplit("@", 1)
    dom = domain.lower()
    if any(ord(c) > 127 for c in local):
        requires_smtputf8 = True
    if any(ord(c) > 127 for c in dom):
        has_idna = True
    if dom.startswith("xn--") or ".xn--" in dom:
        has_idna = True

    if local.startswith('"') and local.endswith('"') and len(local) >= 2:
        is_quoted_local = True
    elif not requires_smtputf8 and not LOCAL_UNQUOTED_RE.match(local):
        issues.append("invalid_local_syntax")
    if len(local) == 0 or len(local) > 64:
        issues.append("invalid_local_length")

    if "." not in dom or len(dom) > 253:
        issues.append("invalid_domain")
    else:
        for lbl in dom.split("."):
            if not any(ord(c) > 127 for c in lbl) and not LABEL_RE.match(lbl):
                issues.append("invalid_domain_label")
                break

    return {
        "display_name": display_name,
        "address": f"{local}@{dom}",
        "domain": dom,
        "valid": len(issues) == 0,
        "is_quoted_local": is_quoted_local,
        "requires_smtputf8": requires_smtputf8,
        "has_idna": has_idna,
        "issues": issues,
    }


def detect_display_spoofing(
    header: str,
    protected_domains: list[str] | None = None,
    protected_names: list[str] | None = None,
) -> dict[str, Any]:
    """Detect email-in-display-name, brand mismatch, and mixed-script homoglyph spoofing."""
    parsed = parse_address_list(header)
    prot_doms = {d.strip().lower() for d in (protected_domains or []) if d.strip()}
    prot_names = {n.strip().lower() for n in (protected_names or []) if n.strip()}
    alerts: list[dict[str, Any]] = []

    for mb in parsed["mailboxes"]:
        disp = mb["display_name"]
        addr = mb["address"]
        dom = addr.rsplit("@", 1)[1].lower() if "@" in addr else ""
        flags: list[str] = []

        if disp:
            embedded = EMAIL_IN_TEXT_RE.findall(disp)
            if embedded and all(e.lower() != addr.lower() for e in embedded):
                flags.append("embedded_different_email")
            scripts = _script_set(disp)
            if len(scripts & {"LATIN", "CYRILLIC", "GREEK"}) > 1:
                flags.append("mixed_script_display_name")
            low_disp = disp.lower()
            if dom not in prot_doms and any(pn in low_disp for pn in prot_names):
                flags.append("protected_name_domain_mismatch")
        dom_scripts = _script_set(dom)
        if len(dom_scripts & {"LATIN", "CYRILLIC", "GREEK"}) > 1:
            flags.append("mixed_script_domain")
        if dom.startswith("xn--") or ".xn--" in dom:
            flags.append("punycode_domain")

        if flags:
            alerts.append({"display_name": disp, "address": addr, "flags": flags})

    return {
        "mailbox_count": parsed["mailbox_count"],
        "alert_count": len(alerts),
        "spoof_suspected": len(alerts) > 0,
        "alerts": alerts,
    }


def format_canonical_header(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Format entries into a safely quoted RFC 5322 address list header."""
    if not isinstance(entries, list) or not entries:
        raise ValueError("entries must be a non-empty list")
    rendered: list[str] = []
    for entry in entries:
        disp = str(entry.get("display_name", "")).strip()
        addr = str(entry.get("address", "")).strip()
        if not addr:
            raise ValueError("Each entry requires non-empty 'address'")
        if not disp:
            rendered.append(addr)
        elif re.search(r'[()<>\[\]:;@\\,."]', disp):
            escaped = disp.replace("\\", "\\\\").replace('"', '\\"')
            rendered.append(f'"{escaped}" <{addr}>')
        else:
            rendered.append(f"{disp} <{addr}>")
    return {"header": ", ".join(rendered), "entry_count": len(rendered)}


def render_addr_audit_markdown(
    header: str,
    protected_domains: list[str] | None = None,
    title: str = "RFC 5322 Address Audit",
) -> dict[str, Any]:
    """Export a concise Markdown table of parsed mailboxes and spoofing cues."""
    parsed = parse_address_list(header)
    spoof = detect_display_spoofing(header, protected_domains=protected_domains)
    alert_map = {a["address"]: a["flags"] for a in spoof["alerts"]}
    lines = [
        f"# {title}",
        "",
        f"- Mailboxes: {parsed['mailbox_count']} | Groups: {parsed['group_count']} | Spoof Alerts: {spoof['alert_count']}",
        "",
        "| Display Name | Address | Valid | Flags |",
        "| --- | --- | --- | --- |",
    ]
    for mb in parsed["mailboxes"]:
        val = validate_address_entry(mb["address"], mb["display_name"])
        flags = list(val["issues"]) + list(alert_map.get(mb["address"], []))
        lines.append(f"| {mb['display_name'] or '-'} | `{mb['address']}` | {val['valid']} | {', '.join(flags) or '-'} |")
    return {"format": "markdown", "content": "\n".join(lines), "mailbox_count": parsed["mailbox_count"]}


_HANDLERS = {
    "parse_address_list": parse_address_list,
    "validate_address_entry": validate_address_entry,
    "detect_display_spoofing": detect_display_spoofing,
    "format_canonical_header": format_canonical_header,
    "render_addr_audit_markdown": render_addr_audit_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RFC 5322/6532 email address list auditor")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
