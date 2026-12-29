"""Pure-stdlib OWASP and zero-trust security architecture design-review toolkit."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sec-threat-skill"

_VALID_EXPOSURE = ("internal", "partner", "public")
_VALID_SENSITIVITY = ("low", "moderate", "high", "restricted")
_VALID_CONTROL_STATES = ("pass", "partial", "missing", "na")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_DOMAIN_WEIGHTS: dict[str, float] = {
    "authn": 0.20,
    "authz": 0.20,
    "input_validation": 0.15,
    "cryptography": 0.18,
    "logging_monitoring": 0.12,
    "supply_chain": 0.15,
}

_CONTROLS: tuple[dict[str, Any], ...] = (
    {"id": "AUTHN-01", "domain": "authn", "title": "Authenticate every non-public endpoint with strong identity tokens.", "critical": True, "min_exposure": "internal", "min_sensitivity": "low"},
    {"id": "AUTHN-02", "domain": "authn", "title": "Use short-lived access tokens with revocation/rotation support.", "critical": False, "min_exposure": "internal", "min_sensitivity": "moderate"},
    {"id": "AUTHN-03", "domain": "authn", "title": "Enforce MFA/step-up auth for privileged or admin operations.", "critical": True, "min_exposure": "partner", "min_sensitivity": "moderate"},
    {"id": "AUTHZ-01", "domain": "authz", "title": "Enforce default-deny server-side RBAC/ABAC on all protected routes.", "critical": True, "min_exposure": "internal", "min_sensitivity": "low"},
    {"id": "AUTHZ-02", "domain": "authz", "title": "Verify tenant and object-level ownership to prevent IDOR.", "critical": True, "min_exposure": "partner", "min_sensitivity": "moderate"},
    {"id": "AUTHZ-03", "domain": "authz", "title": "Apply least-privilege service accounts with scoped permissions.", "critical": False, "min_exposure": "internal", "min_sensitivity": "low"},
    {"id": "INP-01", "domain": "input_validation", "title": "Validate all external inputs against strict typed schemas and size bounds.", "critical": True, "min_exposure": "internal", "min_sensitivity": "low"},
    {"id": "INP-02", "domain": "input_validation", "title": "Use parameterized queries and output encoding everywhere.", "critical": True, "min_exposure": "internal", "min_sensitivity": "low"},
    {"id": "INP-03", "domain": "input_validation", "title": "Apply per-client rate limiting and abuse quotas on edge routes.", "critical": False, "min_exposure": "public", "min_sensitivity": "low"},
    {"id": "CRY-01", "domain": "cryptography", "title": "Enforce TLS 1.2+ (prefer 1.3) for all external and internal network hops.", "critical": True, "min_exposure": "internal", "min_sensitivity": "low"},
    {"id": "CRY-02", "domain": "cryptography", "title": "Encrypt sensitive data at rest with AEAD ciphers and managed keys.", "critical": True, "min_exposure": "internal", "min_sensitivity": "high"},
    {"id": "CRY-03", "domain": "cryptography", "title": "Use modern hash/KDF algorithms and forbid deprecated digests.", "critical": False, "min_exposure": "internal", "min_sensitivity": "moderate"},
    {"id": "LOG-01", "domain": "logging_monitoring", "title": "Emit structured audit logs for auth, privilege, and data-export events.", "critical": False, "min_exposure": "internal", "min_sensitivity": "moderate"},
    {"id": "LOG-02", "domain": "logging_monitoring", "title": "Redact tokens, credentials, and raw PII from logs and error traces.", "critical": True, "min_exposure": "internal", "min_sensitivity": "low"},
    {"id": "LOG-03", "domain": "logging_monitoring", "title": "Configure alerts for anomalous auth failures and policy violations.", "critical": False, "min_exposure": "public", "min_sensitivity": "moderate"},
    {"id": "SUP-01", "domain": "supply_chain", "title": "Pin dependency versions with lockfiles and integrity hashes.", "critical": False, "min_exposure": "internal", "min_sensitivity": "low"},
    {"id": "SUP-02", "domain": "supply_chain", "title": "Maintain SBOM and run offline dependency/static security checks in CI.", "critical": False, "min_exposure": "partner", "min_sensitivity": "moderate"},
    {"id": "SUP-03", "domain": "supply_chain", "title": "Isolate untrusted plugin or worker workloads with minimal OS privileges.", "critical": True, "min_exposure": "public", "min_sensitivity": "high"},
)

_EXP_RANK = {val: idx for idx, val in enumerate(_VALID_EXPOSURE)}
_SENS_RANK = {val: idx for idx, val in enumerate(_VALID_SENSITIVITY)}

_GAP_RULES: tuple[tuple[str, str, str, str, str], ...] = (
    ("plaintext_transport", "critical", "cryptography", r"\b(plaintext\s+http|unencrypted\s+traffic|no\s+tls|http\s+only)\b", "Enforce TLS 1.2+/1.3 across all external and east-west traffic."),
    ("weak_hash_algorithm", "high", "cryptography", r"\b(md5|sha-?1|des\b|rc4)\b", "Replace legacy digest/cipher with SHA-256+, AES-GCM, or Argon2id/scrypt."),
    ("missing_auth_control", "critical", "authn", r"\b(no\s+auth|unauthenticated|anonymous\s+write|bypass\s+auth)\b", "Require authenticated identity tokens and fail closed on missing credentials."),
    ("missing_tenant_isolation", "critical", "authz", r"\b(shared\s+table\s+without\s+tenant|no\s+tenant\s+isolation|skip\s+ownership)\b", "Add mandatory server-side tenant/owner predicates on every query."),
    ("sensitive_data_in_logs", "high", "logging_monitoring", r"\b(log(?:s|ging)?\s+(?:raw\s+)?(?:pii|tokens|passwords|credentials)|dump\s+headers)\b", "Implement structured allowlist logging and redact credentials/PII."),
    ("missing_rate_limit", "medium", "input_validation", r"\b(no\s+rate\s+limit|unlimited\s+retries|unbounded\s+upload)\b", "Enforce rate limits, payload size caps, and bounded retry budgets."),
    ("unpinned_dependencies", "medium", "supply_chain", r"\b(unpinned\s+dep|latest\s+tag|floating\s+version)\b", "Pin exact versions and verify checksums during builds."),
    ("wildcard_permissions", "high", "authz", r"\b(wildcard\s+permission|admin\s+for\s+all|broad\s+role)\b", "Scope roles to least-privilege actions and specific resource prefixes."),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_review_checklist",
        "description": "Generate an OWASP/zero-trust security review checklist tailored by exposure and sensitivity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "exposure": {"type": "string", "enum": list(_VALID_EXPOSURE)},
                "data_sensitivity": {"type": "string", "enum": list(_VALID_SENSITIVITY)},
                "domains": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "score_control_coverage",
        "description": "Score declared control statuses across security domains and flag critical gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "controls": {"type": "array", "items": {"type": "object"}},
                "exposure": {"type": "string", "enum": list(_VALID_EXPOSURE)},
                "data_sensitivity": {"type": "string", "enum": list(_VALID_SENSITIVITY)},
            },
            "required": ["controls"],
        },
    },
    {
        "name": "audit_design_gaps",
        "description": "Scan architecture description text for missing security mitigations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "description": {"type": "string"},
                "exposure": {"type": "string", "enum": list(_VALID_EXPOSURE)},
                "data_sensitivity": {"type": "string", "enum": list(_VALID_SENSITIVITY)},
            },
            "required": ["description"],
        },
    },
    {
        "name": "evaluate_signoff_gate",
        "description": "Compute security sign-off verdict from coverage score, gaps, and exceptions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "controls": {"type": "array", "items": {"type": "object"}},
                "description": {"type": "string"},
                "exceptions": {"type": "array", "items": {"type": "object"}},
                "exposure": {"type": "string", "enum": list(_VALID_EXPOSURE)},
                "data_sensitivity": {"type": "string", "enum": list(_VALID_SENSITIVITY)},
            },
            "required": ["controls"],
        },
    },
    {
        "name": "render_signoff_memo",
        "description": "Render a Markdown security architecture design-review sign-off memo.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "system_name": {"type": "string"},
                "reviewer": {"type": "string"},
                "owner": {"type": "string"},
                "date": {"type": "string"},
                "exposure": {"type": "string", "enum": list(_VALID_EXPOSURE)},
                "data_sensitivity": {"type": "string", "enum": list(_VALID_SENSITIVITY)},
                "controls": {"type": "array", "items": {"type": "object"}},
                "description": {"type": "string"},
                "exceptions": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["system_name", "controls"],
        },
    },
]


def _normalize_profile(exposure: str, data_sensitivity: str) -> tuple[str, str]:
    exp = exposure.strip().lower()
    sens = data_sensitivity.strip().lower()
    if exp not in _VALID_EXPOSURE:
        raise ValueError(f"exposure must be one of {_VALID_EXPOSURE}")
    if sens not in _VALID_SENSITIVITY:
        raise ValueError(f"data_sensitivity must be one of {_VALID_SENSITIVITY}")
    return exp, sens


def build_review_checklist(
    exposure: str = "internal",
    data_sensitivity: str = "moderate",
    domains: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a tailored OWASP/zero-trust control checklist."""
    exp, sens = _normalize_profile(exposure, data_sensitivity)
    domain_filter = {d.strip().lower() for d in domains if str(d).strip()} if domains else None
    selected: list[dict[str, Any]] = []
    for ctrl in _CONTROLS:
        if domain_filter and ctrl["domain"] not in domain_filter:
            continue
        if _EXP_RANK[exp] >= _EXP_RANK[ctrl["min_exposure"]] or _SENS_RANK[sens] >= _SENS_RANK[ctrl["min_sensitivity"]]:
            if _EXP_RANK[exp] < _EXP_RANK[ctrl["min_exposure"]] and ctrl["domain"] in ("input_validation", "supply_chain") and _SENS_RANK[sens] < 2:
                continue
            selected.append(dict(ctrl))
    by_domain: dict[str, int] = {}
    for ctrl in selected:
        by_domain[ctrl["domain"]] = by_domain.get(ctrl["domain"], 0) + 1
    return {
        "exposure": exp,
        "data_sensitivity": sens,
        "total_controls": len(selected),
        "critical_controls": sum(1 for c in selected if c["critical"]),
        "domain_counts": by_domain,
        "controls": selected,
    }


