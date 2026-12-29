"""Pure-stdlib offline SSRF URL, IP obfuscation, and egress policy validator."""

from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-ssrf-url-firewall"

_ALLOWED_DEFAULT_SCHEMES = frozenset({"https", "http"})
_DANGEROUS_SCHEMES = frozenset({"file", "gopher", "dict", "ftp", "ftps", "ldap", "ldaps", "sftp", "javascript", "data", "jar", "netdoc"})
_LOCAL_HOSTNAMES = frozenset({"localhost", "ip6-localhost", "ip6-loopback"})
_LOCAL_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa")
_METADATA_HOSTNAMES = frozenset({
    "metadata.google.internal",
    "metadata.goog",
    "instance-data",
    "metadata.azure.internal",
})
_METADATA_IPV4 = ipaddress.IPv4Address(bytes([169, 254, 169, 254]))
_CGNAT_NET = ipaddress.IPv4Network((bytes([100, 64, 0, 0]), 10))
_HEX_FULL_RE = re.compile(r"^0x[0-9a-fA-F]+$")
_OCTAL_PART_RE = re.compile(r"^0[0-7]+$")
_DEC_FULL_RE = re.compile(r"^\d+$")

_POLICY_TEMPLATES: dict[str, dict[str, Any]] = {
    "strict_webhook": {
        "require_https": True,
        "allowed_schemes": ["https"],
        "allowed_ports": [443],
        "allowed_hosts": [],
        "denied_hosts": [],
        "block_private": True,
        "block_loopback": True,
        "block_link_local": True,
        "block_metadata": True,
        "block_userinfo": True,
        "block_obfuscated_ip": True,
    },
    "partner_api": {
        "require_https": True,
        "allowed_schemes": ["https"],
        "allowed_ports": [443, 8443],
        "allowed_hosts": ["api.example.com"],
        "denied_hosts": [],
        "block_private": True,
        "block_loopback": True,
        "block_link_local": True,
        "block_metadata": True,
        "block_userinfo": True,
        "block_obfuscated_ip": True,
    },
    "docs_fetcher": {
        "require_https": False,
        "allowed_schemes": ["https", "http"],
        "allowed_ports": [80, 443],
        "allowed_hosts": ["*.example.com", "*.example.org"],
        "denied_hosts": [],
        "block_private": True,
        "block_loopback": True,
        "block_link_local": True,
        "block_metadata": True,
        "block_userinfo": True,
        "block_obfuscated_ip": True,
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inspect_url",
        "description": "Parse and inspect a URL offline for SSRF risk indicators and IP obfuscation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "evaluate_ssrf_policy",
        "description": "Evaluate a URL against an egress allowlist, denylist, scheme, and port policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "policy": {"type": "object"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "normalize_ip_literal",
        "description": "Parse and classify decimal, hex, octal, short IPv4, or IPv6-mapped IP literals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "host": {"type": "string"},
            },
            "required": ["host"],
        },
    },
    {
        "name": "check_batch_urls",
        "description": "Evaluate a list of URLs against an SSRF policy and summarize decisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "urls": {"type": "array", "items": {"type": "string"}},
                "policy": {"type": "object"},
            },
            "required": ["urls"],
        },
    },
    {
        "name": "generate_policy_template",
        "description": "Return a reusable SSRF egress firewall policy template.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "enum": ["strict_webhook", "partner_api", "docs_fetcher"]},
            },
            "required": ["profile"],
        },
    },
]


def _parse_ipv4_part(part: str) -> tuple[int, bool] | None:
    if not part:
        return None
    low = part.lower()
    if low.startswith("0x"):
        if not re.fullmatch(r"0x[0-9a-f]+", low):
            return None
        return int(low, 16), True
    if _OCTAL_PART_RE.match(low):
        return int(low, 8), True
    if _DEC_FULL_RE.match(low):
        return int(low, 10), False
    return None


