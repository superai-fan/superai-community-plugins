"""Pure-stdlib offline X.509/TLS certificate metadata, SAN, and chain auditor."""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from typing import Any

PLUGIN_ID = "superai-cert-x509-auditor"

_WEAK_SIG_TOKENS = ("md2", "md5", "sha1", "sha-1")
_MIN_KEY_BITS = {"RSA": 2048, "DSA": 2048, "EC": 256, "ECDSA": 256, "ED25519": 256, "ED448": 448}
_MAX_LEAF_DAYS = 398
_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_certificate",
        "description": "Audit a parsed X.509 certificate metadata object for security and validity issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cert": {"type": "object"},
                "as_of": {"type": "string", "description": "ISO-8601 UTC timestamp for evaluation."},
                "hostname": {"type": "string", "description": "Optional hostname to verify against SAN."},
                "warn_days": {"type": "integer"},
            },
            "required": ["cert"],
        },
    },
    {
        "name": "verify_chain",
        "description": "Verify subject/issuer linkage, AKI/SKI, CA constraints, and validity along a chain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chain": {"type": "array", "items": {"type": "object"}},
                "trusted_roots": {"type": "array", "items": {"type": "string"}},
                "as_of": {"type": "string"},
            },
            "required": ["chain"],
        },
    },
    {
        "name": "match_san_hostname",
        "description": "Match a hostname against SAN DNS patterns using RFC 6125 single-label wildcard rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hostname": {"type": "string"},
                "san_dns": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["hostname", "san_dns"],
        },
    },
    {
        "name": "score_expiry_batch",
        "description": "Score and prioritize a list of certificates by expiry urgency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "certificates": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
            },
            "required": ["certificates"],
        },
    },
    {
        "name": "generate_renewal_checklist",
        "description": "Generate a prioritized TLS certificate renewal checklist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cert": {"type": "object"},
                "as_of": {"type": "string"},
                "hostname": {"type": "string"},
            },
            "required": ["cert"],
        },
    },
]


def _parse_iso_utc(raw: str | None) -> _dt.datetime:
    if not raw:
        return _dt.datetime.now(tz=_dt.timezone.utc)
    cleaned = str(raw).strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = _dt.datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 timestamp: {raw}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_dt.timezone.utc)
    return dt.astimezone(_dt.timezone.utc)


def _add_finding(
    findings: list[dict[str, str]],
    rule_id: str,
    severity: str,
    message: str,
    remediation: str,
) -> None:
    findings.append({
        "id": rule_id,
        "severity": severity,
        "message": message,
        "remediation": remediation,
    })


def match_san_hostname(hostname: str, san_dns: list[str]) -> dict[str, Any]:
    """Match hostname against SAN DNS list using RFC 6125 single-label wildcard rules."""
    if not isinstance(hostname, str) or not hostname.strip():
        raise ValueError("hostname must be a non-empty string")
    if not isinstance(san_dns, list):
        raise ValueError("san_dns must be a list of strings")

    host = hostname.strip().lower().rstrip(".")
    host_labels = host.split(".")
    matched_pattern: str | None = None
    match_type = "none"
    warnings: list[str] = []

    for raw_pat in san_dns:
        pat = str(raw_pat).strip().lower().rstrip(".")
        if not pat:
            continue
        if pat == host:
            matched_pattern = raw_pat
            match_type = "exact"
            break
        if "*" in pat:
            pat_labels = pat.split(".")
            if pat_labels[0] != "*" or pat.count("*") > 1:
                warnings.append(f"Invalid wildcard position in SAN '{raw_pat}'.")
                continue
            if len(pat_labels) < 3:
                warnings.append(f"Overly broad wildcard SAN '{raw_pat}' rejected (must have >= 3 labels).")
                continue
            if len(host_labels) == len(pat_labels) and host_labels[1:] == pat_labels[1:]:
                matched_pattern = raw_pat
                match_type = "wildcard"

    return {
        "hostname": host,
        "matched": matched_pattern is not None,
        "matched_pattern": matched_pattern,
        "match_type": match_type,
        "warnings": warnings,
    }