def score_control_coverage(
    controls: list[dict[str, Any]],
    exposure: str = "internal",
    data_sensitivity: str = "moderate",
) -> dict[str, Any]:
    """Score declared control statuses across security domains."""
    if not isinstance(controls, list):
        raise ValueError("controls must be a list")
    checklist = build_review_checklist(exposure=exposure, data_sensitivity=data_sensitivity)
    status_map: dict[str, str] = {}
    for entry in controls:
        if not isinstance(entry, dict):
            continue
        cid = str(entry.get("id", "")).strip().upper()
        st = str(entry.get("status", "missing")).strip().lower()
        if st not in _VALID_CONTROL_STATES:
            raise ValueError(f"Invalid control status '{st}' for {cid}")
        if cid:
            status_map[cid] = st

    domain_pts: dict[str, list[float]] = {d: [] for d in _DOMAIN_WEIGHTS}
    missing_critical: list[str] = []
    missing_controls: list[str] = []

    for req in checklist["controls"]:
        cid = req["id"]
        st = status_map.get(cid, "missing")
        if st == "na":
            continue
        pts = 1.0 if st == "pass" else (0.5 if st == "partial" else 0.0)
        domain_pts[req["domain"]].append(pts)
        if st == "missing":
            missing_controls.append(cid)
            if req["critical"]:
                missing_critical.append(cid)
        elif st == "partial" and req["critical"]:
            missing_critical.append(cid)

    domain_scores: dict[str, float] = {}
    weighted_sum = 0.0
    active_weight = 0.0
    for domain, weight in _DOMAIN_WEIGHTS.items():
        vals = domain_pts[domain]
        if vals:
            pct = round((sum(vals) / len(vals)) * 100.0, 1)
            domain_scores[domain] = pct
            weighted_sum += pct * weight
            active_weight += weight

    overall = round(weighted_sum / active_weight) if active_weight > 0 else 0
    grade = "A" if overall >= 90 else ("B" if overall >= 75 else ("C" if overall >= 60 else "D"))
    return {
        "overall_score": overall,
        "grade": grade,
        "domain_scores": domain_scores,
        "missing_controls": missing_controls,
        "missing_critical": missing_critical,
        "exposure": checklist["exposure"],
        "data_sensitivity": checklist["data_sensitivity"],
    }


