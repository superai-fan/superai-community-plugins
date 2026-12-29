"""Offline mTLS peer-identity SAN/SPIFFE-ID policy validator and rotation auditor."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-zero-trust-mtls"

TRUST_DOMAIN_RE = re.compile(r"^[a-z0-9._-]+$")
PATH_SEG_RE = re.compile(r"^[A-Za-z0-9._-]+$")
ALLOWED_KEY_TYPES = {"ec-p256", "ec-p384", "ecdsa-p256", "ecdsa-p384", "ed25519", "rsa-2048", "rsa-3072", "rsa-4096"}

TOOL_SPEC = [
    {
        "name": "parse_spiffe_id",
        "description": "Parse and validate a SPIFFE ID URI against trust-domain and path syntax rules.",
        "input_schema": {
            "type": "object",
            "properties": {
                "spiffe_id": {"type": "string"},
                "allowed_trust_domains": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["spiffe_id"],
        },
    },
    {
        "name": "evaluate_peer_policy",
        "description": "Evaluate parsed peer certificate SANs against mTLS allow/deny identity policies.",
        "input_schema": {
            "type": "object",
            "properties": {
                "peer": {"type": "object"},
                "policy": {"type": "object"},
                "at_time": {"type": "string"},
            },
            "required": ["peer", "policy"],
        },
    },
    {
        "name": "audit_cert_metadata",
        "description": "Audit parsed leaf certificate metadata for validity window, key strength, and EKU hygiene.",
        "input_schema": {
            "type": "object",
            "properties": {
                "cert": {"type": "object"},
                "max_lifetime_hours": {"type": "number"},
                "require_spiffe_san": {"type": "boolean"},
            },
            "required": ["cert"],
        },
    },
    {
        "name": "audit_rotation_overlap",
        "description": "Check overlap window between active and next mTLS certificates to avoid cutover outages.",
        "input_schema": {
            "type": "object",
            "properties": {
                "active": {"type": "object"},
                "next": {"type": "object"},
                "min_overlap_hours": {"type": "number"},
                "max_overlap_ratio": {"type": "number"},
            },
            "required": ["active", "next"],
        },
    },
    {
        "name": "audit_mesh_matrix",
        "description": "Audit service-to-service mTLS authorization rules for wildcards, trust drift, and unmatched peers.",
        "input_schema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
                "services": {"type": "array", "items": {"type": "object"}},
                "trusted_domains": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["rules"],
        },
    },
]


def _parse_iso(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _match_identity(candidate: str, pattern: str) -> bool:
    cand = candidate.strip()
    pat = pattern.strip()
    if not pat:
        return False
    if pat == cand:
        return True
    if pat.endswith("/*"):
        prefix = pat[:-1]
        return cand.startswith(prefix) and len(cand) > len(prefix)
    if pat.startswith("*.") and not cand.startswith("spiffe://"):
        suffix = pat[1:]
        return cand.endswith(suffix) and cand.count(".") == pat.count(".")
    return False


def parse_spiffe_id(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get("spiffe_id")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("'spiffe_id' must be a non-empty string.")
    uri = raw.strip()
    issues: list[str] = []

    if not uri.startswith("spiffe://"):
        return {"spiffe_id": uri, "valid": False, "trust_domain": None, "path": None, "segments": [], "issues": ["Missing spiffe:// scheme."]}
    if "?" in uri or "#" in uri:
        issues.append("Query strings and fragments are forbidden in SPIFFE IDs.")
    if "*" in uri:
        issues.append("Wildcards are forbidden inside SPIFFE IDs.")

    rest = uri[len("spiffe://"):]
    if "/" not in rest:
        trust_domain = rest
        path = ""
    else:
        trust_domain, path_part = rest.split("/", 1)
        path = "/" + path_part

    if not trust_domain or not TRUST_DOMAIN_RE.match(trust_domain):
        issues.append("Trust domain must be lowercase alphanumeric with '.', '-', or '_'.")
    if ":" in trust_domain:
        issues.append("Port numbers are forbidden in SPIFFE trust domains.")

    segments: list[str] = []
    if path:
        if path.endswith("/"):
            issues.append("SPIFFE ID path must not have a trailing slash.")
        raw_segs = path.lstrip("/").split("/")
        for seg in raw_segs:
            if not seg or seg in (".", "..") or not PATH_SEG_RE.match(seg):
                issues.append(f"Invalid path segment '{seg}'.")
            else:
                segments.append(seg)

    allowed = args.get("allowed_trust_domains")
    domain_allowed = True
    if isinstance(allowed, list) and allowed:
        norm_allowed = {str(d).strip().lower() for d in allowed}
        domain_allowed = trust_domain in norm_allowed
        if not domain_allowed:
            issues.append(f"Trust domain '{trust_domain}' is not in allowed_trust_domains.")

    return {
        "spiffe_id": uri,
        "valid": len(issues) == 0,
        "trust_domain": trust_domain or None,
        "domain_allowed": domain_allowed,
        "path": path or None,
        "segments": segments,
        "issues": issues,
    }


def evaluate_peer_policy(args: dict[str, Any]) -> dict[str, Any]:
    peer = args.get("peer")
    policy = args.get("policy")
    if not isinstance(peer, dict) or not isinstance(policy, dict):
        raise ValueError("'peer' and 'policy' must be JSON objects.")

    spiffe_ids = [str(s).strip() for s in (peer.get("spiffe_ids") or []) if str(s).strip()]
    dns_sans = [str(d).strip().lower() for d in (peer.get("dns_sans") or []) if str(d).strip()]
    identities = spiffe_ids + dns_sans
    reasons: list[str] = []

    at_dt = _parse_iso(args.get("at_time")) if args.get("at_time") else None
    if at_dt is not None:
        nb = _parse_iso(peer.get("not_before"))
        na = _parse_iso(peer.get("not_after"))
        if nb and at_dt < nb:
            return {"allowed": False, "matched_rule": None, "matched_identity": None, "reasons": ["Certificate is not yet valid."]}
        if na and at_dt > na:
            return {"allowed": False, "matched_rule": None, "matched_identity": None, "reasons": ["Certificate has expired."]}

    trusted_domains = [str(d).strip().lower() for d in (policy.get("trusted_domains") or []) if str(d).strip()]
    if trusted_domains and spiffe_ids:
        for sid in spiffe_ids:
            parsed = parse_spiffe_id({"spiffe_id": sid, "allowed_trust_domains": trusted_domains})
            if not parsed["valid"]:
                return {"allowed": False, "matched_rule": None, "matched_identity": sid, "reasons": parsed["issues"]}

    if policy.get("require_client_auth_eku", True):
        ekus = {str(e).strip().lower() for e in (peer.get("eku") or ["clientauth"])}
        if "clientauth" not in ekus and "client_auth" not in ekus:
            return {"allowed": False, "matched_rule": None, "matched_identity": None, "reasons": ["Missing clientAuth EKU."]}

    deny_list = [str(p).strip() for p in (policy.get("deny") or []) if str(p).strip()]
    for pat in deny_list:
        for ident in identities:
            if _match_identity(ident, pat):
                return {"allowed": False, "matched_rule": f"deny:{pat}", "matched_identity": ident, "reasons": ["Matched explicit deny rule."]}

    allow_list = [str(p).strip() for p in (policy.get("allow") or []) if str(p).strip()]
    for pat in allow_list:
        for ident in identities:
            if _match_identity(ident, pat):
                return {"allowed": True, "matched_rule": f"allow:{pat}", "matched_identity": ident, "reasons": ["Matched explicit allow rule."]}

    if not identities:
        reasons.append("Peer presented no SAN identities.")
    else:
        reasons.append("No allow rule matched peer SAN identities.")
    return {"allowed": False, "matched_rule": None, "matched_identity": None, "reasons": reasons}


def audit_cert_metadata(args: dict[str, Any]) -> dict[str, Any]:
    cert = args.get("cert")
    if not isinstance(cert, dict):
        raise ValueError("'cert' must be a JSON object.")
    max_lifetime_hours = float(args.get("max_lifetime_hours", 168.0))
    require_spiffe = bool(args.get("require_spiffe_san", True))

    findings: list[dict[str, str]] = []
    key_type = str(cert.get("key_type") or "").strip().lower()
    if key_type and key_type not in ALLOWED_KEY_TYPES:
        findings.append({"code": "WEAK_KEY_TYPE", "severity": "high", "message": f"Key type '{key_type}' is below recommended baseline."})

    sig_alg = str(cert.get("signature_algorithm") or "").strip().lower()
    if "sha1" in sig_alg or "md5" in sig_alg:
        findings.append({"code": "WEAK_SIGNATURE_ALG", "severity": "critical", "message": f"Weak signature algorithm '{sig_alg}'."})

    nb = _parse_iso(cert.get("not_before"))
    na = _parse_iso(cert.get("not_after"))
    lifetime_hours = None
    if nb and na:
        lifetime_hours = round((na - nb).total_seconds() / 3600.0, 2)
        if lifetime_hours <= 0:
            findings.append({"code": "INVALID_VALIDITY", "severity": "critical", "message": "not_after must be after not_before."})
        elif lifetime_hours > max_lifetime_hours:
            findings.append({"code": "LIFETIME_TOO_LONG", "severity": "medium", "message": f"Lifetime {lifetime_hours}h exceeds {max_lifetime_hours}h cap."})
    else:
        findings.append({"code": "MISSING_VALIDITY", "severity": "high", "message": "Missing valid ISO not_before/not_after timestamps."})

    spiffe_ids = [str(s).strip() for s in (cert.get("spiffe_ids") or []) if str(s).strip()]
    if require_spiffe and not spiffe_ids:
        findings.append({"code": "MISSING_SPIFFE_SAN", "severity": "high", "message": "Certificate has no SPIFFE URI SAN."})
    for sid in spiffe_ids:
        parsed = parse_spiffe_id({"spiffe_id": sid})
        if not parsed["valid"]:
            findings.append({"code": "INVALID_SPIFFE_SAN", "severity": "high", "message": f"Invalid SPIFFE ID '{sid}'."})

    if cert.get("is_ca") is True:
        findings.append({"code": "LEAF_IS_CA", "severity": "critical", "message": "Workload identity certificate must not set CA:TRUE."})

    score = max(0, 100 - sum({"critical": 40, "high": 20, "medium": 10, "low": 5}.get(f["severity"], 10) for f in findings))
    return {
        "serial": str(cert.get("serial") or "unknown"),
        "lifetime_hours": lifetime_hours,
        "finding_count": len(findings),
        "score": score,
        "compliant": not any(f["severity"] in ("critical", "high") for f in findings),
        "findings": findings,
    }


def audit_rotation_overlap(args: dict[str, Any]) -> dict[str, Any]:
    active = args.get("active")
    nxt = args.get("next")
    if not isinstance(active, dict) or not isinstance(nxt, dict):
        raise ValueError("'active' and 'next' must be JSON objects.")
    min_overlap_hours = float(args.get("min_overlap_hours", 24.0))
    max_overlap_ratio = float(args.get("max_overlap_ratio", 0.5))

    a_nb, a_na = _parse_iso(active.get("not_before")), _parse_iso(active.get("not_after"))
    n_nb, n_na = _parse_iso(nxt.get("not_before")), _parse_iso(nxt.get("not_after"))
    if not all((a_nb, a_na, n_nb, n_na)):
        raise ValueError("Both 'active' and 'next' require valid ISO not_before and not_after.")

    overlap_sec = max(0.0, (min(a_na, n_na) - max(a_nb, n_nb)).total_seconds())
    overlap_hours = round(overlap_sec / 3600.0, 2)
    active_life_h = max(0.01, (a_na - a_nb).total_seconds() / 3600.0)
    overlap_ratio = round(overlap_hours / active_life_h, 4)

    issues: list[str] = []
    if overlap_hours == 0.0:
        issues.append("Zero overlap gap between active and next certificates; cutover outage risk.")
    elif overlap_hours < min_overlap_hours:
        issues.append(f"Overlap {overlap_hours}h is below minimum {min_overlap_hours}h.")
    if overlap_ratio > max_overlap_ratio:
        issues.append(f"Overlap ratio {overlap_ratio} exceeds {max_overlap_ratio}; shorten overlap or extend rotation cadence.")
    if active.get("serial") and active.get("serial") == nxt.get("serial"):
        issues.append("Active and next certificates share the same serial number.")
    if n_na <= a_na:
        issues.append("Next certificate does not extend validity beyond active certificate.")

    status = "gap" if overlap_hours == 0.0 else ("ok" if not issues else "warning")
    return {
        "status": status,
        "overlap_hours": overlap_hours,
        "active_lifetime_hours": round(active_life_h, 2),
        "overlap_ratio": overlap_ratio,
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_mesh_matrix(args: dict[str, Any]) -> dict[str, Any]:
    rules = args.get("rules")
    if not isinstance(rules, list):
        raise ValueError("'rules' must be a list of rule objects.")
    services = args.get("services") or []
    trusted_domains = {str(d).strip().lower() for d in (args.get("trusted_domains") or []) if str(d).strip()}
    known_ids = {str(s.get("spiffe_id") or "").strip() for s in services if isinstance(s, dict) and s.get("spiffe_id")}

    findings: list[dict[str, Any]] = []
    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            continue
        src = str(rule.get("source") or "").strip()
        dst = str(rule.get("target") or "").strip()
        if src == "*" or src.endswith("/*") or dst == "*":
            findings.append({"rule_index": idx, "code": "BROAD_WILDCARD_GRANT", "severity": "high", "message": f"Overly broad rule '{src}' -> '{dst}'."})
        for role, val in (("source", src), ("target", dst)):
            if val.startswith("spiffe://") and "*" not in val:
                parsed = parse_spiffe_id({"spiffe_id": val, "allowed_trust_domains": list(trusted_domains) if trusted_domains else None})
                if not parsed["valid"]:
                    findings.append({"rule_index": idx, "code": "INVALID_RULE_IDENTITY", "severity": "high", "message": f"Invalid {role} '{val}'."})
                if known_ids and val not in known_ids:
                    findings.append({"rule_index": idx, "code": "UNREGISTERED_PEER", "severity": "low", "message": f"{role} '{val}' not in service inventory."})

    high_count = sum(1 for f in findings if f["severity"] == "high")
    return {
        "rule_count": len(rules),
        "service_count": len(known_ids),
        "finding_count": len(findings),
        "high_severity_count": high_count,
        "compliant": high_count == 0,
        "findings": findings,
    }


_HANDLERS = {
    "parse_spiffe_id": parse_spiffe_id,
    "evaluate_peer_policy": evaluate_peer_policy,
    "audit_cert_metadata": audit_cert_metadata,
    "audit_rotation_overlap": audit_rotation_overlap,
    "audit_mesh_matrix": audit_mesh_matrix,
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
    parser = argparse.ArgumentParser(description="Zero-trust mTLS identity and rotation auditor CLI.")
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