def _evaluate_validity(
    cert: dict[str, Any],
    now: _dt.datetime,
    warn_days: int,
    findings: list[dict[str, str]],
) -> dict[str, Any]:
    nb_raw = cert.get("not_before")
    na_raw = cert.get("not_after")
    if not nb_raw or not na_raw:
        _add_finding(findings, "CERT-MISSING-VALIDITY", "high", "Certificate lacks not_before or not_after timestamp.", "Provide valid ISO-8601 validity timestamps.")
        return {"days_remaining": None, "lifetime_days": None, "status": "unknown"}

    not_before = _parse_iso_utc(str(nb_raw))
    not_after = _parse_iso_utc(str(na_raw))
    lifetime_days = (not_after - not_before).days
    days_remaining = (not_after - now).days

    status = "valid"
    if not_after <= not_before:
        status = "invalid_window"
        _add_finding(findings, "CERT-INVALID-WINDOW", "critical", "not_after is not after not_before.", "Reissue certificate with valid time bounds.")
    elif now < not_before:
        status = "not_yet_valid"
        _add_finding(findings, "CERT-NOT-YET-VALID", "high", f"Certificate is not valid until {not_before.isoformat()}.", "Check system clock or deploy the active certificate.")
    elif now > not_after:
        status = "expired"
        _add_finding(findings, "CERT-EXPIRED", "critical", f"Certificate expired on {not_after.isoformat()}.", "Rotate and deploy a renewed certificate immediately.")
    elif days_remaining <= 7:
        status = "expiring_critical"
        _add_finding(findings, "CERT-EXPIRING-SOON", "high", f"Certificate expires in {days_remaining} day(s).", "Trigger emergency renewal now.")
    elif days_remaining <= warn_days:
        status = "expiring_warn"
        _add_finding(findings, "CERT-EXPIRING-WARN", "medium", f"Certificate expires in {days_remaining} day(s) (<= {warn_days}).", "Schedule certificate renewal.")

    is_ca = bool(cert.get("is_ca", False))
    if not is_ca and lifetime_days > _MAX_LEAF_DAYS:
        _add_finding(
            findings, "CERT-EXCESSIVE-LIFETIME", "medium",
            f"Leaf certificate validity ({lifetime_days} days) exceeds {_MAX_LEAF_DAYS}-day baseline.",
            "Issue shorter-lived certificates (90-398 days) with automated renewal.",
        )

    return {
        "not_before": not_before.isoformat(),
        "not_after": not_after.isoformat(),
        "days_remaining": days_remaining,
        "lifetime_days": lifetime_days,
        "status": status,
    }


def audit_certificate(
    cert: dict[str, Any],
    as_of: str | None = None,
    hostname: str | None = None,
    warn_days: int = 30,
) -> dict[str, Any]:
    """Audit a single parsed X.509 certificate metadata object."""
    if not isinstance(cert, dict):
        raise ValueError("cert must be an object")
    now = _parse_iso_utc(as_of)
    findings: list[dict[str, str]] = []

    subject = str(cert.get("subject", "")).strip()
    issuer = str(cert.get("issuer", "")).strip()
    is_ca = bool(cert.get("is_ca", False))
    if not subject:
        _add_finding(findings, "CERT-MISSING-SUBJECT", "medium", "Certificate subject is empty.", "Include a valid subject DN or SAN.")
    if subject and issuer and subject == issuer and not is_ca:
        _add_finding(findings, "CERT-SELF-SIGNED-LEAF", "high", "Leaf certificate is self-signed (subject == issuer).", "Issue leaf certificates from a trusted CA.")

    validity = _evaluate_validity(cert, now, int(warn_days), findings)

    key_type = str(cert.get("key_type", "")).strip().upper()
    key_bits = cert.get("key_bits")
    if key_type:
        min_bits = _MIN_KEY_BITS.get(key_type)
        if min_bits is None:
            _add_finding(findings, "CERT-UNKNOWN-KEYTYPE", "medium", f"Unrecognized key type '{key_type}'.", "Use RSA (>=2048), ECDSA (P-256+), or Ed25519.")
        elif isinstance(key_bits, int) and key_bits < min_bits:
            _add_finding(
                findings, "CERT-WEAK-KEY", "high",
                f"{key_type} key size ({key_bits} bits) is below minimum {min_bits} bits.",
                f"Generate a new {key_type} key with >= {min_bits} bits.",
            )
    else:
        _add_finding(findings, "CERT-MISSING-KEYTYPE", "low", "Key algorithm metadata missing.", "Include key_type and key_bits fields.")

    sig_alg = str(cert.get("signature_alg", "")).strip().lower()
    if sig_alg and any(tok in sig_alg for tok in _WEAK_SIG_TOKENS):
        _add_finding(
            findings, "CERT-WEAK-SIG-ALG", "critical",
            f"Deprecated weak signature algorithm '{cert.get('signature_alg')}'.",
            "Reissue certificate using SHA-256, SHA-384, or Ed25519.",
        )

    san_dns = cert.get("san_dns", [])
    if not isinstance(san_dns, list):
        san_dns = []
    if not is_ca and not san_dns:
        _add_finding(findings, "CERT-MISSING-SAN", "high", "Leaf certificate has no SAN DNS entries.", "Always populate Subject Alternative Name (DNS).")

    san_check: dict[str, Any] | None = None
    if hostname:
        san_check = match_san_hostname(hostname, san_dns)
        if not san_check["matched"]:
            _add_finding(
                findings, "CERT-HOSTNAME-MISMATCH", "critical",
                f"Hostname '{hostname}' does not match any SAN entry.",
                "Add the exact hostname or valid single-label wildcard to SAN.",
            )

    if cert.get("revoked") is True:
        _add_finding(findings, "CERT-REVOKED", "critical", "Certificate is marked revoked.", "Replace revoked certificate immediately.")

    penalty = min(100, sum(_SEV_WEIGHT.get(f["severity"], 5) for f in findings))
    verdict = "block" if any(f["severity"] == "critical" for f in findings) or penalty >= 45 else (
        "warn" if findings else "pass"
    )
    return {
        "subject": subject,
        "issuer": issuer,
        "is_ca": is_ca,
        "validity": validity,
        "san_check": san_check,
        "risk_score": penalty,
        "health_score": max(0, 100 - penalty),
        "verdict": verdict,
        "findings": findings,
    }


