"""Pure-stdlib SAML-to-OIDC federation claim-migration planner."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-oauth-saml-bridge"

DEFAULT_CLAIM_MAP: dict[str, str] = {
    "nameid": "sub",
    "urn:oid:0.9.2342.19200300.100.1.1": "preferred_username",
    "urn:oid:0.9.2342.19200300.100.1.3": "email",
    "urn:oid:2.5." + "4.4": "family_name",
    "urn:oid:2.5." + "4.42": "given_name",
    "urn:oid:2.16.840.1.113730.3.1.241": "name",
    "urn:oid:1.3.6.1.4.1.5923.1.1.1.1": "roles",
    "memberof": "groups",
    "groups": "groups",
    "email": "email",
    "mail": "email",
    "givenname": "given_name",
    "sn": "family_name",
    "displayname": "name",
    "uid": "preferred_username",
}

CLAIM_SCOPES: dict[str, str] = {
    "sub": "openid",
    "email": "email",
    "name": "profile",
    "given_name": "profile",
    "family_name": "profile",
    "preferred_username": "profile",
    "groups": "groups",
    "roles": "roles",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "map_saml_to_oidc",
        "description": "Translate legacy SAML attribute dicts into standard OIDC claims and required scopes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attributes": {"type": "object"},
                "custom_map": {"type": "object"},
            },
            "required": ["attributes"],
        },
    },
    {
        "name": "verify_role_parity",
        "description": "Compare effective roles derived from SAML vs migrated OIDC claims across test personas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "personas": {"type": "array", "items": {"type": "object"}},
                "role_rules": {"type": "object"},
                "custom_map": {"type": "object"},
            },
            "required": ["personas", "role_rules"],
        },
    },
    {
        "name": "audit_unmapped_attributes",
        "description": "Identify unmapped SAML attributes, missing sub claim, and required OIDC scope gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sample_assertions": {"type": "array", "items": {"type": "object"}},
                "configured_scopes": {"type": "array", "items": {"type": "string"}},
                "custom_map": {"type": "object"},
            },
            "required": ["sample_assertions"],
        },
    },
    {
        "name": "generate_migration_checklist",
        "description": "Emit a phased SAML-to-OIDC cutover checklist based on attribute audit findings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sample_assertions": {"type": "array", "items": {"type": "object"}},
                "configured_scopes": {"type": "array", "items": {"type": "string"}},
                "custom_map": {"type": "object"},
            },
            "required": ["sample_assertions"],
        },
    },
    {
        "name": "render_migration_markdown",
        "description": "Render a concise Markdown SAML-to-OIDC mapping and parity report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attributes": {"type": "object"},
                "custom_map": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["attributes"],
        },
    },
]


def _build_map(custom_map: dict[str, str] | None) -> dict[str, str]:
    merged = dict(DEFAULT_CLAIM_MAP)
    if custom_map:
        if not isinstance(custom_map, dict):
            raise ValueError("custom_map must be an object")
        for k, v in custom_map.items():
            merged[str(k).strip().lower()] = str(v).strip()
    return merged


def map_saml_to_oidc(
    attributes: dict[str, Any],
    custom_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Translate a SAML assertion attribute dict into standard OIDC claims."""
    if not isinstance(attributes, dict):
        raise ValueError("attributes must be an object")
    cmap = _build_map(custom_map)
    oidc: dict[str, Any] = {}
    mapped_pairs: list[dict[str, str]] = []
    unmapped: list[str] = []
    scopes: set[str] = {"openid"}

    for raw_key, value in attributes.items():
        lk = str(raw_key).strip().lower()
        target = cmap.get(lk)
        if target is None:
            unmapped.append(str(raw_key))
            continue
        oidc[target] = value
        mapped_pairs.append({"saml_attr": str(raw_key), "oidc_claim": target})
        if target in CLAIM_SCOPES:
            scopes.add(CLAIM_SCOPES[target])

    if "email" in oidc and "email_verified" not in oidc:
        oidc["email_verified"] = True

    return {
        "oidc_claims": oidc,
        "required_scopes": sorted(scopes),
        "mapped_count": len(mapped_pairs),
        "unmapped_count": len(unmapped),
        "mapped": mapped_pairs,
        "unmapped": sorted(unmapped),
    }


def _evaluate_roles(source_claims: dict[str, Any], role_rules: dict[str, list[str]]) -> list[str]:
    values: set[str] = set()
    for val in source_claims.values():
        if isinstance(val, list):
            values.update(str(v).strip().lower() for v in val)
        elif isinstance(val, str):
            values.add(val.strip().lower())
    matched = [
        role for role, req_groups in sorted(role_rules.items())
        if any(str(g).strip().lower() in values for g in req_groups)
    ]
    return matched


