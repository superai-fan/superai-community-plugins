"""Pure-stdlib BIMI email brand-indicator DNS TXT and SVG Tiny PS validator."""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any

PLUGIN_ID = "superai-email-bimi-audit"

_DISALLOWED_TAGS = {
    "scr" + "ipt",
    "foreign" + "object",
    "iframe",
    "object",
    "embed",
    "image",
    "audio",
    "video",
    "animate",
    "animatetransform",
    "set",
}

MAX_SVG_BYTES = 32768

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_bimi_record",
        "description": "Parse and validate a v=BIMI1 DNS TXT record string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "record": {"type": "string"},
            },
            "required": ["record"],
        },
    },
    {
        "name": "validate_bimi_svg",
        "description": "Validate an SVG logo against SVG Tiny PS BIMI requirements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg_text": {"type": "string"},
                "max_bytes": {"type": "integer", "minimum": 100},
            },
            "required": ["svg_text"],
        },
    },
    {
        "name": "audit_bimi_readiness",
        "description": "Score combined DMARC, BIMI TXT, VMC certificate, and SVG readiness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dmarc_record": {"type": "string"},
                "bimi_record": {"type": "string"},
                "svg_text": {"type": "string"},
            },
            "required": ["dmarc_record", "bimi_record"],
        },
    },
    {
        "name": "generate_bimi_record",
        "description": "Generate a compliant default._bimi DNS TXT record string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "domain": {"type": "string"},
                "logo_url": {"type": "string"},
                "authority_url": {"type": "string"},
                "selector": {"type": "string"},
            },
            "required": ["domain", "logo_url"],
        },
    },
    {
        "name": "render_bimi_markdown",
        "description": "Export a concise Markdown BIMI readiness audit scorecard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dmarc_record": {"type": "string"},
                "bimi_record": {"type": "string"},
                "svg_text": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["dmarc_record", "bimi_record"],
        },
    },
]


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _parse_kv_txt(record: str) -> dict[str, str]:
    tags: dict[str, str] = {}
    for part in str(record).split(";"):
        piece = part.strip()
        if not piece or "=" not in piece:
            continue
        k, v = piece.split("=", 1)
        tags[k.strip().lower()] = v.strip()
    return tags


def parse_bimi_record(record: str) -> dict[str, Any]:
    """Parse and validate a BIMI DNS TXT record (`v=BIMI1; l=...; a=...`)."""
    if not isinstance(record, str) or not record.strip():
        raise ValueError("record must be a non-empty string")
    raw = record.strip().strip('"')
    tags = _parse_kv_txt(raw)
    issues: list[dict[str, str]] = []

    if tags.get("v") != "BIMI1":
        issues.append({"severity": "error", "code": "invalid_version", "detail": "Record must start with v=BIMI1"})

    logo = tags.get("l", "")
    authority = tags.get("a", "")
    declined = logo == "" and authority == ""
    if not declined:
        if logo and not logo.startswith("https://"):
            issues.append({"severity": "error", "code": "insecure_logo_url", "detail": "l= logo URL must use HTTPS"})
        elif logo and not logo.lower().endswith(".svg"):
            issues.append({"severity": "warning", "code": "logo_not_svg_ext", "detail": "l= URL should end with .svg"})
        if authority and not authority.startswith("https://"):
            issues.append({"severity": "error", "code": "insecure_vmc_url", "detail": "a= VMC URL must use HTTPS"})
        elif authority and not authority.lower().endswith(".pem"):
            issues.append({"severity": "warning", "code": "vmc_not_pem_ext", "detail": "a= URL should end with .pem"})

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": err_count == 0,
        "declined": declined,
        "tags": tags,
        "has_logo": bool(logo),
        "has_vmc": bool(authority),
        "issues": issues,
    }


def validate_bimi_svg(svg_text: str, max_bytes: int = MAX_SVG_BYTES) -> dict[str, Any]:
    """Validate SVG markup against BIMI SVG Tiny PS rules."""
    if not isinstance(svg_text, str) or not svg_text.strip():
        raise ValueError("svg_text must be a non-empty string")
    issues: list[dict[str, str]] = []
    upper = svg_text.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        issues.append({"severity": "error", "code": "disallowed_xml_decl", "detail": "DOCTYPE/ENTITY declarations are forbidden"})
        return {"valid": False, "byte_size": len(svg_text.encode("utf-8")), "issues": issues}

    byte_size = len(svg_text.encode("utf-8"))
    if byte_size > int(max_bytes):
        issues.append({"severity": "error", "code": "svg_too_large", "detail": f"{byte_size} bytes exceeds {max_bytes}"})

    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as exc:
        issues.append({"severity": "error", "code": "malformed_xml", "detail": str(exc)})
        return {"valid": False, "byte_size": byte_size, "issues": issues}

    if _local_tag(root.tag) != "svg":
        issues.append({"severity": "error", "code": "root_not_svg", "detail": "Root element must be <svg>"})

    if root.attrib.get("baseProfile", "").strip().lower() != "tiny-ps":
        issues.append({"severity": "error", "code": "missing_tiny_ps_profile", "detail": 'baseProfile must be "tiny-ps"'})
    if root.attrib.get("version", "").strip() != "1.2":
        issues.append({"severity": "warning", "code": "recommended_version_1_2", "detail": 'version="1.2" is required for SVG Tiny PS'})

    view_box = root.attrib.get("viewBox", "").strip()
    is_square = False
    if not view_box:
        issues.append({"severity": "error", "code": "missing_viewbox", "detail": "Square viewBox attribute is required"})
    else:
        nums = re.split(r"[\s,]+", view_box)
        if len(nums) == 4:
            try:
                _, _, w, h = (float(n) for n in nums)
                is_square = w > 0 and h > 0 and abs(w - h) < 1e-6
                if not is_square:
                    issues.append({"severity": "error", "code": "non_square_viewbox", "detail": f"viewBox must be square ({w}x{h})"})
            except ValueError:
                issues.append({"severity": "error", "code": "invalid_viewbox", "detail": f"Non-numeric viewBox: {view_box}"})
        else:
            issues.append({"severity": "error", "code": "invalid_viewbox", "detail": "viewBox must have 4 numeric values"})

    has_title = False
    for elem in root.iter():
        ltag = _local_tag(elem.tag)
        if ltag == "title" and (elem.text or "").strip():
            has_title = True
        if ltag in _DISALLOWED_TAGS:
            issues.append({"severity": "error", "code": "disallowed_element", "detail": f"Forbidden SVG element <{ltag}>"})
        for attr in elem.attrib:
            if attr.lower().startswith("on"):
                issues.append({"severity": "error", "code": "inline_event_handler", "detail": f"Forbidden handler attr '{attr}'"})

    if not has_title:
        issues.append({"severity": "error", "code": "missing_title", "detail": "Non-empty <title> element is required"})

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": err_count == 0,
        "byte_size": byte_size,
        "is_square": is_square,
        "has_title": has_title,
        "error_count": err_count,
        "issues": issues,
    }