def audit_design_gaps(
    description: str,
    exposure: str = "internal",
    data_sensitivity: str = "moderate",
) -> dict[str, Any]:
    """Scan architecture description text for missing security mitigations."""
    if not isinstance(description, str) or not description.strip():
        raise ValueError("description must be a non-empty string")
    exp, sens = _normalize_profile(exposure, data_sensitivity)
    gaps: list[dict[str, str]] = []
    for rule, severity, domain, pattern, remediation in _GAP_RULES:
        if re.search(pattern, description, re.IGNORECASE):
            gaps.append({
                "rule": rule,
                "severity": severity,
                "domain": domain,
                "remediation": remediation,
            })
    lower = description.lower()
    if exp == "public" and "rate limit" not in lower and not any(g["rule"] == "missing_rate_limit" for g in gaps):
        gaps.append({
            "rule": "unverified_rate_limiting",
            "severity": "medium",
            "domain": "input_validation",
            "remediation": "Explicitly document edge rate limits for public-facing routes.",
        })
    if _SENS_RANK[sens] >= 2 and "encrypt" not in lower and "aead" not in lower:
        gaps.append({
            "rule": "unverified_encryption_at_rest",
            "severity": "high",
            "domain": "cryptography",
            "remediation": "Confirm encryption at rest and key rotation for high/restricted data.",
        })
    return {
        "exposure": exp,
        "data_sensitivity": sens,
        "gap_count": len(gaps),
        "critical_count": sum(1 for g in gaps if g["severity"] == "critical"),
        "high_count": sum(1 for g in gaps if g["severity"] == "high"),
        "gaps": gaps,
    }


