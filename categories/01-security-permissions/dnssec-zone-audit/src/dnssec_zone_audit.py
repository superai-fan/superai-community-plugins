"""Pure-stdlib offline RFC 4034/4035 DNS zonefile and DNSSEC record linter."""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-dnssec-zone-audit"

_SUPPORTED_TYPES = frozenset({"SOA", "NS", "A", "AAAA", "CNAME", "MX", "TXT", "CAA", "DNSKEY", "DS", "RRSIG", "PTR", "SRV"})
_DEPRECATED_DNSSEC_ALGS = {
    1: "RSAMD5",
    3: "DSA",
    5: "RSASHA1",
    6: "DSA-NSEC3-SHA1",
    7: "RSASHA1-NSEC3-SHA1",
}
_MODERN_DNSSEC_ALGS = {8: "RSASHA256", 10: "RSASHA512", 13: "ECDSAP256SHA256", 14: "ECDSAP384SHA384", 15: "ED25519", 16: "ED448"}
_DS_DIGEST_NAMES = {1: "SHA-1", 2: "SHA-256", 4: "SHA-384"}
_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}
_SERIAL_RE = re.compile(r"^\d{10}$")
_TTL_UNIT = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_zonefile",
        "description": "Parse a BIND-style DNS zonefile text into normalized record objects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "zone_text": {"type": "string"},
                "default_origin": {"type": "string"},
            },
            "required": ["zone_text"],
        },
    },
    {
        "name": "audit_zone_records",
        "description": "Audit DNS records for SOA timers, TTL bounds, NS redundancy, MX, CAA, and CNAME hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "origin": {"type": "string"},
            },
            "required": ["records"],
        },
    },
    {
        "name": "audit_dnssec_records",
        "description": "Audit DNSKEY and DS record algorithms, flags, and digest types.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dnskeys": {"type": "array", "items": {"type": "object"}},
                "ds_records": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
    {
        "name": "check_rrsig_expiry",
        "description": "Check RRSIG inception and expiration timestamps against a reference UTC time.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rrsigs": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "warn_days": {"type": "integer"},
            },
            "required": ["rrsigs"],
        },
    },
    {
        "name": "score_zone_health",
        "description": "Parse and run full zone, DNSSEC, and RRSIG audit over a zonefile string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "zone_text": {"type": "string"},
                "default_origin": {"type": "string"},
                "as_of": {"type": "string"},
            },
            "required": ["zone_text"],
        },
    },
]


def _parse_ttl(tok: str) -> int | None:
    s = tok.strip().lower()
    if s.isdigit():
        return int(s)
    m = re.fullmatch(r"(\d+)([smhdw])", s)
    if m:
        return int(m.group(1)) * _TTL_UNIT[m.group(2)]
    return None


def _strip_comment(line: str) -> str:
    in_quotes = False
    for i, ch in enumerate(line):
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == ";" and not in_quotes:
            return line[:i]
    return line


def _join_multiline(text: str) -> list[str]:
    out: list[str] = []
    buf = ""
    depth = 0
    for raw in text.splitlines():
        line = _strip_comment(raw).strip()
        if not line:
            continue
        if depth > 0:
            buf += " " + line
        else:
            buf = line
        depth += line.count("(") - line.count(")")
        if depth <= 0:
            out.append(buf.replace("(", " ").replace(")", " ").strip())
            buf = ""
            depth = 0
    if buf:
        out.append(buf.replace("(", " ").replace(")", " ").strip())
    return out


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
        "health_score": max(0, 100 - penalty),
        "severity_counts": counts,
        "findings_count": len(findings),
        "verdict": verdict,
        "findings": findings,
    }


