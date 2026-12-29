#!/usr/bin/env python3
"""WSL2 DNS, Proxy & MTU Config Diagnostics (pure Python 3.12 stdlib).

Offline auditor for declarative WSL2 resolv.conf, proxy env mappings, and
interface MTU overhead with clean LF template rendering.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-net-diag-plan"

LINK_OVERHEAD_BYTES: dict[str, int] = {
    "ethernet": 0,
    "pppoe": 8,
    "vxlan": 50,
    "vpn_tunnel": 80,
    "ipsec_nat_t": 96,
}
BASE_ETHERNET_MTU = 1500
MIN_SAFE_MTU = 1280
MAX_STANDARD_MTU = 9000
VALID_SCHEMES = tuple(f"{scheme}://" for scheme in ("http", "https", "socks5", "socks5h"))

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_resolv_conf",
        "description": (
            "Parse and audit resolv.conf text for CRLF endings, invalid or "
            "duplicate nameservers, missing nameservers, and option hygiene."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "generate_resolv_conf": {"type": "boolean", "default": False},
            },
            "required": ["content"],
        },
    },
    {
        "name": "audit_proxy_config",
        "description": (
            "Audit HTTP_PROXY, HTTPS_PROXY, ALL_PROXY, and NO_PROXY mappings "
            "for casing drift, invalid schemes, and missing localhost bypass."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "env": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                },
            },
            "required": ["env"],
        },
    },
    {
        "name": "recommend_mtu",
        "description": (
            "Compute recommended MTU for a WSL2 link encapsulation type and "
            "detect fragmentation risks against a configured MTU."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "link_type": {
                    "type": "string",
                    "enum": ["ethernet", "pppoe", "vxlan", "vpn_tunnel", "ipsec_nat_t"],
                    "default": "vpn_tunnel",
                },
                "base_mtu": {"type": "integer", "default": BASE_ETHERNET_MTU},
                "configured_mtu": {"type": "integer", "default": BASE_ETHERNET_MTU},
            },
        },
    },
    {
        "name": "render_network_templates",
        "description": (
            "Generate clean LF wsl.conf [network] and resolv.conf templates "
            "from validated nameservers and search domains."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "nameservers": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "search_domains": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": [],
                },
                "generate_resolv_conf": {"type": "boolean", "default": False},
                "hostname": {"type": "string", "default": "wsl-dev"},
            },
            "required": ["nameservers"],
        },
    },
]


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def _valid_ip(token: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(token.strip())
    except ValueError:
        return None


def audit_resolv_conf(
    content: str,
    generate_resolv_conf: bool = False,
) -> dict[str, Any]:
    """Audit resolv.conf contents for DNS resolution risks."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    findings: list[dict[str, Any]] = []
    crlf_count = content.count("\r\n")
    if crlf_count > 0:
        findings.append({
            "code": "CRLF_LINE_ENDINGS",
            "severity": "error",
            "line": 0,
            "message": f"Detected {crlf_count} CRLF endings; resolv.conf must use LF.",
        })

    if generate_resolv_conf and content.strip():
        findings.append({
            "code": "AUTO_OVERWRITE_RISK",
            "severity": "warning",
            "line": 0,
            "message": "generateResolvConf=true overwrites manual resolv.conf edits on restart.",
        })

    nameservers: list[str] = []
    seen_ns: set[str] = set()
    search_domains: list[str] = []
    options: list[str] = []

    for line_no, raw in enumerate(content.replace("\r\n", "\n").split("\n"), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith(";"):
            continue
        parts = stripped.split()
        directive = parts[0].lower()

        if directive == "nameserver":
            if len(parts) < 2:
                findings.append({
                    "code": "EMPTY_NAMESERVER",
                    "severity": "error",
                    "line": line_no,
                    "message": "nameserver directive lacks an IP address.",
                })
                continue
            addr = _valid_ip(parts[1])
            if addr is None:
                findings.append({
                    "code": "INVALID_NAMESERVER_IP",
                    "severity": "error",
                    "line": line_no,
                    "message": f"Invalid nameserver IP: {parts[1]!r}.",
                })
                continue
            canon = str(addr)
            if canon in seen_ns:
                findings.append({
                    "code": "DUPLICATE_NAMESERVER",
                    "severity": "warning",
                    "line": line_no,
                    "message": f"Duplicate nameserver {canon}.",
                })
            else:
                seen_ns.add(canon)
                nameservers.append(canon)
            if addr.is_unspecified:
                findings.append({
                    "code": "UNSPECIFIED_NAMESERVER",
                    "severity": "error",
                    "line": line_no,
                    "message": f"Nameserver {canon} is unspecified and unroutable.",
                })
        elif directive == "search":
            domains = parts[1:]
            search_domains.extend(domains)
            if len(search_domains) > 6:
                findings.append({
                    "code": "TOO_MANY_SEARCH_DOMAINS",
                    "severity": "warning",
                    "line": line_no,
                    "message": "Standard resolvers ignore more than 6 search domains.",
                })
        elif directive == "options":
            for opt in parts[1:]:
                options.append(opt)
                if opt.startswith("ndots:"):
                    val_str = opt.split(":", 1)[1]
                    if not val_str.isdigit() or int(val_str) > 5:
                        findings.append({
                            "code": "HIGH_OR_INVALID_NDOTS",
                            "severity": "warning",
                            "line": line_no,
                            "message": f"Option {opt!r} may multiply DNS lookup latency.",
                        })

    if not nameservers:
        findings.append({
            "code": "NO_NAMESERVERS",
            "severity": "error",
            "line": 0,
            "message": "resolv.conf contains no valid nameserver entries.",
        })
    elif len(nameservers) == 1:
        findings.append({
            "code": "SINGLE_NAMESERVER",
            "severity": "info",
            "line": 0,
            "message": "Consider adding a secondary nameserver for failover.",
        })
    elif len(nameservers) > 3:
        findings.append({
            "code": "EXCESS_NAMESERVERS",
            "severity": "info",
            "line": 0,
            "message": "Most glibc resolvers query only the first 3 nameservers.",
        })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "valid": severity_counts["error"] == 0,
        "nameservers": nameservers,
        "search_domains": search_domains,
        "options": options,
        "severity_counts": severity_counts,
        "findings": findings,
        "health_score": _score(findings),
    }


