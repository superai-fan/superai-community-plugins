"""Offline SPIFFE/SPIRE SVID TTL, registration entry, and selector auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-spiffe-svid-audit"

DOMAIN_RE = re.compile(r"^[a-z0-9._-]+$")
SELECTOR_WEIGHTS = {
    "k8s:pod-name": 25,
    "k8s:sa": 30,
    "k8s:ns": 20,
    "k8s:container-image": 25,
    "k8s:pod-label": 15,
    "unix:uid": 20,
    "unix:gid": 15,
    "unix:path": 25,
    "unix:sha256": 35,
    "docker:image_id": 25,
    "docker:label": 15,
}

TOOL_SPEC = [
    {
        "name": "audit_registration_entries",
        "description": "Audit SPIRE workload registration entries for valid SPIFFE IDs, parent_id, TTL, and selectors.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "trust_domain": {"type": "string"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "check_svid_ttl",
        "description": "Validate X.509-SVID or JWT-SVID TTL against short-lived rotation caps.",
        "input_schema": {
            "type": "object",
            "properties": {
                "svid_type": {"type": "string"},
                "ttl_sec": {"type": "number"},
                "renewal_fraction": {"type": "number"},
            },
            "required": ["svid_type", "ttl_sec"],
        },
    },
    {
        "name": "score_selector_strength",
        "description": "Score specificity and impersonation resistance of SPIRE workload attestation selectors.",
        "input_schema": {
            "type": "object",
            "properties": {
                "selectors": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["selectors"],
        },
    },
    {
        "name": "audit_federation_config",
        "description": "Audit cross-trust-domain SPIFFE federation bundle refresh and profile rules.",
        "input_schema": {
            "type": "object",
            "properties": {
                "federations": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["federations"],
        },
    },
    {
        "name": "detect_entry_collisions",
        "description": "Detect duplicate selector sets or conflicting registrations mapped to different SPIFFE IDs.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
]


def _valid_spiffe(uri: str, expected_domain: str = "") -> list[str]:
    errs = []
    if len(uri) > 2048:
        errs.append("SPIFFE ID exceeds 2048 bytes.")
    if not uri.startswith("spiffe://"):
        errs.append("Missing spiffe:// prefix.")
        return errs
    if "?" in uri or "#" in uri or "*" in uri:
        errs.append("Query, fragment, or wildcard not allowed in SPIFFE ID.")
    rest = uri[len("spiffe://"):]
    dom = rest.split("/", 1)[0]
    if not dom or not DOMAIN_RE.match(dom):
        errs.append(f"Invalid trust domain '{dom}'.")
    elif expected_domain and dom != expected_domain.lower():
        errs.append(f"Trust domain '{dom}' does not match '{expected_domain}'.")
    if uri.endswith("/"):
        errs.append("Trailing slash not allowed.")
    return errs


def score_selector_strength(args: dict[str, Any]) -> dict[str, Any]:
    selectors = args.get("selectors")
    if not isinstance(selectors, list):
        raise ValueError("'selectors' must be a list of strings.")

    score = 0
    warnings = []
    seen_types = set()
    for raw in selectors:
        sel = str(raw).strip()
        parts = sel.split(":", 2)
        if len(parts) < 3:
            warnings.append(f"Malformed selector '{sel}'.")
            continue
        stype = f"{parts[0]}:{parts[1]}".lower()
        val = parts[2]
        if sel.lower() == "unix:uid:0":
            warnings.append("Selector unix:uid:0 matches privileged root processes.")
            continue
        if val in ("", "*"):
            warnings.append(f"Wildcard or empty selector value in '{sel}'.")
            continue
        seen_types.add(stype)
        score += SELECTOR_WEIGHTS.get(stype, 10)

    if len(seen_types) == 1 and "k8s:ns" in seen_types:
        warnings.append("Namespace-only selector allows any pod in namespace to impersonate workload.")

    capped = min(100, score)
    grade = "strong" if capped >= 70 and not warnings else ("moderate" if capped >= 40 else "weak")
    return {"selector_count": len(selectors), "score": capped, "grade": grade, "warnings": warnings}


def check_svid_ttl(args: dict[str, Any]) -> dict[str, Any]:
    stype = str(args.get("svid_type") or "").strip().lower()
    if stype not in ("x509", "jwt"):
        raise ValueError("'svid_type' must be 'x509' or 'jwt'.")
    ttl = float(args.get("ttl_sec", 0.0))
    if ttl <= 0:
        raise ValueError("'ttl_sec' must be > 0.")
    renew_frac = float(args.get("renewal_fraction", 0.5))
    max_cap = 86400.0 if stype == "x509" else 3600.0
    recommended = 3600.0 if stype == "x509" else 300.0

    issues = []
    if ttl > max_cap:
        issues.append(f"{stype.upper()}-SVID TTL {int(ttl)}s exceeds recommended cap {int(max_cap)}s.")
    if ttl < 60.0:
        issues.append("Very short TTL (< 60s) risks control-plane churn during spikes.")
    if not (0.2 <= renew_frac <= 0.75):
        issues.append("renewal_fraction should be between 0.2 and 0.75 (SPIRE default is 0.5).")

    return {
        "svid_type": stype,
        "ttl_sec": ttl,
        "max_recommended_ttl_sec": max_cap,
        "recommended_ttl_sec": recommended,
        "renew_after_sec": round(ttl * renew_frac, 1),
        "compliant": len(issues) == 0,
        "issues": issues,
    }


def audit_registration_entries(args: dict[str, Any]) -> dict[str, Any]:
    entries = args.get("entries")
    if not isinstance(entries, list):
        raise ValueError("'entries' must be a list of objects.")
    td = str(args.get("trust_domain") or "").strip().lower()

    findings = []
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            continue
        eid = str(entry.get("id") or f"entry-{idx + 1}")
        sid = str(entry.get("spiffe_id") or "").strip()
        pid = str(entry.get("parent_id") or "").strip()
        for err in _valid_spiffe(sid, td):
            findings.append({"entry_id": eid, "code": "INVALID_SPIFFE_ID", "severity": "high", "message": err})
        if not pid:
            findings.append({"entry_id": eid, "code": "MISSING_PARENT_ID", "severity": "high", "message": "Registration entry requires parent_id."})
        else:
            for err in _valid_spiffe(pid, td):
                findings.append({"entry_id": eid, "code": "INVALID_PARENT_ID", "severity": "high", "message": err})

        sels = entry.get("selectors") or []
        if not sels:
            findings.append({"entry_id": eid, "code": "EMPTY_SELECTORS", "severity": "critical", "message": "Entry has no attestation selectors."})
        else:
            st = score_selector_strength({"selectors": sels})
            if st["grade"] == "weak":
                findings.append({"entry_id": eid, "code": "WEAK_SELECTORS", "severity": "high", "message": f"Weak selector strength ({st['score']}/100)."})

        ttl = entry.get("ttl_sec")
        if isinstance(ttl, (int, float)):
            t_res = check_svid_ttl({"svid_type": entry.get("svid_type") or "x509", "ttl_sec": ttl})
            if not t_res["compliant"]:
                findings.append({"entry_id": eid, "code": "BAD_SVID_TTL", "severity": "medium", "message": "; ".join(t_res["issues"])})

    high_or_crit = sum(1 for f in findings if f["severity"] in ("critical", "high"))
    return {
        "entry_count": len(entries),
        "finding_count": len(findings),
        "high_or_critical_count": high_or_crit,
        "compliant": high_or_crit == 0,
        "findings": findings,
    }


def audit_federation_config(args: dict[str, Any]) -> dict[str, Any]:
    feds = args.get("federations")
    if not isinstance(feds, list):
        raise ValueError("'federations' must be a list of objects.")

    findings = []
    for idx, f in enumerate(feds):
        if not isinstance(f, dict):
            continue
        td = str(f.get("trust_domain") or f"fed-{idx + 1}")
        if not DOMAIN_RE.match(td.lower()):
            findings.append({"trust_domain": td, "code": "INVALID_DOMAIN", "severity": "high"})
        profile = str(f.get("profile") or "").strip().lower()
        if profile not in ("https_web", "https_spiffe"):
            findings.append({"trust_domain": td, "code": "INVALID_PROFILE", "severity": "high"})
        refresh_h = float(f.get("refresh_hint_hours", 24.0))
        if refresh_h > 48.0:
            findings.append({"trust_domain": td, "code": "REFRESH_TOO_SLOW", "severity": "medium"})
        if profile == "https_spiffe" and not f.get("endpoint_spiffe_id"):
            findings.append({"trust_domain": td, "code": "MISSING_ENDPOINT_SPIFFE_ID", "severity": "high"})

    return {
        "federation_count": len(feds),
        "finding_count": len(findings),
        "compliant": len(findings) == 0,
        "findings": findings,
    }


def detect_entry_collisions(args: dict[str, Any]) -> dict[str, Any]:
    entries = args.get("entries")
    if not isinstance(entries, list):
        raise ValueError("'entries' must be a list of objects.")
    by_sel: dict[tuple[str, ...], list[str]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        sid = str(entry.get("spiffe_id") or "")
        key = tuple(sorted(str(s).strip() for s in (entry.get("selectors") or [])))
        if key:
            by_sel.setdefault(key, []).append(sid)

    collisions = [
        {"selectors": list(k), "spiffe_ids": sorted(v)}
        for k, v in by_sel.items()
        if len(v) > 1
    ]
    return {"collision_count": len(collisions), "has_collisions": bool(collisions), "collisions": collisions}


_HANDLERS = {
    "audit_registration_entries": audit_registration_entries,
    "check_svid_ttl": check_svid_ttl,
    "score_selector_strength": score_selector_strength,
    "audit_federation_config": audit_federation_config,
    "detect_entry_collisions": detect_entry_collisions,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SPIFFE/SPIRE SVID and selector auditor CLI.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        tool_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, tool_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