def evaluate_signoff_gate(
    controls: list[dict[str, Any]],
    description: str = "",
    exceptions: list[dict[str, Any]] | None = None,
    exposure: str = "internal",
    data_sensitivity: str = "moderate",
) -> dict[str, Any]:
    """Compute security review gate decision accounting for exceptions."""
    cov = score_control_coverage(controls, exposure=exposure, data_sensitivity=data_sensitivity)
    gap_report = audit_design_gaps(description, exposure=exposure, data_sensitivity=data_sensitivity) if description.strip() else {
        "gap_count": 0, "critical_count": 0, "high_count": 0, "gaps": []
    }
    valid_exceptions: list[dict[str, Any]] = []
    invalid_exceptions: list[dict[str, Any]] = []
    for exc in exceptions or []:
        if not isinstance(exc, dict):
            continue
        owner = str(exc.get("owner", "")).strip()
        exp_date = str(exc.get("expires_on", "")).strip()
        if owner and _ISO_DATE_RE.match(exp_date):
            valid_exceptions.append({"id": str(exc.get("id", "")), "owner": owner, "expires_on": exp_date})
        else:
            invalid_exceptions.append({"id": str(exc.get("id", "")), "reason": "missing_owner_or_expiry_date"})

    score = cov["overall_score"]
    crit_blockers = gap_report["critical_count"] + len(cov["missing_critical"])
    if score < 50 or gap_report["critical_count"] > 0:
        decision = "blocked"
    elif score >= 85 and crit_blockers == 0 and gap_report["high_count"] == 0 and not invalid_exceptions:
        decision = "approved"
    elif score >= 70 and gap_report["critical_count"] == 0 and not invalid_exceptions and len(valid_exceptions) >= len(cov["missing_critical"]):
        decision = "conditional_approval"
    else:
        decision = "changes_required"

    return {
        "decision": decision,
        "coverage": cov,
        "gaps": gap_report,
        "valid_exceptions": valid_exceptions,
        "invalid_exceptions": invalid_exceptions,
    }


