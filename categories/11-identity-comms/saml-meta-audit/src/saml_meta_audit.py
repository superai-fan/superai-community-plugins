"""Pure-stdlib offline SAML 2.0 IdP/SP XML metadata parser and security auditor."""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

PLUGIN_ID = "superai-saml-meta-audit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_saml_metadata",
        "description": "Safely parse SAML 2.0 IdP or SP XML metadata into structured JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {"xml_content": {"type": "string"}},
            "required": ["xml_content"],
        },
    },
    {
        "name": "audit_saml_security",
        "description": "Audit SAML metadata signing flags, HTTPS endpoints, validUntil, and cert expiries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
                "now_iso": {"type": "string"},
                "cert_expiries": {"type": "object"},
            },
            "required": ["xml_content"],
        },
    },
    {
        "name": "check_idp_sp_compatibility",
        "description": "Cross-check IdP and SP SAML metadata for bindings, NameIDFormats, and signing alignment.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "idp_xml": {"type": "string"},
                "sp_xml": {"type": "string"},
            },
            "required": ["idp_xml", "sp_xml"],
        },
    },
    {
        "name": "extract_binding_endpoints",
        "description": "Extract SSO, SLO, and ACS binding endpoints with HTTPS status checks.",
        "inputSchema": {
            "type": "object",
            "properties": {"xml_content": {"type": "string"}},
            "required": ["xml_content"],
        },
    },
    {
        "name": "generate_saml_checklist",
        "description": "Generate a prioritized Markdown remediation checklist from SAML metadata audit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
                "now_iso": {"type": "string"},
            },
            "required": ["xml_content"],
        },
    },
]


