"""Pure-stdlib offline SSH certificate metadata and CA policy auditor."""

from __future__ import annotations

import argparse
import datetime as _dt
import ipaddress
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ssh-cert-ca-audit"

_STRONG_ALGS = frozenset({
    "ssh-ed25519", "ssh-ed25519-cert-v01", "sk-ssh-ed25519",
    "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp521",
    "rsa-sha2-256", "rsa-sha2-512",
})
_WEAK_ALGS = frozenset({"ssh-dss", "ssh-rsa", "ssh-dss-cert-v01"})
_RISKY_EXTENSIONS = frozenset({"permit-agent-forwarding", "permit-port-forwarding", "permit-x11-forwarding"})
_PRIV_PRINCIPALS = frozenset({"root", "admin", "administrator", "*"})
_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}

_CA_BASELINES: dict[str, dict[str, Any]] = {
    "bastion": {
        "max_ttl_hours": 12,
        "allowed_algorithms": ["ssh-ed25519", "ecdsa-sha2-nistp256"],
        "min_rsa_bits": 3072,
        "deny_root_principal": True,
        "require_source_address": True,
        "forbid_agent_forwarding": True,
        "require_key_id": True,
    },
    "prod": {
        "max_ttl_hours": 4,
        "allowed_algorithms": ["ssh-ed25519", "sk-ssh-ed25519"],
        "min_rsa_bits": 3072,
        "deny_root_principal": True,
        "require_source_address": True,
        "forbid_agent_forwarding": True,
        "require_key_id": True,
    },
    "breakglass": {
        "max_ttl_hours": 1,
        "allowed_algorithms": ["ssh-ed25519", "sk-ssh-ed25519"],
        "min_rsa_bits": 4096,
        "deny_root_principal": False,
        "require_source_address": True,
        "forbid_agent_forwarding": True,
        "require_key_id": True,
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_ssh_certificate",
        "description": "Audit a parsed SSH certificate metadata object for lifetime, principal, and option risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cert": {"type": "object"},
                "as_of": {"type": "string"},
                "max_ttl_hours": {"type": "integer"},
            },
            "required": ["cert"],
        },
    },
    {
        "name": "audit_ca_policy",
        "description": "Audit an SSH Certificate Authority signing policy object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "check_principal_access",
        "description": "Check whether an SSH certificate authorizes a target principal and source IP.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cert": {"type": "object"},
                "principal": {"type": "string"},
                "source_ip": {"type": "string"},
                "as_of": {"type": "string"},
            },
            "required": ["cert", "principal"],
        },
    },
    {
        "name": "score_cert_fleet",
        "description": "Audit and rank a batch of SSH certificate metadata records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "certificates": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "max_ttl_hours": {"type": "integer"},
            },
            "required": ["certificates"],
        },
    },
    {
        "name": "generate_ca_baseline",
        "description": "Generate a hardened SSH CA signing policy baseline for a tier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string", "enum": ["bastion", "prod", "breakglass"]},
            },
            "required": ["tier"],
        },
    },
]


def _parse_iso(raw: str | None) -> _dt.datetime | None:
    if not raw:
        return None
    s = str(raw).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = _dt.datetime.fromisoformat(s)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 timestamp '{raw}': {exc}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_dt.timezone.utc)
    return dt.astimezone(_dt.timezone.utc)