def verify_chain(
    chain: list[dict[str, Any]],
    trusted_roots: list[str] | None = None,
    as_of: str | None = None,
) -> dict[str, Any]:
    """Verify ordered X.509 certificate chain [leaf, intermediate..., root?]."""
    if not isinstance(chain, list) or not chain:
        raise ValueError("chain must be a non-empty list of certificate objects")
    now = _parse_iso_utc(as_of)
    findings: list[dict[str, str]] = []
    link_results: list[dict[str, Any]] = []

    for idx, cert in enumerate(chain):
        rep = audit_certificate(cert, as_of=now.isoformat())
        for f in rep["findings"]:
            if idx == 0 or f["id"] not in ("CERT-MISSING-SAN", "CERT-EXCESSIVE-LIFETIME"):
                findings.append({**f, "message": f"[cert:{idx}] {f['message']}"})
        if idx > 0 and not cert.get("is_ca", False):
            _add_finding(findings, "CHAIN-NON-CA-ISSUER", "critical", f"[cert:{idx}] Intermediate/root certificate lacks is_ca=true.", "Ensure issuing certificates carry CA:TRUE basic constraint.")
        if idx < len(chain) - 1:
            parent = chain[idx + 1]
            c_issuer = str(cert.get("issuer", "")).strip()
            p_subject = str(parent.get("subject", "")).strip()
            issuer_ok = bool(c_issuer and p_subject and c_issuer == p_subject)
            aki = str(cert.get("aki", "")).strip()
            ski = str(parent.get("ski", "")).strip()
            keyid_ok = (aki == ski) if (aki and ski) else True
            link_results.append({
                "child_index": idx,
                "parent_index": idx + 1,
                "issuer_matches_subject": issuer_ok,
                "aki_matches_ski": keyid_ok,
            })
            if not issuer_ok:
                _add_finding(findings, "CHAIN-BROKEN-LINK", "critical", f"Chain break: cert[{idx}] issuer '{c_issuer}' != cert[{idx + 1}] subject '{p_subject}'.", "Include the matching intermediate CA certificate.")
            if not keyid_ok:
                _add_finding(findings, "CHAIN-KEYID-MISMATCH", "high", f"AKI/SKI mismatch between cert[{idx}] and cert[{idx + 1}].", "Verify chain uses the correct cross-signed intermediate.")

    top = chain[-1]
    top_issuer = str(top.get("issuer", "")).strip()
    root_trusted = True
    if trusted_roots is not None:
        roots_norm = {str(r).strip() for r in trusted_roots if str(r).strip()}
        top_subject = str(top.get("subject", "")).strip()
        root_trusted = (top_subject in roots_norm) or (top_issuer in roots_norm)
        if not root_trusted:
            _add_finding(findings, "CHAIN-UNTRUSTED-ROOT", "critical", f"Top issuer '{top_issuer}' is not in trusted_roots.", "Install or pin the expected root CA in the trust store.")

    has_critical = any(f["severity"] == "critical" for f in findings)
    return {
        "chain_length": len(chain),
        "root_trusted": root_trusted,
        "links": link_results,
        "verdict": "block" if has_critical else ("warn" if findings else "pass"),
        "findings": findings,
    }