def _parse_obfuscated_ipv4(host: str) -> tuple[ipaddress.IPv4Address, bool] | None:
    if _HEX_FULL_RE.match(host):
        val = int(host, 16)
        if 0 <= val <= 0xFFFFFFFF:
            return ipaddress.IPv4Address(val), True
        return None
    if _DEC_FULL_RE.match(host):
        val = int(host, 10)
        if 0 <= val <= 0xFFFFFFFF:
            return ipaddress.IPv4Address(val), True
        return None
    parts = host.split(".")
    if not (1 <= len(parts) <= 4):
        return None
    parsed_vals: list[int] = []
    obfuscated = len(parts) < 4
    for part in parts:
        res = _parse_ipv4_part(part)
        if res is None:
            return None
        num, is_obf = res
        parsed_vals.append(num)
        if is_obf:
            obfuscated = True

    if len(parsed_vals) == 1:
        val = parsed_vals[0]
        if 0 <= val <= 0xFFFFFFFF:
            return ipaddress.IPv4Address(val), True
        return None
    if any(v > 255 for v in parsed_vals[:-1]):
        return None
    shift_bits = 8 * (4 - len(parsed_vals) + 1)
    max_last = (1 << shift_bits) - 1
    if parsed_vals[-1] > max_last:
        return None
    addr_int = 0
    for i, v in enumerate(parsed_vals[:-1]):
        addr_int |= v << (8 * (3 - i))
    addr_int |= parsed_vals[-1]
    return ipaddress.IPv4Address(addr_int), obfuscated


def normalize_ip_literal(host: str) -> dict[str, Any]:
    """Normalize and classify an IPv4/IPv6 literal, including obfuscated forms."""
    if not isinstance(host, str) or not host.strip():
        raise ValueError("host must be a non-empty string")
    raw = host.strip().strip("[]").split("%", 1)[0]
    ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address | None = None
    obfuscated = False
    mapped_from_v6 = False

    try:
        ip_obj = ipaddress.ip_address(raw)
    except ValueError:
        obf_res = _parse_obfuscated_ipv4(raw)
        if obf_res is not None:
            ip_obj, obfuscated = obf_res

    if ip_obj is None:
        return {"is_ip": False, "input": host, "canonical": "", "obfuscated": False, "classifications": []}

    effective: ipaddress.IPv4Address | ipaddress.IPv6Address = ip_obj
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        effective = ip_obj.ipv4_mapped
        mapped_from_v6 = True
        obfuscated = True

    classes: list[str] = []
    if effective.is_loopback:
        classes.append("loopback")
    if effective.is_private:
        classes.append("private")
    if effective.is_link_local:
        classes.append("link_local")
    if effective.is_multicast:
        classes.append("multicast")
    if effective.is_unspecified:
        classes.append("unspecified")
    if effective.is_reserved:
        classes.append("reserved")
    if isinstance(effective, ipaddress.IPv4Address):
        if effective == _METADATA_IPV4:
            classes.append("cloud_metadata")
        if effective in _CGNAT_NET:
            classes.append("cgnat_shared")
    if not classes:
        classes.append("public")

    return {
        "is_ip": True,
        "input": host,
        "version": effective.version,
        "canonical": str(effective),
        "mapped_from_ipv6": mapped_from_v6,
        "obfuscated": obfuscated,
        "classifications": classes,
    }


def _host_matches_pattern(host: str, pattern: str) -> bool:
    h = host.strip().lower().rstrip(".")
    p = pattern.strip().lower().rstrip(".")
    if not p:
        return False
    if p.startswith("*."):
        suffix = p[1:]
        return h.endswith(suffix) and h != p[2:]
    return h == p