def _score(findings: list[dict[str, str]]) -> dict[str, Any]:
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    penalty = 0
    for f in findings:
        sev = f["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        penalty += _SEV_WEIGHT.get(sev, 5)
    penalty = min(100, penalty)
    verdict = "block" if counts["critical"] > 0 or penalty >= 45 else ("warn" if findings else "pass")
    return {
        "compliance_score": max(0, 100 - penalty),
        "severity_counts": counts,
        "findings_count": len(findings),
        "verdict": verdict,
        "findings": findings,
    }


def audit_ssh_certificate(
    cert: dict[str, Any],
    as_of: str | None = None,
    max_ttl_hours: int = 24,
) -> dict[str, Any]:
    """Audit SSH certificate metadata against ephemeral zero-trust best practices."""
    if not isinstance(cert, dict):
        raise ValueError("cert must be an object")
    now = _parse_iso(as_of) or _dt.datetime.now(tz=_dt.timezone.utc)
    findings: list[dict[str, str]] = []

    key_id = str(cert.get("key_id", "")).strip()
    serial = cert.get("serial")
    cert_type = str(cert.get("type", "user")).strip().lower()
    alg = str(cert.get("algorithm", "")).strip().lower()
    key_bits = cert.get("key_bits")
    principals = [str(p).strip() for p in (cert.get("principals") or []) if str(p).strip()]
    critical_opts = cert.get("critical_options", {}) if isinstance(cert.get("critical_options"), dict) else {}
    extensions = [str(e).strip().lower() for e in (cert.get("extensions") or []) if str(e).strip()]

    if not key_id:
        findings.append({"rule_id": "SSH-MISSING-KEY-ID", "severity": "medium", "message": "Certificate omits key_id for audit attribution."})
    if serial is None or (isinstance(serial, int) and serial <= 0):
        findings.append({"rule_id": "SSH-MISSING-SERIAL", "severity": "low", "message": "Certificate omits positive serial number."})

    if alg in _WEAK_ALGS:
        findings.append({"rule_id": "SSH-WEAK-ALG", "severity": "critical", "message": f"Deprecated SSH signature algorithm '{alg}'."})
    elif alg and alg not in _STRONG_ALGS:
        findings.append({"rule_id": "SSH-UNKNOWN-ALG", "severity": "medium", "message": f"Unrecognized SSH algorithm '{alg}'."})
    if "rsa" in alg and isinstance(key_bits, int) and key_bits < 2048:
        findings.append({"rule_id": "SSH-WEAK-RSA-BITS", "severity": "critical", "message": f"RSA key size ({key_bits} bits) is below 2048 bits."})

    valid_after = _parse_iso(cert.get("valid_after"))
    valid_before = _parse_iso(cert.get("valid_before"))
    ttl_hours: float | None = None
    if valid_after is None or valid_before is None:
        findings.append({"rule_id": "SSH-INDEFINITE-VALIDITY", "severity": "critical", "message": "Certificate lacks bounded valid_after/valid_before window."})
    else:
        ttl_hours = round((valid_before - valid_after).total_seconds() / 3600.0, 2)
        if valid_before <= valid_after:
            findings.append({"rule_id": "SSH-INVALID-WINDOW", "severity": "critical", "message": "valid_before must be after valid_after."})
        elif now > valid_before:
            findings.append({"rule_id": "SSH-EXPIRED", "severity": "critical", "message": "Certificate is expired."})
        elif now < valid_after:
            findings.append({"rule_id": "SSH-NOT-YET-VALID", "severity": "high", "message": "Certificate is not yet valid."})
        if ttl_hours > max_ttl_hours:
            sev = "high" if ttl_hours > 168 else "medium"
            findings.append({"rule_id": "SSH-EXCESSIVE-TTL", "severity": sev, "message": f"Certificate lifetime ({ttl_hours}h) exceeds max_ttl_hours ({max_ttl_hours}h)."})

    if not principals:
        findings.append({"rule_id": "SSH-EMPTY-PRINCIPALS", "severity": "high", "message": "Certificate defines zero principals (overly broad matching risk in legacy configs)."})
    else:
        for p in principals:
            if p == "*":
                findings.append({"rule_id": "SSH-WILDCARD-PRINCIPAL", "severity": "critical", "message": "Certificate grants wildcard '*' principal."})
            elif p.lower() in _PRIV_PRINCIPALS and cert_type == "user":
                findings.append({"rule_id": "SSH-ROOT-PRINCIPAL", "severity": "high", "message": f"User certificate includes privileged principal '{p}'."})

    src_addr = str(critical_opts.get("source-address", "")).strip()
    if cert_type == "user" and not src_addr:
        findings.append({"rule_id": "SSH-NO-SOURCE-ADDRESS", "severity": "medium", "message": "User certificate omits critical option 'source-address'."})
    elif src_addr:
        for cidr in [x.strip() for x in src_addr.split(",") if x.strip()]:
            try:
                net = ipaddress.ip_network(cidr, strict=False)
                if net.prefixlen == 0:
                    findings.append({"rule_id": "SSH-OPEN-SOURCE-ADDRESS", "severity": "high", "message": "critical option 'source-address' allows any network."})
            except ValueError:
                findings.append({"rule_id": "SSH-INVALID-SOURCE-CIDR", "severity": "high", "message": f"Invalid source-address CIDR '{cidr}'."})

    if "force-command" in critical_opts and str(critical_opts["force-command"]).strip() == "":
        findings.append({"rule_id": "SSH-EMPTY-FORCE-CMD", "severity": "medium", "message": "force-command critical option is empty."})

    risky_ext = sorted(set(extensions) & _RISKY_EXTENSIONS)
    if risky_ext:
        findings.append({"rule_id": "SSH-RISKY-EXTENSIONS", "severity": "medium", "message": f"Certificate grants risky forwarding extension(s): {risky_ext}."})

    res = _score(findings)
    res["key_id"] = key_id
    res["ttl_hours"] = ttl_hours
    res["cert_type"] = cert_type
    return res


def audit_ca_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Audit an SSH CA signing policy configuration."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    findings: list[dict[str, str]] = []
    max_ttl = int(policy.get("max_ttl_hours", 0))
    algs = [str(a).strip().lower() for a in (policy.get("allowed_algorithms") or []) if str(a).strip()]

    if max_ttl <= 0:
        findings.append({"rule_id": "CA-NO-TTL-CAP", "severity": "critical", "message": "CA policy omits max_ttl_hours cap."})
    elif max_ttl > 24:
        findings.append({"rule_id": "CA-LONG-TTL-CAP", "severity": "high", "message": f"CA max_ttl_hours ({max_ttl}h) exceeds 24-hour ephemeral baseline."})

    if not algs:
        findings.append({"rule_id": "CA-NO-ALG-ALLOWLIST", "severity": "high", "message": "CA policy does not pin allowed_algorithms."})
    elif any(a in _WEAK_ALGS for a in algs):
        findings.append({"rule_id": "CA-WEAK-ALG-ALLOWED", "severity": "critical", "message": f"CA policy permits deprecated algorithm(s): {[a for a in algs if a in _WEAK_ALGS]}."})

    if not policy.get("deny_root_principal", False):
        findings.append({"rule_id": "CA-ALLOWS-ROOT", "severity": "high", "message": "CA policy does not block root/admin principals."})
    if not policy.get("require_source_address", False):
        findings.append({"rule_id": "CA-NO-SOURCE-REQ", "severity": "medium", "message": "CA policy does not enforce source-address critical option."})
    if not policy.get("forbid_agent_forwarding", False):
        findings.append({"rule_id": "CA-AGENT-FWD-ALLOWED", "severity": "medium", "message": "CA policy allows permit-agent-forwarding extension."})
    if not policy.get("require_key_id", False):
        findings.append({"rule_id": "CA-NO-KEY-ID-REQ", "severity": "low", "message": "CA policy should require unique key_id for auditability."})

    return _score(findings)


def check_principal_access(
    cert: dict[str, Any],
    principal: str,
    source_ip: str | None = None,
    as_of: str | None = None,
) -> dict[str, Any]:
    """Check whether an SSH cert authorizes access for (principal, source_ip)."""
    if not isinstance(cert, dict):
        raise ValueError("cert must be an object")
    now = _parse_iso(as_of) or _dt.datetime.now(tz=_dt.timezone.utc)
    reasons: list[str] = []

    va = _parse_iso(cert.get("valid_after"))
    vb = _parse_iso(cert.get("valid_before"))
    if va and now < va:
        reasons.append("Certificate is not yet valid.")
    if vb and now > vb:
        reasons.append("Certificate is expired.")

    principals = [str(p).strip() for p in (cert.get("principals") or []) if str(p).strip()]
    if principal not in principals:
        reasons.append(f"Principal '{principal}' not present in certificate principals {principals}.")

    crit = cert.get("critical_options", {}) if isinstance(cert.get("critical_options"), dict) else {}
    src_rule = str(crit.get("source-address", "")).strip()
    if src_rule and source_ip:
        try:
            addr = ipaddress.ip_address(source_ip.strip())
            matched_ip = any(
                addr.version == ipaddress.ip_network(c.strip(), strict=False).version
                and addr in ipaddress.ip_network(c.strip(), strict=False)
                for c in src_rule.split(",") if c.strip()
            )
            if not matched_ip:
                reasons.append(f"Source IP '{source_ip}' outside allowed source-address '{src_rule}'.")
        except ValueError:
            reasons.append(f"Invalid source_ip '{source_ip}'.")

    allowed = len(reasons) == 0
    return {"allowed": allowed, "decision": "allow" if allowed else "deny", "principal": principal, "reasons": reasons}


def score_cert_fleet(
    certificates: list[dict[str, Any]],
    as_of: str | None = None,
    max_ttl_hours: int = 24,
) -> dict[str, Any]:
    """Audit and summarize a batch of SSH certificate metadata records."""
    if not isinstance(certificates, list) or not certificates:
        raise ValueError("certificates must be a non-empty list")
    reports = [audit_ssh_certificate(c, as_of=as_of, max_ttl_hours=max_ttl_hours) for c in certificates]
    verdicts = {"pass": 0, "warn": 0, "block": 0}
    for r in reports:
        verdicts[r["verdict"]] += 1
    avg_score = round(sum(r["compliance_score"] for r in reports) / len(reports), 2)
    return {"total": len(reports), "average_score": avg_score, "verdict_counts": verdicts, "reports": reports}


def generate_ca_baseline(tier: str = "prod") -> dict[str, Any]:
    """Return a hardened SSH CA signing policy baseline."""
    key = tier.strip().lower()
    if key not in _CA_BASELINES:
        raise ValueError(f"Unsupported tier '{tier}'. Expected one of {sorted(_CA_BASELINES)}")
    pol = json.loads(json.dumps(_CA_BASELINES[key]))
    return {"tier": key, "policy": pol, "audit": audit_ca_policy(pol)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_ssh_certificate":
            result = audit_ssh_certificate(args["cert"], as_of=args.get("as_of"), max_ttl_hours=int(args.get("max_ttl_hours", 24)))
        elif tool_name == "audit_ca_policy":
            result = audit_ca_policy(args["policy"])
        elif tool_name == "check_principal_access":
            result = check_principal_access(args["cert"], str(args["principal"]), source_ip=args.get("source_ip"), as_of=args.get("as_of"))
        elif tool_name == "score_cert_fleet":
            result = score_cert_fleet(args["certificates"], as_of=args.get("as_of"), max_ttl_hours=int(args.get("max_ttl_hours", 24)))
        elif tool_name == "generate_ca_baseline":
            result = generate_ca_baseline(str(args.get("tier", "prod")))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SSH certificate & CA policy auditor")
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
