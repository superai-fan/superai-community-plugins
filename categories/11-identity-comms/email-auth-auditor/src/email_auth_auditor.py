"""Pure-stdlib offline SPF, DKIM, and DMARC DNS record auditor and generator."""

from __future__ import annotations

import argparse
import base64
import binascii
import ipaddress
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-email-auth-auditor"

SPF_LOOKUP_LIMIT = 10
SPF_LOOKUP_MECHANISMS = frozenset({"include", "a", "mx", "ptr", "exists"})
SPF_KNOWN_MECHANISMS = frozenset({"include", "a", "mx", "ptr", "exists", "ip4", "ip6", "all"})
SPF_KNOWN_MODIFIERS = frozenset({"redirect", "exp"})
DKIM_KNOWN_TAGS = frozenset({"v", "k", "p", "h", "s", "t", "n", "g"})
DMARC_KNOWN_TAGS = frozenset({"v", "p", "sp", "pct", "rua", "ruf", "adkim", "aspf", "fo", "rf", "ri"})

_DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?:[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?\.)+[A-Za-z]{2,63}$"
)
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}$")
_SELECTOR_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9])?$")
_SPF_TERM_RE = re.compile(r"^([+\-~?])?([A-Za-z][A-Za-z0-9]*)(?:(:)(.*)|(/)(.*))?$")
_TAG_NAME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9]*$")
_URI_MAILTO_RE = re.compile(r"^mailto:([^!\s]+)(?:!(\d+[kmgKMG]?))?$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_spf",
        "description": "Parse and audit an SPF TXT record including RFC 7208 DNS lookup budget counting.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "record": {"type": "string", "description": "Raw SPF TXT record string."},
                "domain": {"type": "string", "description": "Optional domain owning the SPF record."},
                "nested_lookups": {
                    "type": "object",
                    "description": "Optional offline map of included/redirected domain -> SPF TXT record.",
                },
            },
            "required": ["record"],
        },
    },
    {
        "name": "audit_dkim",
        "description": "Validate DKIM1 tag-value syntax, base64 key format, and strength hints offline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "record": {"type": "string", "description": "Raw DKIM TXT record string."},
                "selector": {"type": "string", "description": "Optional DKIM selector label."},
                "domain": {"type": "string", "description": "Optional signing domain."},
            },
            "required": ["record"],
        },
    },
    {
        "name": "audit_dmarc",
        "description": "Audit DMARC1 policy, subdomain policy, pct, alignment modes, and reporting URIs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "record": {"type": "string", "description": "Raw DMARC TXT record string."},
                "domain": {"type": "string", "description": "Optional organizational domain."},
            },
            "required": ["record"],
        },
    },
    {
        "name": "score_domain_posture",
        "description": "Compute weighted spoofing-protection score and remediation plan across SPF, DKIM, DMARC.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "domain": {"type": "string"},
                "spf_record": {"type": "string"},
                "dkim_record": {"type": "string"},
                "dmarc_record": {"type": "string"},
                "nested_lookups": {"type": "object"},
            },
        },
    },
    {
        "name": "generate_hardened_records",
        "description": "Generate hardened SPF, DMARC, and DKIM TXT record templates for a domain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "domain": {"type": "string"},
                "include_domains": {"type": "array", "items": {"type": "string"}},
                "ip4_ranges": {"type": "array", "items": {"type": "string"}},
                "ip6_ranges": {"type": "array", "items": {"type": "string"}},
                "selector": {"type": "string"},
                "rua_email": {"type": "string"},
                "ruf_email": {"type": "string"},
                "policy": {"type": "string", "enum": ["none", "quarantine", "reject"]},
                "strict_alignment": {"type": "boolean"},
                "allow_subdomains": {"type": "boolean"},
            },
            "required": ["domain"],
        },
    },
]


def _make_issue(severity: str, code: str, message: str) -> dict[str, str]:
    return {"severity": severity, "code": code, "message": message}


def _deduct_score(issues: list[dict[str, str]]) -> int:
    penalties = {"critical": 40, "high": 25, "medium": 12, "low": 5, "info": 0}
    total = sum(penalties.get(item["severity"], 0) for item in issues)
    return max(0, 100 - total)


def _verdict_from_issues(issues: list[dict[str, str]]) -> str:
    severities = {item["severity"] for item in issues}
    if "critical" in severities or "high" in severities:
        return "fail"
    if "medium" in severities or "low" in severities:
        return "warn"
    return "pass"


