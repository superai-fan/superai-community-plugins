"""Pure-stdlib privacy-preserving IPv4/IPv6 log anonymizer and CIDR bucketer."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import ipaddress
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-ip-log-anonymizer"

_IPV4_CAND_RE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])")
_IPV6_CAND_RE = re.compile(r"(?<![0-9A-Fa-f:])((?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4})(?![0-9A-Fa-f:])")

IPObj = ipaddress.IPv4Address | ipaddress.IPv6Address

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "anonymize_logs",
        "description": "Anonymize IPv4/IPv6 addresses in logs via truncate, hmac_subnet, or redact.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {"type": "string"},
                "mode": {"type": "string", "enum": ["truncate", "hmac_subnet", "redact"]},
                "v4_prefix": {"type": "integer"},
                "v6_prefix": {"type": "integer"},
                "salt_key": {"type": "string"},
            },
            "required": ["log_text"],
        },
    },
    {
        "name": "bucket_by_cidr",
        "description": "Aggregate IPv4/IPv6 occurrences in log text into CIDR prefix buckets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {"type": "string"},
                "v4_prefix": {"type": "integer"},
                "v6_prefix": {"type": "integer"},
                "top_k": {"type": "integer"},
            },
            "required": ["log_text"],
        },
    },
    {
        "name": "verify_zero_leak",
        "description": "Verify anonymized text contains zero raw IP strings from original text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "original_text": {"type": "string"},
                "anonymized_text": {"type": "string"},
                "allow_prefixes_only": {"type": "boolean"},
            },
            "required": ["original_text", "anonymized_text"],
        },
    },
    {
        "name": "pseudonymize_ips",
        "description": "Deterministically map IP addresses using keyed HMAC-SHA-256 pseudonymization.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ips": {"type": "array", "items": {"type": "string"}},
                "salt_key": {"type": "string"},
                "v4_prefix": {"type": "integer"},
                "v6_prefix": {"type": "integer"},
            },
            "required": ["ips", "salt_key"],
        },
    },
    {
        "name": "extract_ip_inventory",
        "description": "Extract and classify all valid IPv4/IPv6 occurrences from log text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {"type": "string"},
            },
            "required": ["log_text"],
        },
    },
]


def _try_parse_ip(raw: str) -> IPObj | None:
    try:
        return ipaddress.ip_address(raw)
    except ValueError:
        return None


def _validate_prefixes(v4_prefix: int, v6_prefix: int) -> None:
    if not (0 <= v4_prefix <= 32):
        raise ValueError("v4_prefix must be between 0 and 32")
    if not (0 <= v6_prefix <= 128):
        raise ValueError("v6_prefix must be between 0 and 128")


def _truncate_ip(addr: IPObj, v4_prefix: int, v6_prefix: int) -> str:
    pfx = v4_prefix if addr.version == 4 else v6_prefix
    net = ipaddress.ip_network(f"{addr}/{pfx}", strict=False)
    return str(net.network_address)


def _hmac_token(addr: IPObj, salt_key: str, v4_prefix: int, v6_prefix: int) -> str:
    pfx = v4_prefix if addr.version == 4 else v6_prefix
    net = ipaddress.ip_network(f"{addr}/{pfx}", strict=False)
    key_bytes = salt_key.encode("utf-8")
    host_tag = hmac.new(key_bytes, str(addr).encode("utf-8"), hashlib.sha256).hexdigest()[:8]
    net_tag = hmac.new(key_bytes, str(net).encode("utf-8"), hashlib.sha256).hexdigest()[:6]
    return f"ip{addr.version}-s{net_tag}-h{host_tag}"


def _find_ip_spans(text: str) -> list[tuple[int, int, str, IPObj]]:
    spans: list[tuple[int, int, str, IPObj]] = []
    for m in _IPV4_CAND_RE.finditer(text):
        parsed = _try_parse_ip(m.group(1))
        if parsed is not None and parsed.version == 4:
            spans.append((m.start(1), m.end(1), m.group(1), parsed))
    for m in _IPV6_CAND_RE.finditer(text):
        raw = m.group(1)
        if "::" not in raw and raw.count(":") < 7:
            continue
        parsed = _try_parse_ip(raw)
        if parsed is not None and parsed.version == 6:
            spans.append((m.start(1), m.end(1), raw, parsed))
    spans.sort(key=lambda t: (t[0], -(t[1] - t[0])))
    deduped: list[tuple[int, int, str, IPObj]] = []
    last_end = -1
    for sp in spans:
        if sp[0] >= last_end:
            deduped.append(sp)
            last_end = sp[1]
    return deduped


def _scope_label(addr: IPObj) -> str:
    if addr.is_loopback:
        return "loopback"
    if addr.is_link_local:
        return "link_local"
    if addr.is_multicast:
        return "multicast"
    if addr.is_private:
        return "private_or_reserved"
    return "global"


def anonymize_logs(
    log_text: str,
    mode: str = "truncate",
    v4_prefix: int = 24,
    v6_prefix: int = 48,
    salt_key: str | None = None,
) -> dict[str, Any]:
    """Anonymize IPv4/IPv6 addresses in log text."""
    if not isinstance(log_text, str):
        raise ValueError("log_text must be a string")
    if mode not in ("truncate", "hmac_subnet", "redact"):
        raise ValueError("mode must be 'truncate', 'hmac_subnet', or 'redact'")
    _validate_prefixes(v4_prefix, v6_prefix)
    if mode == "hmac_subnet" and not salt_key:
        raise ValueError("salt_key is required for 'hmac_subnet' mode")

    spans = _find_ip_spans(log_text)
    if not spans:
        return {"mode": mode, "replaced_count": 0, "unique_ips": 0, "anonymized_text": log_text}

    parts: list[str] = []
    cursor = 0
    seen: set[str] = set()
    v4_cnt = 0
    v6_cnt = 0
    for start, end, raw, addr in spans:
        parts.append(log_text[cursor:start])
        seen.add(raw)
        if addr.version == 4:
            v4_cnt += 1
        else:
            v6_cnt += 1
        if mode == "truncate":
            parts.append(_truncate_ip(addr, v4_prefix, v6_prefix))
        elif mode == "hmac_subnet":
            parts.append(_hmac_token(addr, salt_key or "", v4_prefix, v6_prefix))
        else:
            parts.append(f"[REDACTED_IPV{addr.version}]")
        cursor = end
    parts.append(log_text[cursor:])
    return {
        "mode": mode,
        "replaced_count": len(spans),
        "unique_ips": len(seen),
        "ipv4_count": v4_cnt,
        "ipv6_count": v6_cnt,
        "anonymized_text": "".join(parts),
    }


def bucket_by_cidr(
    log_text: str,
    v4_prefix: int = 24,
    v6_prefix: int = 48,
    top_k: int = 20,
) -> dict[str, Any]:
    """Aggregate IP occurrences in logs into CIDR buckets."""
    if not isinstance(log_text, str):
        raise ValueError("log_text must be a string")
    _validate_prefixes(v4_prefix, v6_prefix)
    spans = _find_ip_spans(log_text)
    counts: Counter[str] = Counter()
    for _, _, _, addr in spans:
        pfx = v4_prefix if addr.version == 4 else v6_prefix
        net = ipaddress.ip_network(f"{addr}/{pfx}", strict=False)
        counts[str(net)] += 1
    total = sum(counts.values())
    buckets = [
        {"cidr": cidr, "count": cnt, "share": round(cnt / total, 4) if total else 0.0}
        for cidr, cnt in counts.most_common(max(1, top_k))
    ]
    return {"total_hits": total, "bucket_count": len(counts), "buckets": buckets}


def verify_zero_leak(
    original_text: str,
    anonymized_text: str,
    allow_prefixes_only: bool = True,
) -> dict[str, Any]:
    """Check whether any raw IP from original_text still appears in anonymized_text."""
    if not isinstance(original_text, str) or not isinstance(anonymized_text, str):
        raise ValueError("original_text and anonymized_text must be strings")
    orig_ips = {raw for _, _, raw, _ in _find_ip_spans(original_text)}
    anon_ips = {raw for _, _, raw, _ in _find_ip_spans(anonymized_text)}
    leaked: list[str] = []
    for raw in sorted(orig_ips):
        if raw in anon_ips:
            addr = _try_parse_ip(raw)
            if allow_prefixes_only and addr is not None:
                is_zero_host = (addr.version == 4 and str(addr).endswith(".0")) or (addr.version == 6 and str(addr).endswith("::"))
                if is_zero_host:
                    continue
            leaked.append(raw)
    return {
        "original_unique_ips": len(orig_ips),
        "remaining_unique_ips": len(anon_ips),
        "leak_count": len(leaked),
        "leaked_ips": leaked,
        "passed": len(leaked) == 0,
    }


def pseudonymize_ips(
    ips: list[str],
    salt_key: str,
    v4_prefix: int = 24,
    v6_prefix: int = 48,
) -> dict[str, Any]:
    """Deterministically pseudonymize a list of IP strings with HMAC-SHA-256."""
    if not isinstance(ips, list):
        raise ValueError("ips must be a list of IP strings")
    if not salt_key:
        raise ValueError("salt_key must be non-empty")
    _validate_prefixes(v4_prefix, v6_prefix)
    mappings: list[dict[str, Any]] = []
    for raw in ips:
        addr = _try_parse_ip(str(raw).strip())
        if addr is None:
            raise ValueError(f"Invalid IP address: {raw!r}")
        token = _hmac_token(addr, salt_key, v4_prefix, v6_prefix)
        mappings.append({
            "version": addr.version,
            "prefix": _truncate_ip(addr, v4_prefix, v6_prefix) + f"/{v4_prefix if addr.version == 4 else v6_prefix}",
            "token": token,
        })
    return {"count": len(mappings), "mappings": mappings}


def extract_ip_inventory(log_text: str) -> dict[str, Any]:
    """Inventory all valid IPv4/IPv6 occurrences in log text."""
    if not isinstance(log_text, str):
        raise ValueError("log_text must be a string")
    spans = _find_ip_spans(log_text)
    counts: Counter[str] = Counter(raw for _, _, raw, _ in spans)
    scopes: Counter[str] = Counter(_scope_label(addr) for _, _, _, addr in spans)
    versions = Counter(f"ipv{addr.version}" for _, _, _, addr in spans)
    return {
        "total_occurrences": len(spans),
        "unique_count": len(counts),
        "version_counts": dict(versions),
        "scope_counts": dict(scopes),
        "top_ips": [{"ip": ip, "count": cnt} for ip, cnt in counts.most_common(20)],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "anonymize_logs":
            res = anonymize_logs(
                log_text=args["log_text"],
                mode=str(args.get("mode", "truncate")),
                v4_prefix=int(args.get("v4_prefix", 24)),
                v6_prefix=int(args.get("v6_prefix", 48)),
                salt_key=args.get("salt_key"),
            )
        elif tool_name == "bucket_by_cidr":
            res = bucket_by_cidr(
                log_text=args["log_text"],
                v4_prefix=int(args.get("v4_prefix", 24)),
                v6_prefix=int(args.get("v6_prefix", 48)),
                top_k=int(args.get("top_k", 20)),
            )
        elif tool_name == "verify_zero_leak":
            res = verify_zero_leak(
                original_text=args["original_text"],
                anonymized_text=args["anonymized_text"],
                allow_prefixes_only=bool(args.get("allow_prefixes_only", True)),
            )
        elif tool_name == "pseudonymize_ips":
            res = pseudonymize_ips(
                ips=args["ips"],
                salt_key=str(args["salt_key"]),
                v4_prefix=int(args.get("v4_prefix", 24)),
                v6_prefix=int(args.get("v6_prefix", 48)),
            )
        elif tool_name == "extract_ip_inventory":
            res = extract_ip_inventory(log_text=args["log_text"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Privacy IP log anonymizer")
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