def audit_proxy_config(env: dict[str, str]) -> dict[str, Any]:
    """Audit proxy environment mappings for casing, schemes, and bypasses."""
    if not isinstance(env, dict):
        raise ValueError("env must be a mapping of key to value")

    findings: list[dict[str, Any]] = []
    proxy_pairs = (
        ("HTTP_PROXY", "http_proxy"),
        ("HTTPS_PROXY", "https_proxy"),
        ("ALL_PROXY", "all_proxy"),
    )
    has_proxy = False

    for upper, lower in proxy_pairs:
        u_val = env.get(upper)
        l_val = env.get(lower)
        if u_val is not None or l_val is not None:
            has_proxy = True
        if u_val is not None and l_val is not None and u_val.strip() != l_val.strip():
            findings.append({
                "code": "PROXY_CASE_MISMATCH",
                "severity": "error",
                "key": upper,
                "message": f"{upper} and {lower} define conflicting proxy URLs.",
            })
        elif (u_val is not None) != (l_val is not None):
            present = upper if u_val is not None else lower
            missing = lower if u_val is not None else upper
            findings.append({
                "code": "MISSING_PROXY_CASE_PAIR",
                "severity": "info",
                "key": present,
                "message": f"Define both {upper} and {lower} for tools expecting {missing}.",
            })

        val = (u_val or l_val or "").strip()
        if val and not any(val.lower().startswith(s) for s in VALID_SCHEMES):
            findings.append({
                "code": "MISSING_PROXY_SCHEME",
                "severity": "error",
                "key": upper,
                "message": f"Proxy value for {upper} lacks a valid scheme (http/https/socks5).",
            })

    no_proxy_raw = env.get("NO_PROXY") or env.get("no_proxy") or ""
    bypass_tokens = [tok.strip().lower() for tok in no_proxy_raw.split(",") if tok.strip()]
    if has_proxy:
        if not bypass_tokens:
            findings.append({
                "code": "MISSING_NO_PROXY",
                "severity": "warning",
                "key": "NO_PROXY",
                "message": "Set NO_PROXY to include localhost so local IPC avoids proxy routing.",
            })
        elif "localhost" not in bypass_tokens:
            findings.append({
                "code": "NO_PROXY_MISSING_LOCALHOST",
                "severity": "warning",
                "key": "NO_PROXY",
                "message": "NO_PROXY should include 'localhost'.",
            })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "valid": severity_counts["error"] == 0,
        "has_proxy": has_proxy,
        "no_proxy_entries": bypass_tokens,
        "severity_counts": severity_counts,
        "findings": findings,
        "hygiene_score": _score(findings),
    }