def inspect_url(url: str) -> dict[str, Any]:
    """Parse and inspect a URL string for SSRF risk indicators."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("url must be a non-empty string")
    raw = url.strip()
    findings: list[dict[str, str]] = []

    if "\\" in raw:
        findings.append({"id": "SSRF-BACKSLASH-CONFUSION", "severity": "high", "message": "URL contains backslash which causes parser differentials."})
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        findings.append({"id": "SSRF-CONTROL-CHARS", "severity": "critical", "message": "URL contains ASCII control characters (CRLF/null smuggling risk)."})

    parsed = urlsplit(raw)
    scheme = parsed.scheme.lower()
    if scheme in _DANGEROUS_SCHEMES:
        findings.append({"id": "SSRF-DANGEROUS-SCHEME", "severity": "critical", "message": f"Prohibited URL scheme '{scheme}:'."})
    elif scheme not in _ALLOWED_DEFAULT_SCHEMES:
        findings.append({"id": "SSRF-UNKNOWN-SCHEME", "severity": "high", "message": f"Unexpected URL scheme '{scheme}:'."})

    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        findings.append({"id": "SSRF-USERINFO-SPOOF", "severity": "high", "message": "URL includes userinfo ('@') which can spoof destination hostnames."})

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        findings.append({"id": "SSRF-MISSING-HOST", "severity": "high", "message": "URL lacks a valid destination hostname."})

    port = None
    try:
        port = parsed.port
    except ValueError:
        findings.append({"id": "SSRF-INVALID-PORT", "severity": "high", "message": "URL specifies an invalid port value."})

    ip_info = normalize_ip_literal(hostname) if hostname else {"is_ip": False, "obfuscated": False, "classifications": [], "canonical": ""}
    if ip_info["is_ip"]:
        if ip_info["obfuscated"]:
            findings.append({"id": "SSRF-OBFUSCATED-IP", "severity": "critical", "message": f"Obfuscated IP literal '{hostname}' resolves to '{ip_info['canonical']}'."})
        classes = set(ip_info["classifications"])
        if "cloud_metadata" in classes:
            findings.append({"id": "SSRF-CLOUD-METADATA", "severity": "critical", "message": "Target resolves to cloud instance metadata address."})
        if "loopback" in classes:
            findings.append({"id": "SSRF-LOOPBACK", "severity": "critical", "message": "Target resolves to loopback address."})
        if "link_local" in classes:
            findings.append({"id": "SSRF-LINK-LOCAL", "severity": "high", "message": "Target resolves to link-local address range."})
        if "private" in classes or "cgnat_shared" in classes:
            findings.append({"id": "SSRF-PRIVATE-IP", "severity": "high", "message": "Target resolves to private/internal address space."})
        if "unspecified" in classes:
            findings.append({"id": "SSRF-UNSPECIFIED-IP", "severity": "critical", "message": "Target resolves to unspecified wildcard address."})
    elif hostname:
        if hostname in _METADATA_HOSTNAMES:
            findings.append({"id": "SSRF-CLOUD-METADATA-HOST", "severity": "critical", "message": f"Target hostname '{hostname}' is a known cloud metadata endpoint."})
        elif hostname in _LOCAL_HOSTNAMES or hostname.endswith(_LOCAL_SUFFIXES):
            findings.append({"id": "SSRF-LOCAL-HOSTNAME", "severity": "high", "message": f"Target hostname '{hostname}' refers to local/internal network space."})

    risk_score = min(100, sum(35 if f["severity"] == "critical" else 22 if f["severity"] == "high" else 10 for f in findings))
    return {
        "url": raw,
        "scheme": scheme,
        "hostname": hostname,
        "port": port if port is not None else (443 if scheme == "https" else 80 if scheme == "http" else None),
        "path": parsed.path,
        "ip_info": ip_info,
        "risk_score": risk_score,
        "findings": findings,
    }


def evaluate_ssrf_policy(url: str, policy: dict[str, Any] | None = None) -> dict[str, Any]:
    """Evaluate a URL against an SSRF egress firewall policy."""
    pol = dict(_POLICY_TEMPLATES["strict_webhook"])
    if isinstance(policy, dict):
        pol.update(policy)
    info = inspect_url(url)
    reasons: list[str] = []

    allowed_schemes = {str(s).strip().lower() for s in pol.get("allowed_schemes", ["https", "http"])}
    if info["scheme"] not in allowed_schemes:
        reasons.append(f"Scheme '{info['scheme']}' is not allowed.")
    if pol.get("require_https") and info["scheme"] != "https":
        reasons.append("Policy requires HTTPS.")

    allowed_ports = pol.get("allowed_ports")
    if isinstance(allowed_ports, list) and allowed_ports and info["port"] not in allowed_ports:
        reasons.append(f"Port {info['port']} is not in allowed_ports {allowed_ports}.")

    finding_ids = {f["id"] for f in info["findings"]}
    if pol.get("block_userinfo", True) and "SSRF-USERINFO-SPOOF" in finding_ids:
        reasons.append("Userinfo ('@') is blocked by policy.")
    if pol.get("block_obfuscated_ip", True) and "SSRF-OBFUSCATED-IP" in finding_ids:
        reasons.append("Obfuscated IP literal is blocked by policy.")
    if pol.get("block_metadata", True) and ({"SSRF-CLOUD-METADATA", "SSRF-CLOUD-METADATA-HOST"} & finding_ids):
        reasons.append("Cloud metadata target is blocked by policy.")
    if pol.get("block_loopback", True) and ({"SSRF-LOOPBACK", "SSRF-LOCAL-HOSTNAME", "SSRF-UNSPECIFIED-IP"} & finding_ids):
        reasons.append("Loopback or local hostname target is blocked by policy.")
    if pol.get("block_link_local", True) and "SSRF-LINK-LOCAL" in finding_ids:
        reasons.append("Link-local target is blocked by policy.")
    if pol.get("block_private", True) and "SSRF-PRIVATE-IP" in finding_ids:
        reasons.append("Private/internal IP target is blocked by policy.")
    if {"SSRF-DANGEROUS-SCHEME", "SSRF-BACKSLASH-CONFUSION", "SSRF-CONTROL-CHARS", "SSRF-MISSING-HOST", "SSRF-INVALID-PORT"} & finding_ids:
        reasons.append("URL failed structural SSRF safety checks.")

    target_host = info["ip_info"]["canonical"] if info["ip_info"]["is_ip"] else info["hostname"]
    denied_hosts = pol.get("denied_hosts") or []
    if any(_host_matches_pattern(target_host, str(pat)) or _host_matches_pattern(info["hostname"], str(pat)) for pat in denied_hosts):
        reasons.append(f"Host '{info['hostname']}' matches denied_hosts policy.")

    allowed_hosts = pol.get("allowed_hosts") or []
    if allowed_hosts:
        if not any(_host_matches_pattern(info["hostname"], str(pat)) for pat in allowed_hosts):
            reasons.append(f"Host '{info['hostname']}' is not in allowed_hosts.")

    allowed = len(reasons) == 0
    return {
        "decision": "allow" if allowed else "block",
        "allowed": allowed,
        "url": info["url"],
        "canonical_host": target_host,
        "risk_score": info["risk_score"],
        "reasons": reasons,
        "findings": info["findings"],
    }


def check_batch_urls(urls: list[str], policy: dict[str, Any] | None = None) -> dict[str, Any]:
    """Evaluate a batch of URLs against an SSRF policy."""
    if not isinstance(urls, list) or not urls:
        raise ValueError("urls must be a non-empty list of strings")
    results = [evaluate_ssrf_policy(str(u), policy=policy) for u in urls]
    allowed_count = sum(1 for r in results if r["allowed"])
    return {
        "total": len(results),
        "allowed_count": allowed_count,
        "blocked_count": len(results) - allowed_count,
        "results": results,
    }


def generate_policy_template(profile: str = "strict_webhook") -> dict[str, Any]:
    """Return a preset SSRF egress policy template."""
    key = profile.strip().lower()
    if key not in _POLICY_TEMPLATES:
        raise ValueError(f"Unsupported profile '{profile}'. Expected one of {sorted(_POLICY_TEMPLATES)}")
    return {"profile": key, "policy": dict(_POLICY_TEMPLATES[key])}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "inspect_url":
            result = inspect_url(args["url"])
        elif tool_name == "evaluate_ssrf_policy":
            result = evaluate_ssrf_policy(args["url"], policy=args.get("policy"))
        elif tool_name == "normalize_ip_literal":
            result = normalize_ip_literal(args["host"])
        elif tool_name == "check_batch_urls":
            result = check_batch_urls(args["urls"], policy=args.get("policy"))
        elif tool_name == "generate_policy_template":
            result = generate_policy_template(str(args.get("profile", "strict_webhook")))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline SSRF URL & hostname firewall")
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