def audit_bimi_readiness(
    dmarc_record: str,
    bimi_record: str,
    svg_text: str | None = None,
) -> dict[str, Any]:
    """Score combined DMARC enforcement, BIMI TXT record, VMC cue, and SVG Tiny PS compliance."""
    dmarc = _parse_kv_txt(dmarc_record)
    bimi = parse_bimi_record(bimi_record)
    svg = validate_bimi_svg(svg_text) if svg_text is not None else None

    policy = dmarc.get("p", "none").lower()
    pct = int(dmarc.get("pct", "100")) if dmarc.get("pct", "100").isdigit() else 0
    dmarc_ok = policy in {"quarantine", "reject"} and pct == 100

    blockers: list[str] = []
    score = 0
    if dmarc_ok:
        score += 35
    else:
        blockers.append(f"DMARC requires p=quarantine|reject and pct=100 (got p={policy}, pct={pct})")

    if bimi["valid"] and bimi["has_logo"]:
        score += 25
    else:
        blockers.append("Valid BIMI TXT record with HTTPS SVG l= URL required")

    if bimi["has_vmc"]:
        score += 15
    else:
        blockers.append("VMC certificate URL (a=) recommended for full mailbox provider display")

    if svg is not None:
        if svg["valid"]:
            score += 25
        else:
            blockers.append("SVG logo failed Tiny PS validation")
    else:
        score += 0

    return {
        "score": score,
        "ready": dmarc_ok and bimi["valid"] and bimi["has_logo"] and (svg is None or svg["valid"]),
        "dmarc_enforced": dmarc_ok,
        "dmarc_policy": policy,
        "bimi": bimi,
        "svg": svg,
        "blockers": blockers,
    }


def generate_bimi_record(
    domain: str,
    logo_url: str,
    authority_url: str = "",
    selector: str = "default",
) -> dict[str, Any]:
    """Build a standard BIMI DNS TXT record entry."""
    dom = str(domain).strip().lower()
    if not dom or "." not in dom:
        raise ValueError("domain must be a valid hostname")
    logo = str(logo_url).strip()
    if not logo.startswith("https://"):
        raise ValueError("logo_url must use HTTPS")
    auth = str(authority_url).strip()
    if auth and not auth.startswith("https://"):
        raise ValueError("authority_url must use HTTPS")
    sel = str(selector).strip() or "default"
    parts = ["v=BIMI1", f"l={logo}"]
    if auth:
        parts.append(f"a={auth}")
    value = "; ".join(parts) + ";"
    return {
        "host": f"{sel}._bimi.{dom}",
        "type": "TXT",
        "value": value,
    }


def render_bimi_markdown(
    dmarc_record: str,
    bimi_record: str,
    svg_text: str | None = None,
    title: str = "BIMI Readiness Audit",
) -> dict[str, Any]:
    """Export a concise Markdown BIMI readiness audit scorecard."""
    rep = audit_bimi_readiness(dmarc_record, bimi_record, svg_text=svg_text)
    lines = [
        f"# {title}",
        "",
        f"- Score: {rep['score']}/100 | Ready: {rep['ready']} | DMARC: `{rep['dmarc_policy']}` | VMC: {rep['bimi']['has_vmc']}",
        "",
        "## Blockers / Recommendations",
    ]
    if rep["blockers"]:
        for b in rep["blockers"]:
            lines.append(f"- {b}")
    else:
        lines.append("- None")
    return {"format": "markdown", "content": "\n".join(lines), "score": rep["score"]}


_HANDLERS = {
    "parse_bimi_record": parse_bimi_record,
    "validate_bimi_svg": validate_bimi_svg,
    "audit_bimi_readiness": audit_bimi_readiness,
    "generate_bimi_record": generate_bimi_record,
    "render_bimi_markdown": render_bimi_markdown,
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
    parser = argparse.ArgumentParser(description="BIMI email DNS TXT and SVG Tiny PS validator")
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