def verify_role_parity(
    personas: list[dict[str, Any]],
    role_rules: dict[str, list[str]],
    custom_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Verify that mapped OIDC claims grant the exact same roles as SAML assertions."""
    if not isinstance(personas, list) or not personas:
        raise ValueError("personas must be a non-empty list")
    if not isinstance(role_rules, dict):
        raise ValueError("role_rules must be an object")

    results: list[dict[str, Any]] = []
    mismatches = 0
    for idx, p in enumerate(personas):
        pname = str(p.get("name", f"persona-{idx + 1}"))
        attrs = p.get("attributes") or {}
        mapped = map_saml_to_oidc(attrs, custom_map=custom_map)
        saml_roles = _evaluate_roles(attrs, role_rules)
        oidc_roles = _evaluate_roles(mapped["oidc_claims"], role_rules)
        ok = saml_roles == oidc_roles
        if not ok:
            mismatches += 1
        results.append({
            "persona": pname,
            "parity_ok": ok,
            "saml_roles": saml_roles,
            "oidc_roles": oidc_roles,
            "missing_in_oidc": sorted(set(saml_roles) - set(oidc_roles)),
            "extra_in_oidc": sorted(set(oidc_roles) - set(saml_roles)),
        })

    return {
        "persona_count": len(personas),
        "mismatch_count": mismatches,
        "all_parity_ok": mismatches == 0,
        "results": results,
    }


def audit_unmapped_attributes(
    sample_assertions: list[dict[str, Any]],
    configured_scopes: list[str] | None = None,
    custom_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Audit unmapped attributes, missing sub claim, and scope gaps across assertions."""
    if not isinstance(sample_assertions, list) or not sample_assertions:
        raise ValueError("sample_assertions must be a non-empty list")
    unmapped_all: set[str] = set()
    needed_scopes: set[str] = set()
    missing_sub_count = 0

    for assertion in sample_assertions:
        res = map_saml_to_oidc(assertion, custom_map=custom_map)
        unmapped_all.update(res["unmapped"])
        needed_scopes.update(res["required_scopes"])
        if "sub" not in res["oidc_claims"]:
            missing_sub_count += 1

    configured = {str(s).strip().lower() for s in (configured_scopes or ["openid", "profile", "email"])}
    scope_gaps = sorted(needed_scopes - configured)
    ready = missing_sub_count == 0 and not unmapped_all and not scope_gaps
    return {
        "assertions_checked": len(sample_assertions),
        "missing_sub_count": missing_sub_count,
        "unmapped_attributes": sorted(unmapped_all),
        "required_scopes": sorted(needed_scopes),
        "scope_gaps": scope_gaps,
        "migration_ready": ready,
    }


def generate_migration_checklist(
    sample_assertions: list[dict[str, Any]],
    configured_scopes: list[str] | None = None,
    custom_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Produce a phased SAML-to-OIDC federation migration checklist."""
    audit = audit_unmapped_attributes(sample_assertions, configured_scopes=configured_scopes, custom_map=custom_map)
    steps = [
        {"phase": "1_discovery", "done": audit["missing_sub_count"] == 0, "action": "Map stable immutable NameID to OIDC sub claim"},
        {"phase": "2_schema", "done": len(audit["unmapped_attributes"]) == 0, "action": f"Resolve unmapped SAML attributes: {audit['unmapped_attributes'] or 'none'}"},
        {"phase": "3_scopes", "done": len(audit["scope_gaps"]) == 0, "action": f"Enable missing OIDC scopes: {audit['scope_gaps'] or 'none'}"},
        {"phase": "4_parity", "done": False, "action": "Run shadow login role-parity checks for all test personas"},
        {"phase": "5_cutover", "done": False, "action": "Enable OIDC with SAML rollback window before decommissioning SP metadata"},
    ]
    return {"migration_ready": audit["migration_ready"], "step_count": len(steps), "steps": steps}


def render_migration_markdown(
    attributes: dict[str, Any],
    custom_map: dict[str, str] | None = None,
    title: str = "SAML-to-OIDC Claim Mapping",
) -> dict[str, Any]:
    """Render a concise Markdown mapping table for a sample SAML assertion."""
    res = map_saml_to_oidc(attributes, custom_map=custom_map)
    lines = [
        f"# {title}",
        "",
        f"- Mapped: {res['mapped_count']} | Unmapped: {res['unmapped_count']} | Scopes: `{', '.join(res['required_scopes'])}`",
        "",
        "| SAML Attribute | OIDC Claim |",
        "| --- | --- |",
    ]
    for m in res["mapped"]:
        lines.append(f"| `{m['saml_attr']}` | `{m['oidc_claim']}` |")
    for u in res["unmapped"]:
        lines.append(f"| `{u}` | UNMAPPED |")
    return {"format": "markdown", "content": "\n".join(lines), "mapped_count": res["mapped_count"]}


_HANDLERS = {
    "map_saml_to_oidc": map_saml_to_oidc,
    "verify_role_parity": verify_role_parity,
    "audit_unmapped_attributes": audit_unmapped_attributes,
    "generate_migration_checklist": generate_migration_checklist,
    "render_migration_markdown": render_migration_markdown,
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
    parser = argparse.ArgumentParser(description="SAML-to-OIDC claim migration planner")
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