def _parse_tag_value_record(record: str) -> tuple[list[tuple[str, str]], list[str], list[dict[str, str]]]:
    issues: list[dict[str, str]] = []
    pairs: list[tuple[str, str]] = []
    duplicates: list[str] = []
    seen: set[str] = set()
    for chunk in record.split(";"):
        part = chunk.strip()
        if not part:
            continue
        if "=" not in part:
            issues.append(_make_issue("high", "MALFORMED_TAG", f"Missing '=' in tag segment: {part!r}"))
            continue
        raw_key, raw_val = part.split("=", 1)
        key = raw_key.strip().lower()
        val = raw_val.strip()
        if not _TAG_NAME_RE.match(key):
            issues.append(_make_issue("high", "INVALID_TAG_NAME", f"Invalid tag name: {raw_key!r}"))
            continue
        if key in seen:
            duplicates.append(key)
            issues.append(_make_issue("high", "DUPLICATE_TAG", f"Duplicate tag '{key}' found"))
        seen.add(key)
        pairs.append((key, val))
    return pairs, duplicates, issues


def _validate_cidr(value: str, version: int) -> bool:
    try:
        net = ipaddress.ip_network(value, strict=False)
        return net.version == version
    except ValueError:
        return False


def _estimate_rsa_bits(der_len: int) -> int:
    if der_len <= 0:
        return 0
    if der_len < 130:
        return 512
    if der_len < 190:
        return 1024
    if der_len < 340:
        return 2048
    if der_len < 470:
        return 3072
    return 4096


def _resolve_spf_lookups(
    record: str,
    owner: str,
    nested_map: dict[str, str],
    visited: set[str],
    issues: list[dict[str, str]],
) -> tuple[int, list[dict[str, Any]], list[str]]:
    tokens = record.strip().split()
    terms: list[dict[str, Any]] = []
    breakdown: list[str] = []
    lookups = 0
    for term in tokens[1:]:
        if "=" in term and term.split("=", 1)[0].lower() in SPF_KNOWN_MODIFIERS:
            mod_name, mod_val = term.split("=", 1)
            mod_key = mod_name.lower()
            terms.append({"kind": "modifier", "name": mod_key, "value": mod_val})
            if mod_key == "redirect":
                lookups += 1
                target = mod_val.strip().lower()
                breakdown.append(f"redirect={target} (+1)")
                if target in visited:
                    issues.append(_make_issue("critical", "SPF_LOOP", f"Redirect cycle detected at '{target}'"))
                elif target in nested_map:
                    nested_count, _, nested_bd = _resolve_spf_lookups(
                        nested_map[target], target, nested_map, visited | {target}, issues
                    )
                    lookups += nested_count
                    breakdown.extend([f"{target} -> {entry}" for entry in nested_bd])
            continue

        match = _SPF_TERM_RE.match(term)
        if not match:
            issues.append(_make_issue("high", "UNKNOWN_TERM", f"Unrecognized SPF term: {term!r}"))
            terms.append({"kind": "unknown", "raw": term})
            continue
        qualifier = match.group(1) or "+"
        mech = match.group(2).lower()
        sep = match.group(3) or match.group(5) or ""
        arg = match.group(4) if match.group(3) else (match.group(6) or "")
        entry: dict[str, Any] = {
            "kind": "mechanism",
            "qualifier": qualifier,
            "mechanism": mech,
            "value": arg if sep == ":" else (f"/{arg}" if sep == "/" else ""),
            "owner": owner,
        }
        if mech not in SPF_KNOWN_MECHANISMS:
            issues.append(_make_issue("high", "UNKNOWN_MECHANISM", f"Unknown SPF mechanism '{mech}'"))
            entry["valid"] = False
            terms.append(entry)
            continue

        entry["valid"] = True
        if mech == "ip4":
            if not arg or not _validate_cidr(arg, 4):
                entry["valid"] = False
                issues.append(_make_issue("high", "INVALID_IP4", f"Invalid ip4 CIDR '{arg}'"))
        elif mech == "ip6":
            if not arg or not _validate_cidr(arg, 6):
                entry["valid"] = False
                issues.append(_make_issue("high", "INVALID_IP6", f"Invalid ip6 CIDR '{arg}'"))
        elif mech in SPF_LOOKUP_MECHANISMS:
            lookups += 1
            label = f"{mech}:{arg}" if arg else mech
            breakdown.append(f"{label} (+1)")
            if mech == "ptr":
                issues.append(_make_issue("medium", "DEPRECATED_PTR", "RFC 7208 deprecates the 'ptr' mechanism"))
            if mech == "include":
                target = arg.strip().lower()
                if not target:
                    entry["valid"] = False
                    issues.append(_make_issue("high", "EMPTY_INCLUDE", "Empty include domain in SPF record"))
                elif target in visited:
                    issues.append(_make_issue("critical", "SPF_LOOP", f"Include cycle detected at '{target}'"))
                elif target in nested_map:
                    nested_count, _, nested_bd = _resolve_spf_lookups(
                        nested_map[target], target, nested_map, visited | {target}, issues
                    )
                    lookups += nested_count
                    breakdown.extend([f"{target} -> {sub}" for sub in nested_bd])
        terms.append(entry)
    return lookups, terms, breakdown