def parse_zonefile(zone_text: str, default_origin: str = "example.com.") -> dict[str, Any]:
    """Parse BIND-style DNS zonefile text into normalized record entries."""
    if not isinstance(zone_text, str):
        raise ValueError("zone_text must be a string")
    origin = default_origin if default_origin.endswith(".") else default_origin + "."
    default_ttl = 3600
    last_owner = "@"
    records: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for line in _join_multiline(zone_text):
        tokens = line.split()
        if not tokens:
            continue
        head = tokens[0]
        if head.upper() == "$TTL" and len(tokens) >= 2:
            parsed = _parse_ttl(tokens[1])
            if parsed is not None:
                default_ttl = parsed
            continue
        if head.upper() == "$ORIGIN" and len(tokens) >= 2:
            origin = tokens[1] if tokens[1].endswith(".") else tokens[1] + "."
            continue

        idx = 0
        owner = last_owner
        if head.upper() not in _SUPPORTED_TYPES and head.upper() != "IN" and _parse_ttl(head) is None:
            owner = head
            last_owner = owner
            idx = 1

        ttl = default_ttl
        rclass = "IN"
        while idx < len(tokens):
            tok = tokens[idx]
            ttl_val = _parse_ttl(tok)
            if ttl_val is not None and tok.upper() not in _SUPPORTED_TYPES:
                ttl = ttl_val
                idx += 1
                continue
            if tok.upper() in ("IN", "CH", "HS"):
                rclass = tok.upper()
                idx += 1
                continue
            break

        if idx >= len(tokens):
            errors.append({"line": line, "reason": "missing_record_type"})
            continue
        rtype = tokens[idx].upper()
        rdata = " ".join(tokens[idx + 1:]).strip()
        if rtype not in _SUPPORTED_TYPES:
            errors.append({"line": line, "reason": f"unsupported_type:{rtype}"})
            continue
        records.append({
            "owner": owner,
            "ttl": ttl,
            "class": rclass,
            "type": rtype,
            "rdata": rdata,
        })

    return {
        "origin": origin,
        "default_ttl": default_ttl,
        "record_count": len(records),
        "records": records,
        "parse_errors": errors,
    }


def _parse_dnssec_ts(raw: str) -> _dt.datetime:
    s = str(raw).strip()
    if re.fullmatch(r"\d{14}", s):
        return _dt.datetime.strptime(s, "%Y%m%d%H%M%S").replace(tzinfo=_dt.timezone.utc)
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = _dt.datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_dt.timezone.utc)
    return dt.astimezone(_dt.timezone.utc)


def audit_zone_records(records: list[dict[str, Any]], origin: str = "example.com.") -> dict[str, Any]:
    """Audit zone records for SOA, TTL, NS, MX, CAA, and CNAME hygiene."""
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    findings: list[dict[str, str]] = []
    ns_count = 0
    has_soa = False
    has_caa = False
    has_mx = False
    owner_types: dict[str, set[str]] = {}
    all_owners: set[str] = set()
    cnames: list[tuple[str, str]] = []

    for rec in records:
        if not isinstance(rec, dict):
            continue
        owner = str(rec.get("owner", "@")).strip()
        rtype = str(rec.get("type", "")).upper()
        ttl = int(rec.get("ttl", 0))
        rdata = str(rec.get("rdata", "")).strip()
        all_owners.add(owner.rstrip("."))
        owner_types.setdefault(owner, set()).add(rtype)

        if ttl < 60:
            findings.append({"rule_id": "DNS-TTL-LOW", "severity": "low", "target": f"{owner} {rtype}", "message": f"TTL ({ttl}s) is very low (< 60s), increasing resolver load."})
        elif ttl > 604800:
            findings.append({"rule_id": "DNS-TTL-HIGH", "severity": "low", "target": f"{owner} {rtype}", "message": f"TTL ({ttl}s) exceeds 7 days (604800s), slowing failover."})

        if rtype == "SOA":
            has_soa = True
            parts = rdata.split()
            if len(parts) >= 7:
                serial = parts[2]
                if not _SERIAL_RE.match(serial):
                    findings.append({"rule_id": "SOA-SERIAL-FORMAT", "severity": "low", "target": owner, "message": f"SOA serial '{serial}' does not follow YYYYMMDDnn convention."})
                try:
                    refresh, retry, expire = int(parts[3]), int(parts[4]), int(parts[5])
                    if retry >= refresh:
                        findings.append({"rule_id": "SOA-RETRY-RATIO", "severity": "medium", "target": owner, "message": f"SOA retry ({retry}) should be less than refresh ({refresh})."})
                    if expire < refresh + retry:
                        findings.append({"rule_id": "SOA-EXPIRE-LOW", "severity": "medium", "target": owner, "message": f"SOA expire ({expire}) is too low relative to refresh/retry."})
                except ValueError:
                    findings.append({"rule_id": "SOA-INVALID-TIMERS", "severity": "high", "target": owner, "message": "SOA timer fields must be integers."})
        elif rtype == "NS":
            ns_count += 1
        elif rtype == "CAA":
            has_caa = True
        elif rtype == "MX":
            has_mx = True
            parts = rdata.split()
            if len(parts) < 2 or not parts[0].isdigit():
                findings.append({"rule_id": "MX-INVALID-FORMAT", "severity": "high", "target": owner, "message": f"Invalid MX record '{rdata}'; expected '<priority> <host>'."})
        elif rtype == "CNAME":
            cnames.append((owner, rdata.rstrip(".")))
            if owner in ("@", origin.rstrip("."), origin):
                findings.append({"rule_id": "CNAME-AT-APEX", "severity": "critical", "target": owner, "message": "CNAME record at zone apex violates RFC 1034."})

    for owner, types in owner_types.items():
        if "CNAME" in types and len(types) > 1:
            findings.append({"rule_id": "CNAME-COEXISTENCE", "severity": "critical", "target": owner, "message": f"CNAME at '{owner}' coexists with other record types ({sorted(types)})."})

    for owner, target in cnames:
        if "." not in target and target not in all_owners:
            findings.append({"rule_id": "CNAME-DANGLING-LOCAL", "severity": "high", "target": owner, "message": f"CNAME '{owner}' points to missing in-zone label '{target}'."})

    if not has_soa:
        findings.append({"rule_id": "ZONE-MISSING-SOA", "severity": "high", "target": origin, "message": "Zone is missing an SOA record."})
    if ns_count < 2:
        findings.append({"rule_id": "ZONE-LOW-NS", "severity": "high", "target": origin, "message": f"Zone has only {ns_count} NS record(s); recommend >= 2 redundant nameservers."})
    if not has_caa:
        findings.append({"rule_id": "ZONE-MISSING-CAA", "severity": "medium", "target": origin, "message": "Zone omits CAA record restricting allowed certificate authorities."})
    if not has_mx:
        findings.append({"rule_id": "ZONE-NO-MX", "severity": "low", "target": origin, "message": "Zone has no MX record (add null MX if no mail is accepted)."})

    res = _score(findings)
    res["ns_count"] = ns_count
    res["has_caa"] = has_caa
    res["has_soa"] = has_soa
    return res