def _local(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def _bool_attr(elem: ET.Element, name: str) -> bool | None:
    if name not in elem.attrib:
        return None
    val = elem.attrib[name].strip().lower()
    if val in ("true", "1"):
        return True
    if val in ("false", "0"):
        return False
    return None


def _parse_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts.strip().replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _safe_root(xml_content: str) -> ET.Element:
    if not isinstance(xml_content, str) or not xml_content.strip():
        raise ValueError("xml_content must be a non-empty XML string")
    upper = xml_content.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise ValueError("XML DTD and entity declarations are not allowed")
    try:
        root = ET.fromstring(xml_content.strip())
    except ET.ParseError as exc:
        raise ValueError(f"Invalid XML metadata: {exc}") from exc
    if _local(root.tag) != "EntityDescriptor":
        raise ValueError(f"Expected <EntityDescriptor>, got <{_local(root.tag)}>")
    return root


def _collect_endpoints(desc: ET.Element) -> list[dict[str, Any]]:
    eps: list[dict[str, Any]] = []
    for child in desc:
        tag = _local(child.tag)
        if tag in ("SingleSignOnService", "SingleLogoutService", "AssertionConsumerService"):
            loc = child.attrib.get("Location", "").strip()
            parsed = urlparse(loc)
            eps.append({
                "service": tag,
                "binding": child.attrib.get("Binding", "").strip(),
                "location": loc,
                "index": child.attrib.get("index"),
                "is_default": _bool_attr(child, "isDefault"),
                "is_https": parsed.scheme.lower() == "https",
            })
    return eps


def _collect_keys(desc: ET.Element) -> list[dict[str, Any]]:
    keys: list[dict[str, Any]] = []
    for child in desc:
        if _local(child.tag) != "KeyDescriptor":
            continue
        use = child.attrib.get("use", "both").strip().lower()
        has_cert = any(_local(n.tag) == "X509Certificate" and (n.text or "").strip() for n in child.iter())
        keys.append({"use": use, "has_x509_cert": has_cert})
    return keys


def parse_saml_metadata(xml_content: str) -> dict[str, Any]:
    """Safely parse SAML 2.0 IdP or SP EntityDescriptor metadata."""
    root = _safe_root(xml_content)
    entity_id = root.attrib.get("entityID", "").strip()
    valid_until = root.attrib.get("validUntil", "").strip() or None

    role = "unknown"
    desc_el: ET.Element | None = None
    for child in root:
        ltag = _local(child.tag)
        if ltag == "IDPSSODescriptor":
            role = "idp"
            desc_el = child
            break
        if ltag == "SPSSODescriptor":
            role = "sp"
            desc_el = child
            break

    flags: dict[str, bool | None] = {}
    name_id_formats: list[str] = []
    endpoints: list[dict[str, Any]] = []
    keys: list[dict[str, Any]] = []
    if desc_el is not None:
        if role == "idp":
            flags["WantAuthnRequestsSigned"] = _bool_attr(desc_el, "WantAuthnRequestsSigned")
        else:
            flags["AuthnRequestsSigned"] = _bool_attr(desc_el, "AuthnRequestsSigned")
            flags["WantAssertionsSigned"] = _bool_attr(desc_el, "WantAssertionsSigned")
        name_id_formats = [
            (n.text or "").strip()
            for n in desc_el
            if _local(n.tag) == "NameIDFormat" and (n.text or "").strip()
        ]
        endpoints = _collect_endpoints(desc_el)
        keys = _collect_keys(desc_el)

    return {
        "entity_id": entity_id,
        "role": role,
        "valid_until": valid_until,
        "flags": flags,
        "name_id_formats": name_id_formats,
        "endpoints": endpoints,
        "key_descriptors": keys,
    }


def _issue(severity: str, code: str, message: str) -> dict[str, str]:
    return {"severity": severity, "code": code, "message": message}


def audit_saml_security(
    xml_content: str,
    now_iso: str | None = None,
    cert_expiries: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Audit SAML metadata for expiry, HTTPS, signing flags, and certificate health."""
    meta = parse_saml_metadata(xml_content)
    now = _parse_iso(now_iso) if now_iso else datetime.now(timezone.utc)
    issues: list[dict[str, str]] = []

    if not meta["entity_id"]:
        issues.append(_issue("critical", "MISSING_ENTITY_ID", "EntityDescriptor is missing entityID attribute"))
    if meta["role"] == "unknown":
        issues.append(_issue("critical", "MISSING_ROLE_DESCRIPTOR", "Neither IDPSSODescriptor nor SPSSODescriptor found"))

    if meta["valid_until"]:
        try:
            vu = _parse_iso(meta["valid_until"])
            days_left = (vu - now).total_seconds() / 86400.0
            if days_left < 0:
                issues.append(_issue("critical", "METADATA_EXPIRED", f"Metadata validUntil expired at {meta['valid_until']}"))
            elif days_left < 14:
                issues.append(_issue("medium", "METADATA_EXPIRING_SOON", f"Metadata expires in {days_left:.1f} days"))
        except ValueError:
            issues.append(_issue("high", "INVALID_VALID_UNTIL", f"Unparseable validUntil: {meta['valid_until']!r}"))
    else:
        issues.append(_issue("low", "MISSING_VALID_UNTIL", "Metadata lacks validUntil expiry attribute"))

    for ep in meta["endpoints"]:
        if not ep["is_https"]:
            issues.append(_issue("high", "INSECURE_BINDING_URL", f"{ep['service']} endpoint is not HTTPS: {ep['location']}"))

    flags = meta["flags"]
    if meta["role"] == "sp":
        if flags.get("WantAssertionsSigned") is not True:
            issues.append(_issue("high", "UNSIGNED_ASSERTIONS_ALLOWED", "SP should set WantAssertionsSigned='true'"))
        if flags.get("AuthnRequestsSigned") is not True:
            issues.append(_issue("medium", "UNSIGNED_AUTHN_REQUESTS", "SP should sign AuthnRequests (AuthnRequestsSigned='true')"))
        if not any(e["service"] == "AssertionConsumerService" for e in meta["endpoints"]):
            issues.append(_issue("high", "MISSING_ACS", "SP metadata lacks AssertionConsumerService endpoint"))
    elif meta["role"] == "idp":
        if flags.get("WantAuthnRequestsSigned") is not True:
            issues.append(_issue("medium", "IDP_ACCEPTS_UNSIGNED_REQ", "IdP should set WantAuthnRequestsSigned='true'"))
        if not any(e["service"] == "SingleSignOnService" for e in meta["endpoints"]):
            issues.append(_issue("high", "MISSING_SSO", "IdP metadata lacks SingleSignOnService endpoint"))

    has_signing_key = any(k["use"] in ("signing", "both") and k["has_x509_cert"] for k in meta["key_descriptors"])
    if not has_signing_key:
        issues.append(_issue("high", "MISSING_SIGNING_CERT", "No signing X509Certificate KeyDescriptor found"))

    if any("unspecified" in fmt.lower() for fmt in meta["name_id_formats"]):
        issues.append(_issue("low", "UNSPECIFIED_NAMEID", "Avoid 'unspecified' NameIDFormat; prefer emailAddress or persistent"))

    if isinstance(cert_expiries, dict):
        for label, exp_str in cert_expiries.items():
            try:
                exp_dt = _parse_iso(str(exp_str))
                left = (exp_dt - now).total_seconds() / 86400.0
                if left < 0:
                    issues.append(_issue("critical", "CERT_EXPIRED", f"Certificate '{label}' expired at {exp_str}"))
                elif left < 30:
                    issues.append(_issue("medium", "CERT_EXPIRING_SOON", f"Certificate '{label}' expires in {left:.1f} days"))
            except ValueError:
                issues.append(_issue("medium", "INVALID_CERT_EXPIRY", f"Invalid cert expiry date for '{label}': {exp_str!r}"))

    penalties = {"critical": 35, "high": 20, "medium": 10, "low": 4}
    score = max(0, 100 - sum(penalties.get(i["severity"], 0) for i in issues))
    sevs = {i["severity"] for i in issues}
    verdict = "fail" if ("critical" in sevs or "high" in sevs) else ("warn" if sevs else "pass")
    return {"entity_id": meta["entity_id"], "role": meta["role"], "score": score, "verdict": verdict, "issues": issues}


def check_idp_sp_compatibility(idp_xml: str, sp_xml: str) -> dict[str, Any]:
    """Check binding, NameIDFormat, and signing expectation compatibility between IdP and SP."""
    idp = parse_saml_metadata(idp_xml)
    sp = parse_saml_metadata(sp_xml)
    mismatches: list[str] = []

    if idp["role"] != "idp":
        mismatches.append("idp_xml does not contain IDPSSODescriptor")
    if sp["role"] != "sp":
        mismatches.append("sp_xml does not contain SPSSODescriptor")

    idp_nameids = set(idp["name_id_formats"])
    sp_nameids = set(sp["name_id_formats"])
    common_nameids = sorted(idp_nameids & sp_nameids)
    if idp_nameids and sp_nameids and not common_nameids:
        mismatches.append("No overlapping NameIDFormat between IdP and SP")

    idp_slo = {e["binding"] for e in idp["endpoints"] if e["service"] == "SingleLogoutService"}
    sp_slo = {e["binding"] for e in sp["endpoints"] if e["service"] == "SingleLogoutService"}
    common_slo = sorted(idp_slo & sp_slo)

    if idp["flags"].get("WantAuthnRequestsSigned") is True and sp["flags"].get("AuthnRequestsSigned") is not True:
        mismatches.append("IdP requires signed AuthnRequests, but SP AuthnRequestsSigned is not true")

    idp_has_sig = any(k["use"] in ("signing", "both") and k["has_x509_cert"] for k in idp["key_descriptors"])
    if sp["flags"].get("WantAssertionsSigned") is True and not idp_has_sig:
        mismatches.append("SP requires signed assertions, but IdP metadata lacks a signing certificate")

    return {
        "compatible": not mismatches,
        "common_name_id_formats": common_nameids,
        "common_slo_bindings": common_slo,
        "mismatches": mismatches,
    }


def extract_binding_endpoints(xml_content: str) -> dict[str, Any]:
    """Extract SSO, SLO, and ACS endpoints with HTTPS validation."""
    meta = parse_saml_metadata(xml_content)
    insecure = [e for e in meta["endpoints"] if not e["is_https"]]
    return {
        "entity_id": meta["entity_id"],
        "role": meta["role"],
        "endpoint_count": len(meta["endpoints"]),
        "insecure_count": len(insecure),
        "endpoints": meta["endpoints"],
    }


def generate_saml_checklist(xml_content: str, now_iso: str | None = None) -> dict[str, Any]:
    """Generate a prioritized Markdown remediation checklist from audit results."""
    audit = audit_saml_security(xml_content, now_iso=now_iso)
    rank = {"critical": 1, "high": 2, "medium": 3, "low": 4}
    ordered = sorted(audit["issues"], key=lambda x: rank.get(x["severity"], 5))
    lines = [
        f"# SAML Metadata Checklist: {audit['entity_id'] or 'unknown'}",
        "",
        f"- Role: `{audit['role']}` | Score: **{audit['score']}/100** | Verdict: `{audit['verdict']}`",
        "",
    ]
    if not ordered:
        lines.append("- [x] All baseline SAML 2.0 metadata security checks passed.")
    else:
        for iss in ordered:
            lines.append(f"- [ ] **[{iss['severity'].upper()}]** `{iss['code']}` — {iss['message']}")
    return {"score": audit["score"], "verdict": audit["verdict"], "markdown": "\n".join(lines) + "\n"}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_saml_metadata":
            res = parse_saml_metadata(args["xml_content"])
        elif tool_name == "audit_saml_security":
            res = audit_saml_security(args["xml_content"], args.get("now_iso"), args.get("cert_expiries"))
        elif tool_name == "check_idp_sp_compatibility":
            res = check_idp_sp_compatibility(args["idp_xml"], args["sp_xml"])
        elif tool_name == "extract_binding_endpoints":
            res = extract_binding_endpoints(args["xml_content"])
        elif tool_name == "generate_saml_checklist":
            res = generate_saml_checklist(args["xml_content"], args.get("now_iso"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SAML 2.0 metadata auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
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
