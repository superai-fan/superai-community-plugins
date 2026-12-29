"""Declarative TLS certificate expiry, strength, and SAN coverage auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from typing import Any

PLUGIN_ID = "superai-remote-cert-watch"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_cert_inventory",
        "description": "Audit TLS certificate metadata for expiry, weak parameters, auto-renew, and chain health.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "certs": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string"},
                "warn_days": {"type": "integer"},
                "crit_days": {"type": "integer"},
            },
            "required": ["certs"],
        },
    },
    {
        "name": "build_renewal_calendar",
        "description": "Build a monthly renewal calendar and flag multi-certificate expiry cliffs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "certs": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string"},
                "lead_time_days": {"type": "integer"},
                "cliff_window_days": {"type": "integer"},
                "cliff_threshold": {"type": "integer"},
            },
            "required": ["certs"],
        },
    },
    {
        "name": "check_san_coverage",
        "description": "Verify required hostnames against declared SANs and single-label wildcards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "certs": {"type": "array", "items": {"type": "object"}},
                "hostnames": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["certs", "hostnames"],
        },
    },
    {
        "name": "render_expiry_report",
        "description": "Generate a Markdown certificate expiry and renewal plan report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "certs": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string"},
            },
            "required": ["certs"],
        },
    },
]


def _parse_date(raw: Any, name: str) -> dt.date:
    text = str(raw or "").strip()
    if "T" in text:
        text = text.split("T", 1)[0]
    try:
        return dt.date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date for {name}: {raw}") from exc


def _host_matches_pattern(hostname: str, pattern: str) -> bool:
    host = hostname.strip().lower().rstrip(".")
    pat = pattern.strip().lower().rstrip(".")
    if host == pat:
        return True
    if pat.startswith("*."):
        suffix = pat[2:]
        if host.endswith("." + suffix):
            prefix = host[: -(len(suffix) + 1)]
            return "." not in prefix and len(prefix) > 0
    return False


def audit_cert_inventory(
    certs: list[dict[str, Any]],
    reference_date: str | None = None,
    warn_days: int = 30,
    crit_days: int = 14,
) -> dict[str, Any]:
    """Audit certificate metadata without touching any network sockets or local files."""
    if not isinstance(certs, list):
        raise ValueError("certs must be a list")
    if warn_days < crit_days or crit_days < 0:
        raise ValueError("Require 0 <= crit_days <= warn_days")

    ref_date = _parse_date(reference_date, "reference_date") if reference_date else dt.date(2026, 12, 26)
    findings: list[dict[str, str]] = []
    summaries: list[dict[str, Any]] = []

    for idx, cert in enumerate(certs):
        if not isinstance(cert, dict):
            raise ValueError(f"certs[{idx}] must be an object")
        cid = str(cert.get("id") or f"cert-{idx + 1}").strip()
        domain = str(cert.get("domain") or "").strip().lower()
        sans = [str(s).strip().lower() for s in (cert.get("sans") or [domain]) if str(s).strip()]
        not_after = _parse_date(cert.get("not_after"), f"certs[{idx}].not_after")
        days_left = (not_after - ref_date).days
        algo = str(cert.get("key_algo") or "ec").strip().lower()
        bits = int(cert.get("key_bits", 256 if algo in {"ec", "ecdsa"} else 2048))
        sig_algo = str(cert.get("sig_algo") or "sha256").strip().lower()
        auto_renew = bool(cert.get("auto_renew", False))
        chain_ok = bool(cert.get("chain_complete", True))

        if days_left < 0:
            findings.append({"cert_id": cid, "code": "CRT-001", "severity": "critical", "message": f"Expired {-days_left} day(s) ago."})
        elif days_left <= crit_days:
            findings.append({"cert_id": cid, "code": "CRT-002", "severity": "critical", "message": f"Expires in {days_left} day(s) (<= {crit_days})."})
        elif days_left <= warn_days:
            findings.append({"cert_id": cid, "code": "CRT-003", "severity": "warning", "message": f"Expires in {days_left} day(s) (<= {warn_days})."})

        if algo == "rsa" and bits < 2048:
            findings.append({"cert_id": cid, "code": "CRT-004", "severity": "critical", "message": f"Weak RSA size {bits} bits (< 2048)."})
        elif algo in {"ec", "ecdsa"} and bits < 256:
            findings.append({"cert_id": cid, "code": "CRT-005", "severity": "critical", "message": f"Weak EC size {bits} bits (< 256)."})

        if "sha1" in sig_algo or "md5" in sig_algo:
            findings.append({"cert_id": cid, "code": "CRT-006", "severity": "critical", "message": f"Deprecated signature hash '{sig_algo}'."})
        if not auto_renew:
            findings.append({"cert_id": cid, "code": "CRT-007", "severity": "warning", "message": "auto_renew disabled."})
        if not chain_ok:
            findings.append({"cert_id": cid, "code": "CRT-008", "severity": "high", "message": "Certificate chain marked incomplete."})
        if domain and not any(_host_matches_pattern(domain, pat) for pat in sans):
            findings.append({"cert_id": cid, "code": "CRT-009", "severity": "high", "message": f"Primary domain '{domain}' missing from SAN list."})

        summaries.append({
            "id": cid,
            "domain": domain,
            "not_after": not_after.isoformat(),
            "days_remaining": days_left,
            "auto_renew": auto_renew,
        })

    crit = sum(1 for f in findings if f["severity"] == "critical")
    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if crit > 0 else ("warn" if high > 0 or warn > 0 else "pass")
    return {
        "plugin_id": PLUGIN_ID,
        "reference_date": ref_date.isoformat(),
        "cert_count": len(certs),
        "status": status,
        "critical_count": crit,
        "high_count": high,
        "warning_count": warn,
        "summaries": summaries,
        "findings": findings,
    }


def build_renewal_calendar(
    certs: list[dict[str, Any]],
    reference_date: str | None = None,
    lead_time_days: int = 21,
    cliff_window_days: int = 7,
    cliff_threshold: int = 2,
) -> dict[str, Any]:
    """Group certificate renewals by month and detect concentrated expiry cliffs."""
    if not isinstance(certs, list):
        raise ValueError("certs must be a list")
    if lead_time_days < 1 or cliff_window_days < 1 or cliff_threshold < 2:
        raise ValueError("Invalid calendar threshold parameters")

    ref_date = _parse_date(reference_date, "reference_date") if reference_date else dt.date(2026, 12, 26)
    items: list[tuple[dt.date, str, str]] = []
    by_month: dict[str, list[dict[str, Any]]] = {}

    for idx, cert in enumerate(certs):
        cid = str(cert.get("id") or f"cert-{idx + 1}")
        domain = str(cert.get("domain") or cid)
        exp = _parse_date(cert.get("not_after"), f"certs[{idx}].not_after")
        renew_on = max(ref_date, exp - dt.timedelta(days=lead_time_days))
        month_key = renew_on.strftime("%Y-%m")
        items.append((exp, cid, domain))
        by_month.setdefault(month_key, []).append({
            "cert_id": cid,
            "domain": domain,
            "not_after": exp.isoformat(),
            "recommended_renew_date": renew_on.isoformat(),
            "days_until_expiry": (exp - ref_date).days,
        })

    items.sort(key=lambda t: t[0])
    cliffs: list[dict[str, Any]] = []
    for i in range(len(items)):
        window_group = [items[i]]
        for j in range(i + 1, len(items)):
            if (items[j][0] - items[i][0]).days <= cliff_window_days:
                window_group.append(items[j])
        if len(window_group) >= cliff_threshold:
            ids = [x[1] for x in window_group]
            if not any(set(ids).issubset(set(c["cert_ids"])) for c in cliffs):
                cliffs.append({
                    "window_start": items[i][0].isoformat(),
                    "window_end": window_group[-1][0].isoformat(),
                    "cert_count": len(window_group),
                    "cert_ids": ids,
                })

    return {
        "plugin_id": PLUGIN_ID,
        "reference_date": ref_date.isoformat(),
        "months": dict(sorted(by_month.items())),
        "expiry_cliffs": cliffs,
        "cliff_count": len(cliffs),
    }


def check_san_coverage(certs: list[dict[str, Any]], hostnames: list[str]) -> dict[str, Any]:
    """Check whether required hostnames are covered by certificate SAN lists."""
    if not isinstance(certs, list) or not isinstance(hostnames, list):
        raise ValueError("certs and hostnames must be lists")
    covered: dict[str, list[str]] = {}
    uncovered: list[str] = []

    for raw_host in hostnames:
        host = str(raw_host).strip().lower()
        if not host:
            continue
        matches: list[str] = []
        for idx, cert in enumerate(certs):
            cid = str(cert.get("id") or f"cert-{idx + 1}")
            sans = [str(s).strip().lower() for s in (cert.get("sans") or [cert.get("domain", "")]) if str(s).strip()]
            if any(_host_matches_pattern(host, pat) for pat in sans):
                matches.append(cid)
        if matches:
            covered[host] = matches
        else:
            uncovered.append(host)

    return {
        "plugin_id": PLUGIN_ID,
        "hostname_count": len(covered) + len(uncovered),
        "all_covered": len(uncovered) == 0,
        "covered": covered,
        "uncovered": uncovered,
    }


def render_expiry_report(certs: list[dict[str, Any]], reference_date: str | None = None) -> dict[str, Any]:
    """Compile a Markdown expiry and renewal summary report."""
    audit = audit_cert_inventory(certs, reference_date=reference_date)
    cal = build_renewal_calendar(certs, reference_date=reference_date)
    lines = [
        f"# TLS Certificate Expiry Report ({audit['reference_date']})",
        f"- **Status**: `{audit['status']}` (critical: {audit['critical_count']}, high: {audit['high_count']}, warning: {audit['warning_count']})",
        f"- **Expiry cliffs**: `{cal['cliff_count']}`",
        "",
        "| Cert ID | Domain | Not After | Days Left | Auto-Renew |",
        "| --- | --- | --- | ---: | :---: |",
    ]
    for s in sorted(audit["summaries"], key=lambda x: x["days_remaining"]):
        lines.append(
            f"| {s['id']} | {s['domain']} | {s['not_after']} | {s['days_remaining']} | {'yes' if s['auto_renew'] else 'no'} |"
        )
    return {
        "plugin_id": PLUGIN_ID,
        "status": audit["status"],
        "markdown_report": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for remote-cert-watch."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_cert_inventory":
        return audit_cert_inventory(**args)
    if name == "build_renewal_calendar":
        return build_renewal_calendar(**args)
    if name == "check_san_coverage":
        return check_san_coverage(**args)
    if name == "render_expiry_report":
        return render_expiry_report(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="TLS certificate expiry and renewal calendar tool.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