def render_signoff_memo(
    system_name: str,
    controls: list[dict[str, Any]],
    reviewer: str = "@security-arch",
    owner: str = "@service-owner",
    review_date: str = "TBD",
    exposure: str = "internal",
    data_sensitivity: str = "moderate",
    description: str = "",
    exceptions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Render a clean Markdown security architecture sign-off memo."""
    if not isinstance(system_name, str) or not system_name.strip():
        raise ValueError("system_name must be a non-empty string")
    gate = evaluate_signoff_gate(
        controls=controls,
        description=description,
        exceptions=exceptions,
        exposure=exposure,
        data_sensitivity=data_sensitivity,
    )
    cov = gate["coverage"]
    lines: list[str] = [
        f"# Security Review Sign-Off Memo: {system_name.strip()}",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Reviewer | {reviewer} |",
        f"| System Owner | {owner} |",
        f"| Review Date | {review_date} |",
        f"| Exposure / Sensitivity | `{exposure}` / `{data_sensitivity}` |",
        f"| Control Coverage | **{cov['overall_score']}/100 (Grade {cov['grade']})** |",
        f"| Gate Decision | **`{gate['decision']}`** |",
        "",
        "## Domain Scores",
        "| Domain | Score |",
        "| --- | --- |",
    ]
    for domain, pct in cov["domain_scores"].items():
        lines.append(f"| `{domain}` | {pct}% |")

    lines.extend(["", "## Missing or Partial Controls"])
    if cov["missing_controls"] or cov["missing_critical"]:
        for cid in sorted(set(cov["missing_controls"] + cov["missing_critical"])):
            tag = " (critical)" if cid in cov["missing_critical"] else ""
            lines.append(f"- `{cid}`{tag}")
    else:
        lines.append("- None.")

    lines.extend(["", "## Design Gaps Identified"])
    if gate["gaps"]["gaps"]:
        for gap in gate["gaps"]["gaps"]:
            lines.append(f"- **[{gap['severity'].upper()}]** `{gap['rule']}` ({gap['domain']}): {gap['remediation']}")
    else:
        lines.append("- No automated design gaps detected.")

    if gate["valid_exceptions"] or gate["invalid_exceptions"]:
        lines.extend(["", "## Accepted Exceptions"])
        for exc in gate["valid_exceptions"]:
            lines.append(f"- `{exc['id']}` — Owner: {exc['owner']}, Expires: `{exc['expires_on']}`")
        for exc in gate["invalid_exceptions"]:
            lines.append(f"- `{exc['id']}` — **INVALID** ({exc['reason']})")

    return {
        "decision": gate["decision"],
        "overall_score": cov["overall_score"],
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "build_review_checklist":
            result = build_review_checklist(
                exposure=str(payload.get("exposure", "internal")),
                data_sensitivity=str(payload.get("data_sensitivity", "moderate")),
                domains=payload.get("domains"),
            )
        elif name == "score_control_coverage":
            result = score_control_coverage(
                controls=payload["controls"],
                exposure=str(payload.get("exposure", "internal")),
                data_sensitivity=str(payload.get("data_sensitivity", "moderate")),
            )
        elif name == "audit_design_gaps":
            result = audit_design_gaps(
                description=payload["description"],
                exposure=str(payload.get("exposure", "internal")),
                data_sensitivity=str(payload.get("data_sensitivity", "moderate")),
            )
        elif name == "evaluate_signoff_gate":
            result = evaluate_signoff_gate(
                controls=payload["controls"],
                description=str(payload.get("description", "")),
                exceptions=payload.get("exceptions"),
                exposure=str(payload.get("exposure", "internal")),
                data_sensitivity=str(payload.get("data_sensitivity", "moderate")),
            )
        elif name == "render_signoff_memo":
            result = render_signoff_memo(
                system_name=payload["system_name"],
                controls=payload["controls"],
                reviewer=str(payload.get("reviewer", "@security-arch")),
                owner=str(payload.get("owner", "@service-owner")),
                review_date=str(payload.get("date", "TBD")),
                exposure=str(payload.get("exposure", "internal")),
                data_sensitivity=str(payload.get("data_sensitivity", "moderate")),
                description=str(payload.get("description", "")),
                exceptions=payload.get("exceptions"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Security architecture design-review skill")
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