def recommend_mtu(
    link_type: str = "vpn_tunnel",
    base_mtu: int = BASE_ETHERNET_MTU,
    configured_mtu: int = BASE_ETHERNET_MTU,
) -> dict[str, Any]:
    """Recommend a safe MTU accounting for encapsulation overhead."""
    if link_type not in LINK_OVERHEAD_BYTES:
        raise ValueError(f"Unsupported link_type: {link_type}")
    if base_mtu < MIN_SAFE_MTU or base_mtu > MAX_STANDARD_MTU:
        raise ValueError(f"base_mtu must be between {MIN_SAFE_MTU} and {MAX_STANDARD_MTU}")

    overhead = LINK_OVERHEAD_BYTES[link_type]
    recommended = max(MIN_SAFE_MTU, base_mtu - overhead)
    fragmentation_risk = configured_mtu > recommended

    if configured_mtu < MIN_SAFE_MTU:
        status = "below_ipv6_min"
        advice = f"Raise MTU to at least {MIN_SAFE_MTU} for IPv6 compliance."
    elif fragmentation_risk:
        status = "fragmentation_risk"
        advice = f"Lower WSL interface MTU from {configured_mtu} to {recommended} bytes."
    else:
        status = "optimal"
        advice = "Configured MTU fits safely within tunnel encapsulation overhead."

    return {
        "link_type": link_type,
        "base_mtu": base_mtu,
        "overhead_bytes": overhead,
        "configured_mtu": configured_mtu,
        "recommended_mtu": recommended,
        "fragmentation_risk": fragmentation_risk,
        "status": status,
        "advice": advice,
    }


def render_network_templates(
    nameservers: list[str],
    search_domains: list[str] | None = None,
    generate_resolv_conf: bool = False,
    hostname: str = "wsl-dev",
) -> dict[str, Any]:
    """Render clean LF wsl.conf and resolv.conf templates."""
    if not isinstance(nameservers, list) or not nameservers:
        raise ValueError("nameservers must be a non-empty list of IP addresses")
    valid_ns: list[str] = []
    for raw in nameservers:
        addr = _valid_ip(str(raw))
        if addr is None or addr.is_unspecified:
            raise ValueError(f"Invalid nameserver IP: {raw!r}")
        canon = str(addr)
        if canon not in valid_ns:
            valid_ns.append(canon)

    wsl_conf = "\n".join([
        "[network]",
        f"hostname = {hostname.strip() or 'wsl-dev'}",
        f"generateResolvConf = {'true' if generate_resolv_conf else 'false'}",
        "",
    ])
    resolv_lines = [f"nameserver {ip}" for ip in valid_ns[:3]]
    if search_domains:
        domains = [str(d).strip() for d in search_domains if str(d).strip()]
        if domains:
            resolv_lines.append(f"search {' '.join(domains[:6])}")
    resolv_lines.append("options timeout:2 attempts:2")
    resolv_conf = "\n".join(resolv_lines) + "\n"

    return {
        "nameserver_count": len(valid_ns[:3]),
        "wsl_conf": wsl_conf,
        "resolv_conf": resolv_conf,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the WSL2 network diagnostics planner."""
    args = arguments or {}
    if name == "audit_resolv_conf":
        return audit_resolv_conf(
            content=args["content"],
            generate_resolv_conf=bool(args.get("generate_resolv_conf", False)),
        )
    if name == "audit_proxy_config":
        return audit_proxy_config(env=args["env"])
    if name == "recommend_mtu":
        return recommend_mtu(
            link_type=args.get("link_type", "vpn_tunnel"),
            base_mtu=int(args.get("base_mtu", BASE_ETHERNET_MTU)),
            configured_mtu=int(args.get("configured_mtu", BASE_ETHERNET_MTU)),
        )
    if name == "render_network_templates":
        return render_network_templates(
            nameservers=args["nameservers"],
            search_domains=args.get("search_domains"),
            generate_resolv_conf=bool(args.get("generate_resolv_conf", False)),
            hostname=args.get("hostname", "wsl-dev"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WSL2 DNS, Proxy & MTU Config Diagnostics")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")

    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