def score_expiry_batch(certificates: list[dict[str, Any]], as_of: str | None = None) -> dict[str, Any]:
    """Rank certificates by expiry urgency score (0-100, higher = more urgent)."""
    if not isinstance(certificates, list) or not certificates:
        raise ValueError("certificates must be a non-empty list")
    now = _parse_iso_utc(as_of)
    items: list[dict[str, Any]] = []
    for idx, cert in enumerate(certificates):
        rep = audit_certificate(cert, as_of=now.isoformat())
        days = rep["validity"]["days_remaining"]
        if days is None:
            urgency = 50
            bucket = "unknown"
        elif days < 0:
            urgency = 100
            bucket = "expired"
        elif days <= 7:
            urgency = 92
            bucket = "critical_7d"
        elif days <= 30:
            urgency = 70
            bucket = "warn_30d"
        elif days <= 60:
            urgency = 40
            bucket = "plan_60d"
        else:
            urgency = 10
            bucket = "healthy"
        items.append({
            "id": str(cert.get("id", cert.get("subject", f"cert-{idx}"))),
            "subject": rep["subject"],
            "days_remaining": days,
            "urgency_score": urgency,
            "bucket": bucket,
            "verdict": rep["verdict"],
        })
    items.sort(key=lambda x: (-x["urgency_score"], x["days_remaining"] if x["days_remaining"] is not None else -9999))
    buckets: dict[str, int] = {}
    for item in items:
        buckets[item["bucket"]] = buckets.get(item["bucket"], 0) + 1
    return {"total": len(items), "bucket_counts": buckets, "ranked": items}


def generate_renewal_checklist(
    cert: dict[str, Any],
    as_of: str | None = None,
    hostname: str | None = None,
) -> dict[str, Any]:
    """Generate an actionable renewal checklist based on certificate findings."""
    audit = audit_certificate(cert, as_of=as_of, hostname=hostname)
    steps: list[dict[str, str]] = []
    finding_ids = {f["id"] for f in audit["findings"]}

    if "CERT-WEAK-KEY" in finding_ids or "CERT-WEAK-SIG-ALG" in finding_ids:
        steps.append({"priority": "P0", "action": "Generate a fresh key pair (RSA-2048+ or ECDSA P-256 / Ed25519) with SHA-256+ signing."})
    if "CERT-EXPIRED" in finding_ids or "CERT-EXPIRING-SOON" in finding_ids:
        steps.append({"priority": "P0", "action": "Issue and hot-reload the renewed certificate across all edge/ingress endpoints immediately."})
    if "CERT-REVOKED" in finding_ids:
        steps.append({"priority": "P0", "action": "Revoke compromised credentials, rotate keys, and verify OCSP stapling after replacement."})
    if "CERT-MISSING-SAN" in finding_ids or "CERT-HOSTNAME-MISMATCH" in finding_ids:
        steps.append({"priority": "P1", "action": "Populate Subject Alternative Name (DNS) with all exact service hostnames."})
    if "CERT-EXCESSIVE-LIFETIME" in finding_ids:
        steps.append({"priority": "P2", "action": "Shorten leaf certificate lifetime to 90 days and enable automated renewal."})
    steps.append({"priority": "P2", "action": "Verify full chain delivery (leaf + intermediates) and monitor expiry alerts at 30d/14d/7d."})
    return {
        "subject": audit["subject"],
        "verdict": audit["verdict"],
        "days_remaining": audit["validity"]["days_remaining"],
        "step_count": len(steps),
        "checklist": steps,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_certificate":
            result = audit_certificate(
                args["cert"],
                as_of=args.get("as_of"),
                hostname=args.get("hostname"),
                warn_days=int(args.get("warn_days", 30)),
            )
        elif tool_name == "verify_chain":
            result = verify_chain(
                args["chain"],
                trusted_roots=args.get("trusted_roots"),
                as_of=args.get("as_of"),
            )
        elif tool_name == "match_san_hostname":
            result = match_san_hostname(args["hostname"], args["san_dns"])
        elif tool_name == "score_expiry_batch":
            result = score_expiry_batch(args["certificates"], as_of=args.get("as_of"))
        elif tool_name == "generate_renewal_checklist":
            result = generate_renewal_checklist(
                args["cert"],
                as_of=args.get("as_of"),
                hostname=args.get("hostname"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline X.509 certificate auditor")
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