def audit_dnssec_records(
    dnskeys: list[dict[str, Any]] | None = None,
    ds_records: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Audit DNSKEY and DS record algorithm and digest strength."""
    keys = dnskeys or []
    ds_list = ds_records or []
    findings: list[dict[str, str]] = []

    if not keys and not ds_list:
        findings.append({"rule_id": "DNSSEC-UNSIGNED", "severity": "high", "target": "zone", "message": "Zone has no DNSKEY or DS records (unsigned zone)."})
        return _score(findings)

    has_ksk = False
    for idx, k in enumerate(keys):
        if not isinstance(k, dict):
            continue
        flags = int(k.get("flags", 256))
        alg = int(k.get("algorithm", 0))
        proto = int(k.get("protocol", 3))
        label = f"DNSKEY[{idx}]"
        if flags & 1:
            has_ksk = True
        if proto != 3:
            findings.append({"rule_id": "DNSKEY-BAD-PROTOCOL", "severity": "high", "target": label, "message": f"DNSKEY protocol must be 3 (found {proto})."})
        if alg in _DEPRECATED_DNSSEC_ALGS:
            findings.append({"rule_id": "DNSKEY-WEAK-ALG", "severity": "critical", "target": label, "message": f"Deprecated DNSSEC algorithm {alg} ({_DEPRECATED_DNSSEC_ALGS[alg]})."})
        elif alg not in _MODERN_DNSSEC_ALGS:
            findings.append({"rule_id": "DNSKEY-UNKNOWN-ALG", "severity": "medium", "target": label, "message": f"Unrecognized DNSKEY algorithm {alg}."})

    if keys and not has_ksk:
        findings.append({"rule_id": "DNSKEY-NO-KSK", "severity": "medium", "target": "dnskeys", "message": "No KSK (flags=257 / SEP bit) found in DNSKEY set."})

    for idx, ds in enumerate(ds_list):
        if not isinstance(ds, dict):
            continue
        alg = int(ds.get("algorithm", 0))
        dtype = int(ds.get("digest_type", 0))
        label = f"DS[{idx}]"
        if alg in _DEPRECATED_DNSSEC_ALGS:
            findings.append({"rule_id": "DS-WEAK-ALG", "severity": "critical", "target": label, "message": f"DS references deprecated algorithm {alg} ({_DEPRECATED_DNSSEC_ALGS[alg]})."})
        if dtype == 1:
            findings.append({"rule_id": "DS-SHA1-DIGEST", "severity": "high", "target": label, "message": "DS uses weak SHA-1 digest (type 1); migrate to SHA-256 (type 2)."})
        elif dtype not in _DS_DIGEST_NAMES:
            findings.append({"rule_id": "DS-UNKNOWN-DIGEST", "severity": "medium", "target": label, "message": f"Unrecognized DS digest type {dtype}."})

    return _score(findings)


def check_rrsig_expiry(
    rrsigs: list[dict[str, Any]],
    as_of: str | None = None,
    warn_days: int = 7,
) -> dict[str, Any]:
    """Check RRSIG inception/expiration windows against a UTC reference time."""
    if not isinstance(rrsigs, list) or not rrsigs:
        raise ValueError("rrsigs must be a non-empty list")
    now = _parse_dnssec_ts(as_of) if as_of else _dt.datetime.now(tz=_dt.timezone.utc)
    findings: list[dict[str, str]] = []
    details: list[dict[str, Any]] = []

    for idx, sig in enumerate(rrsigs):
        if not isinstance(sig, dict):
            continue
        label = str(sig.get("type_covered", f"RRSIG[{idx}]"))
        alg = int(sig.get("algorithm", 13))
        inc = _parse_dnssec_ts(str(sig["inception"]))
        exp = _parse_dnssec_ts(str(sig["expiration"]))
        days_left = (exp - now).days

        if alg in _DEPRECATED_DNSSEC_ALGS:
            findings.append({"rule_id": "RRSIG-WEAK-ALG", "severity": "critical", "target": label, "message": f"RRSIG for {label} uses deprecated algorithm {alg}."})
        if now < inc:
            findings.append({"rule_id": "RRSIG-NOT-YET-VALID", "severity": "high", "target": label, "message": f"RRSIG for {label} not valid until {inc.isoformat()}."})
            status = "not_yet_valid"
        elif now > exp:
            findings.append({"rule_id": "RRSIG-EXPIRED", "severity": "critical", "target": label, "message": f"RRSIG for {label} expired on {exp.isoformat()}."})
            status = "expired"
        elif days_left <= warn_days:
            findings.append({"rule_id": "RRSIG-EXPIRING-SOON", "severity": "high", "target": label, "message": f"RRSIG for {label} expires in {days_left} day(s)."})
            status = "expiring_soon"
        else:
            status = "valid"
        details.append({"type_covered": label, "days_remaining": days_left, "status": status})

    res = _score(findings)
    res["details"] = details
    return res


def score_zone_health(
    zone_text: str,
    default_origin: str = "example.com.",
    as_of: str | None = None,
) -> dict[str, Any]:
    """Parse zonefile and run combined zone, DNSSEC, and RRSIG audits."""
    parsed = parse_zonefile(zone_text, default_origin=default_origin)
    zone_audit = audit_zone_records(parsed["records"], origin=parsed["origin"])

    dnskeys: list[dict[str, Any]] = []
    ds_records: list[dict[str, Any]] = []
    rrsigs: list[dict[str, Any]] = []
    for rec in parsed["records"]:
        parts = rec["rdata"].split()
        if rec["type"] == "DNSKEY" and len(parts) >= 3:
            dnskeys.append({"flags": int(parts[0]), "protocol": int(parts[1]), "algorithm": int(parts[2])})
        elif rec["type"] == "DS" and len(parts) >= 3:
            ds_records.append({"key_tag": int(parts[0]), "algorithm": int(parts[1]), "digest_type": int(parts[2])})
        elif rec["type"] == "RRSIG" and len(parts) >= 6:
            rrsigs.append({"type_covered": parts[0], "algorithm": int(parts[1]), "expiration": parts[4], "inception": parts[5]})

    sec_audit = audit_dnssec_records(dnskeys, ds_records)
    sig_audit = check_rrsig_expiry(rrsigs, as_of=as_of) if rrsigs else None
    all_findings = list(zone_audit["findings"]) + list(sec_audit["findings"]) + (sig_audit["findings"] if sig_audit else [])
    overall = _score(all_findings)
    overall["origin"] = parsed["origin"]
    overall["record_count"] = parsed["record_count"]
    overall["zone_audit"] = zone_audit
    overall["dnssec_audit"] = sec_audit
    overall["rrsig_audit"] = sig_audit
    return overall


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_zonefile":
            result = parse_zonefile(args["zone_text"], default_origin=str(args.get("default_origin", "example.com.")))
        elif tool_name == "audit_zone_records":
            result = audit_zone_records(args["records"], origin=str(args.get("origin", "example.com.")))
        elif tool_name == "audit_dnssec_records":
            result = audit_dnssec_records(dnskeys=args.get("dnskeys"), ds_records=args.get("ds_records"))
        elif tool_name == "check_rrsig_expiry":
            result = check_rrsig_expiry(args["rrsigs"], as_of=args.get("as_of"), warn_days=int(args.get("warn_days", 7)))
        elif tool_name == "score_zone_health":
            result = score_zone_health(args["zone_text"], default_origin=str(args.get("default_origin", "example.com.")), as_of=args.get("as_of"))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="DNS zonefile & DNSSEC auditor")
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