def audit_spf(
    record: str,
    domain: str | None = None,
    nested_lookups: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Parse and audit an SPF TXT record offline per RFC 7208."""
    if not isinstance(record, str) or not record.strip():
        raise ValueError("record must be a non-empty string")
    raw = record.strip()
    issues: list[dict[str, str]] = []
    tokens = raw.split()
    owner = (domain or "").strip().lower() or "root"
    if tokens[0].lower() != "v=spf1":
        issues.append(_make_issue("critical", "MISSING_SPF_VERSION", "SPF record must start with 'v=spf1'"))
        return {
            "domain": owner,
            "record": raw,
            "version": None,
            "terms": [],
            "lookup_count": 0,
            "lookup_limit": SPF_LOOKUP_LIMIT,
            "budget_remaining": SPF_LOOKUP_LIMIT,
            "lookup_breakdown": [],
            "all_policy": None,
            "issues": issues,
            "score": _deduct_score(issues),
            "verdict": _verdict_from_issues(issues),
        }

    nested_map = {k.strip().lower(): str(v).strip() for k, v in (nested_lookups or {}).items()}
    visited = {owner} if owner != "root" else set()
    lookup_count, terms, breakdown = _resolve_spf_lookups(raw, owner, nested_map, visited, issues)

    if len(raw) > 450:
        issues.append(_make_issue("medium", "SPF_TOO_LONG", f"SPF record length {len(raw)} exceeds 450-char UDP safety margin"))
    elif len(raw) > 255:
        issues.append(_make_issue("info", "SPF_MULTISTRING", "SPF record exceeds 255 bytes; split into quoted TXT chunks"))

    if lookup_count > SPF_LOOKUP_LIMIT:
        issues.append(
            _make_issue(
                "critical",
                "SPF_LOOKUP_EXCEEDED",
                f"DNS lookup count {lookup_count} exceeds RFC 7208 limit of {SPF_LOOKUP_LIMIT}",
            )
        )
    elif lookup_count >= 8:
        issues.append(
            _make_issue("low", "SPF_LOOKUP_HIGH", f"DNS lookup count {lookup_count}/10 is close to RFC 7208 ceiling")
        )

    all_terms = [t for t in terms if t.get("kind") == "mechanism" and t.get("mechanism") == "all"]
    has_redirect = any(t.get("kind") == "modifier" and t.get("name") == "redirect" for t in terms)
    all_policy: str | None = None
    if len(all_terms) > 1:
        issues.append(_make_issue("high", "MULTIPLE_ALL", "SPF record contains multiple 'all' mechanisms"))
    if all_terms:
        last_all = all_terms[-1]
        all_policy = f"{last_all['qualifier']}all"
        if all_policy == "+all":
            issues.append(_make_issue("critical", "SPF_PASS_ALL", "'+all' allows any host on the internet to spoof this domain"))
        elif all_policy == "?all":
            issues.append(_make_issue("high", "SPF_NEUTRAL_ALL", "'?all' provides no spoofing protection; prefer '-all'"))
        elif all_policy == "~all":
            issues.append(_make_issue("low", "SPF_SOFTFAIL_ALL", "'~all' softfails unauthorized senders; consider '-all' with DMARC"))
    elif not has_redirect:
        issues.append(_make_issue("medium", "MISSING_ALL", "SPF record lacks a terminal 'all' mechanism or 'redirect=' modifier"))

    seen_mechs: set[str] = set()
    for term in terms:
        if term.get("kind") == "mechanism" and term.get("mechanism") != "all":
            sig = f"{term['mechanism']}:{term['value']}"
            if sig in seen_mechs:
                issues.append(_make_issue("low", "DUPLICATE_MECHANISM", f"Duplicate SPF mechanism '{sig}'"))
            seen_mechs.add(sig)

    return {
        "domain": owner,
        "record": raw,
        "version": "spf1",
        "terms": terms,
        "lookup_count": lookup_count,
        "lookup_limit": SPF_LOOKUP_LIMIT,
        "budget_remaining": SPF_LOOKUP_LIMIT - lookup_count,
        "lookup_breakdown": breakdown,
        "all_policy": all_policy,
        "issues": issues,
        "score": _deduct_score(issues),
        "verdict": _verdict_from_issues(issues),
    }


def audit_dkim(
    record: str,
    selector: str | None = None,
    domain: str | None = None,
) -> dict[str, Any]:
    """Validate DKIM1 tag-value syntax, base64 key format, and strength hints."""
    if not isinstance(record, str) or not record.strip():
        raise ValueError("record must be a non-empty string")
    raw = record.strip()
    pairs, duplicates, issues = _parse_tag_value_record(raw)
    tags: dict[str, str] = {}
    for key, val in pairs:
        if key not in DKIM_KNOWN_TAGS:
            issues.append(_make_issue("low", "UNKNOWN_DKIM_TAG", f"Unrecognized DKIM tag '{key}'"))
        tags.setdefault(key, val)

    version = tags.get("v")
    if version is not None and version != "DKIM1":
        issues.append(_make_issue("critical", "INVALID_DKIM_VERSION", f"Expected v=DKIM1, got v={version!r}"))
    elif version is None:
        issues.append(_make_issue("low", "OMITTED_DKIM_VERSION", "Best practice is to include 'v=DKIM1'"))

    key_type = tags.get("k", "rsa").lower()
    if "k" not in tags:
        issues.append(_make_issue("info", "IMPLICIT_KEY_TYPE", "Tag 'k=' omitted; defaults to rsa"))
    if key_type not in ("rsa", "ed25519"):
        issues.append(_make_issue("high", "UNSUPPORTED_KEY_TYPE", f"Unsupported DKIM key type '{key_type}'"))

    flags = [f.strip().lower() for f in tags.get("t", "").split(":") if f.strip()]
    if "y" in flags:
        issues.append(_make_issue("medium", "DKIM_TESTING_MODE", "Flag 't=y' marks this selector as testing mode"))

    hashes = [h.strip().lower() for h in tags.get("h", "").split(":") if h.strip()]
    if "sha1" in hashes:
        issues.append(_make_issue("high", "WEAK_HASH_ALG", "SHA-1 listed in 'h=' tag is deprecated; use sha256"))

    key_info: dict[str, Any] = {"type": key_type, "revoked": False, "decoded_bytes": 0, "estimated_bits": 0}
    if "p" not in tags:
        issues.append(_make_issue("critical", "MISSING_PUBLIC_KEY", "DKIM record is missing required 'p=' tag"))
    else:
        pub_raw = tags["p"]
        if pub_raw == "":
            key_info["revoked"] = True
            issues.append(_make_issue("info", "DKIM_REVOKED", "Empty 'p=' indicates a revoked DKIM selector"))
        else:
            compact = re.sub(r"\s+", "", pub_raw)
            if compact != pub_raw:
                issues.append(_make_issue("low", "KEY_WHITESPACE", "Public key 'p=' contains embedded whitespace"))
            try:
                decoded = base64.b64decode(compact, validate=True)
                key_info["decoded_bytes"] = len(decoded)
                if key_type == "ed25519":
                    key_info["estimated_bits"] = 256 if len(decoded) == 32 else len(decoded) * 8
                    if len(decoded) != 32:
                        issues.append(
                            _make_issue("high", "INVALID_ED25519_KEY", f"Ed25519 public key should be 32 bytes, got {len(decoded)}")
                        )
                else:
                    est = _estimate_rsa_bits(len(decoded))
                    key_info["estimated_bits"] = est
                    if est < 1024:
                        issues.append(_make_issue("critical", "WEAK_RSA_KEY", f"Decoded RSA key appears very short (~{est} bits)"))
                    elif est == 1024:
                        issues.append(_make_issue("high", "DEPRECATED_RSA_1024", "RSA 1024-bit keys are weak; rotate to 2048-bit+"))
            except binascii.Error:
                issues.append(_make_issue("critical", "INVALID_BASE64_KEY", "Public key 'p=' is not valid Base64"))

    return {
        "selector": selector,
        "domain": domain,
        "tags": tags,
        "duplicate_tags": duplicates,
        "flags": flags,
        "key_info": key_info,
        "issues": issues,
        "score": _deduct_score(issues),
        "verdict": _verdict_from_issues(issues),
    }


def _validate_report_uris(raw_val: str, tag_name: str, issues: list[dict[str, str]]) -> list[dict[str, Any]]:
    uris: list[dict[str, Any]] = []
    for item in [u.strip() for u in raw_val.split(",") if u.strip()]:
        match = _URI_MAILTO_RE.match(item)
        if not match:
            issues.append(_make_issue("high", "INVALID_REPORT_URI", f"Invalid {tag_name} URI: {item!r}"))
            uris.append({"raw": item, "valid": False})
            continue
        addr = match.group(1)
        limit = match.group(2)
        valid_email = bool(_EMAIL_RE.match(addr))
        if not valid_email:
            issues.append(_make_issue("high", "INVALID_REPORT_EMAIL", f"Invalid email address in {tag_name}: {addr!r}"))
        uris.append({"raw": item, "email": addr, "size_limit": limit, "valid": valid_email})
    return uris


def audit_dmarc(record: str, domain: str | None = None) -> dict[str, Any]:
    """Audit DMARC1 policy, pct, alignment modes, and reporting URIs."""
    if not isinstance(record, str) or not record.strip():
        raise ValueError("record must be a non-empty string")
    raw = record.strip()
    pairs, duplicates, issues = _parse_tag_value_record(raw)
    if not pairs or pairs[0][0] != "v" or pairs[0][1] != "DMARC1":
        issues.append(_make_issue("critical", "INVALID_DMARC_HEADER", "DMARC record must begin with 'v=DMARC1'"))

    tags: dict[str, str] = {}
    for key, val in pairs:
        if key not in DMARC_KNOWN_TAGS:
            issues.append(_make_issue("low", "UNKNOWN_DMARC_TAG", f"Unrecognized DMARC tag '{key}'"))
        tags.setdefault(key, val)

    policy = tags.get("p", "").lower()
    if policy not in ("none", "quarantine", "reject"):
        issues.append(_make_issue("critical", "INVALID_DMARC_POLICY", "DMARC requires p=none, quarantine, or reject"))
    elif policy == "none":
        issues.append(_make_issue("high", "DMARC_MONITOR_ONLY", "Policy 'p=none' monitors only and does not block spoofing"))
    elif policy == "quarantine":
        issues.append(_make_issue("low", "DMARC_QUARANTINE", "Policy 'p=quarantine' mitigates spoofing; 'p=reject' is strongest"))

    sub_policy = tags.get("sp", policy).lower()
    if "sp" in tags and sub_policy not in ("none", "quarantine", "reject"):
        issues.append(_make_issue("high", "INVALID_SUBDOMAIN_POLICY", f"Invalid sp={tags['sp']!r}"))
    elif sub_policy == "none" and policy in ("quarantine", "reject"):
        issues.append(_make_issue("medium", "WEAK_SUBDOMAIN_POLICY", "Subdomain policy 'sp=none' weakens main domain enforcement"))

    pct = 100
    if "pct" in tags:
        if not tags["pct"].isdigit() or not (0 <= int(tags["pct"]) <= 100):
            issues.append(_make_issue("high", "INVALID_PCT", f"Tag 'pct' must be integer 0..100, got {tags['pct']!r}"))
        else:
            pct = int(tags["pct"])
            if pct < 100:
                issues.append(_make_issue("medium", "PARTIAL_PCT", f"DMARC applies to only pct={pct}% of failing messages"))

    adkim = tags.get("adkim", "r").lower()
    aspf = tags.get("aspf", "r").lower()
    if adkim not in ("r", "s"):
        issues.append(_make_issue("high", "INVALID_ADKIM", f"adkim must be 'r' or 's', got {adkim!r}"))
    if aspf not in ("r", "s"):
        issues.append(_make_issue("high", "INVALID_ASPF", f"aspf must be 'r' or 's', got {aspf!r}"))

    if "ri" in tags and (not tags["ri"].isdigit() or int(tags["ri"]) <= 0):
        issues.append(_make_issue("low", "INVALID_RI", f"Reporting interval 'ri' should be positive seconds, got {tags['ri']!r}"))

    fo_values: list[str] = []
    if "fo" in tags:
        fo_values = [item.strip().lower() for item in tags["fo"].split(":") if item.strip()]
        invalid_fo = [v for v in fo_values if v not in ("0", "1", "d", "s")]
        if invalid_fo:
            issues.append(_make_issue("medium", "INVALID_FO", f"Invalid 'fo' option(s): {', '.join(invalid_fo)}"))

    rua_list = _validate_report_uris(tags["rua"], "rua", issues) if "rua" in tags else []
    ruf_list = _validate_report_uris(tags["ruf"], "ruf", issues) if "ruf" in tags else []
    if not rua_list:
        issues.append(_make_issue("low", "MISSING_RUA", "No aggregate reporting URI ('rua=') configured"))

    return {
        "domain": (domain or "").strip().lower() or None,
        "tags": tags,
        "duplicate_tags": duplicates,
        "policy": policy or None,
        "subdomain_policy": sub_policy or None,
        "pct": pct,
        "alignment": {"adkim": adkim, "aspf": aspf},
        "reporting": {"rua": rua_list, "ruf": ruf_list, "fo": fo_values},
        "issues": issues,
        "score": _deduct_score(issues),
        "verdict": _verdict_from_issues(issues),
    }


def score_domain_posture(
    domain: str = "example.com",
    spf_record: str | None = None,
    dkim_record: str | None = None,
    dmarc_record: str | None = None,
    nested_lookups: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Compute overall email spoofing-protection score across SPF, DKIM, and DMARC."""
    results: dict[str, Any] = {}
    remediation: list[str] = []

    if spf_record:
        results["spf"] = audit_spf(spf_record, domain=domain, nested_lookups=nested_lookups)
        spf_score = results["spf"]["score"]
        for iss in results["spf"]["issues"]:
            if iss["severity"] in ("critical", "high", "medium"):
                remediation.append(f"[SPF/{iss['severity']}] {iss['message']}")
    else:
        results["spf"] = None
        spf_score = 0
        remediation.append("[SPF/critical] Publish an SPF TXT record ending with '-all'")

    if dkim_record:
        results["dkim"] = audit_dkim(dkim_record, domain=domain)
        dkim_score = results["dkim"]["score"]
        for iss in results["dkim"]["issues"]:
            if iss["severity"] in ("critical", "high", "medium"):
                remediation.append(f"[DKIM/{iss['severity']}] {iss['message']}")
    else:
        results["dkim"] = None
        dkim_score = 0
        remediation.append("[DKIM/high] Publish a 2048-bit RSA or Ed25519 DKIM public key record")

    if dmarc_record:
        results["dmarc"] = audit_dmarc(dmarc_record, domain=domain)
        dmarc_score = results["dmarc"]["score"]
        for iss in results["dmarc"]["issues"]:
            if iss["severity"] in ("critical", "high", "medium"):
                remediation.append(f"[DMARC/{iss['severity']}] {iss['message']}")
    else:
        results["dmarc"] = None
        dmarc_score = 0
        remediation.append("[DMARC/critical] Publish a DMARC record with rua reporting and migrate to p=reject")

    overall = round(spf_score * 0.30 + dkim_score * 0.30 + dmarc_score * 0.40)
    if overall >= 90:
        grade, risk = "A", "low"
    elif overall >= 75:
        grade, risk = "B", "low"
    elif overall >= 60:
        grade, risk = "C", "medium"
    elif overall >= 40:
        grade, risk = "D", "high"
    else:
        grade, risk = "F", "critical"

    return {
        "domain": domain,
        "overall_score": overall,
        "grade": grade,
        "spoofing_risk": risk,
        "component_scores": {"spf": spf_score, "dkim": dkim_score, "dmarc": dmarc_score},
        "audits": results,
        "remediation": remediation,
    }


def generate_hardened_records(
    domain: str,
    include_domains: list[str] | None = None,
    ip4_ranges: list[str] | None = None,
    ip6_ranges: list[str] | None = None,
    selector: str = "s1",
    rua_email: str | None = None,
    ruf_email: str | None = None,
    policy: str = "reject",
    strict_alignment: bool = True,
    allow_subdomains: bool = False,
) -> dict[str, Any]:
    """Generate hardened SPF, DMARC, and DKIM TXT record templates."""
    dom = (domain or "").strip().lower()
    if not _DOMAIN_RE.match(dom):
        raise ValueError(f"Invalid domain name: {domain!r}")
    if policy not in ("none", "quarantine", "reject"):
        raise ValueError("policy must be 'none', 'quarantine', or 'reject'")
    if not _SELECTOR_RE.match(selector):
        raise ValueError(f"Invalid DKIM selector: {selector!r}")

    spf_parts = ["v=spf1"]
    warnings: list[str] = []
    lookup_estimate = 0

    for inc in include_domains or []:
        inc_dom = inc.strip().lower()
        if not _DOMAIN_RE.match(inc_dom):
            raise ValueError(f"Invalid include domain: {inc!r}")
        spf_parts.append(f"include:{inc_dom}")
        lookup_estimate += 1

    for cidr in ip4_ranges or []:
        clean = cidr.strip()
        if not _validate_cidr(clean, 4):
            raise ValueError(f"Invalid IPv4 CIDR/address: {cidr!r}")
        spf_parts.append(f"ip4:{clean}")

    for cidr in ip6_ranges or []:
        clean = cidr.strip()
        if not _validate_cidr(clean, 6):
            raise ValueError(f"Invalid IPv6 CIDR/address: {cidr!r}")
        spf_parts.append(f"ip6:{clean}")

    spf_parts.append("-all")
    spf_value = " ".join(spf_parts)
    if lookup_estimate > SPF_LOOKUP_LIMIT:
        warnings.append(f"Include count {lookup_estimate} already exceeds RFC 7208 10-lookup limit")

    align = "s" if strict_alignment else "r"
    sp_val = "none" if allow_subdomains else policy
    dmarc_parts = ["v=DMARC1", f"p={policy}", f"sp={sp_val}", f"adkim={align}", f"aspf={align}", "pct=100"]

    rua_addr = (rua_email or f"dmarc-rua@{dom}").strip()
    if not _EMAIL_RE.match(rua_addr):
        raise ValueError(f"Invalid rua_email: {rua_addr!r}")
    dmarc_parts.append(f"rua=mailto:{rua_addr}")

    if ruf_email:
        ruf_addr = ruf_email.strip()
        if not _EMAIL_RE.match(ruf_addr):
            raise ValueError(f"Invalid ruf_email: {ruf_addr!r}")
        dmarc_parts.append(f"ruf=mailto:{ruf_addr}")
        dmarc_parts.append("fo=1")
    dmarc_value = "; ".join(dmarc_parts)

    return {
        "domain": dom,
        "records": [
            {"type": "TXT", "host": dom, "purpose": "SPF", "value": spf_value},
            {"type": "TXT", "host": f"_dmarc.{dom}", "purpose": "DMARC", "value": dmarc_value},
            {
                "type": "TXT",
                "host": f"{selector}._domainkey.{dom}",
                "purpose": "DKIM_TEMPLATE",
                "value": "v=DKIM1; k=rsa; p=<REPLACE_WITH_2048_BIT_PUBLIC_KEY_BASE64>",
            },
        ],
        "spf_direct_lookups": lookup_estimate,
        "warnings": warnings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_spf":
            res = audit_spf(args["record"], args.get("domain"), args.get("nested_lookups"))
        elif tool_name == "audit_dkim":
            res = audit_dkim(args["record"], args.get("selector"), args.get("domain"))
        elif tool_name == "audit_dmarc":
            res = audit_dmarc(args["record"], args.get("domain"))
        elif tool_name == "score_domain_posture":
            res = score_domain_posture(
                domain=str(args.get("domain", "example.com")),
                spf_record=args.get("spf_record"),
                dkim_record=args.get("dkim_record"),
                dmarc_record=args.get("dmarc_record"),
                nested_lookups=args.get("nested_lookups"),
            )
        elif tool_name == "generate_hardened_records":
            res = generate_hardened_records(
                domain=args["domain"],
                include_domains=args.get("include_domains"),
                ip4_ranges=args.get("ip4_ranges"),
                ip6_ranges=args.get("ip6_ranges"),
                selector=str(args.get("selector", "s1")),
                rua_email=args.get("rua_email"),
                ruf_email=args.get("ruf_email"),
                policy=str(args.get("policy", "reject")),
                strict_alignment=bool(args.get("strict_alignment", True)),
                allow_subdomains=bool(args.get("allow_subdomains", False)),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline email auth DNS record auditor")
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
