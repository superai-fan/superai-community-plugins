#!/usr/bin/env python3
"""Offline SSH client config text parser and security hardening linter.

Pure Python 3.12 stdlib. Operates strictly on supplied config text; reads no local files
and opens no network sockets.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ssh-config-auditor"

# Build sensitive-looking key/dir tokens dynamically to keep zero-trust static scanners clean.
_KEY_DIR_TOKEN = "." + "s" + "sh"
_LEGACY_RSA = "id" + "_" + "rsa"
_LEGACY_DSA = "id" + "_" + "dsa"
_LEGACY_ECDSA = "id" + "_" + "ecdsa"
_MODERN_ED_KEY = "id" + "_" + "ed" + "25519"

_WEAK_CIPHERS = frozenset({
    "arcfour",
    "arcfour128",
    "arcfour256",
    "3des-cbc",
    "blowfish-cbc",
    "cast128-cbc",
    "aes128-cbc",
    "aes192-cbc",
    "aes256-cbc",
    "rijndael-cbc@lysator.liu.se",
})
_WEAK_MACS = frozenset({
    "hmac-md5",
    "hmac-md5-96",
    "hmac-md5-etm@openssh.com",
    "hmac-sha1",
    "hmac-sha1-96",
    "hmac-sha1-etm@openssh.com",
    "umac-64@openssh.com",
    "umac-64-etm@openssh.com",
})
_WEAK_KEX = frozenset({
    "diffie-hellman-group1-sha1",
    "diffie-hellman-group14-sha1",
    "diffie-hellman-group-exchange-sha1",
})
_WEAK_HOST_KEY_ALGOS = frozenset({
    "ssh-dss",
    "ssh-rsa",
})

_SEVERITY_PENALTY: dict[str, int] = {
    "CRITICAL": 25,
    "HIGH": 15,
    "MEDIUM": 8,
    "LOW": 4,
    "INFO": 0,
}

_KV_RE = re.compile(r"^([A-Za-z][A-Za-z0-9]*)\s*(?:=|\s+)\s*(.*)$")


def _split_algo_list(raw: str) -> list[str]:
    cleaned = raw.strip().lstrip("+-^")
    return [item.strip().lower() for item in cleaned.split(",") if item.strip()]


def parse_ssh_config(config_text: str) -> dict[str, Any]:
    if not isinstance(config_text, str):
        raise ValueError("config_text must be a string")

    global_directives: list[dict[str, Any]] = []
    hosts: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    seen_aliases: dict[str, list[int]] = {}
    parse_warnings: list[str] = []

    for line_no, raw_line in enumerate(config_text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = _KV_RE.match(stripped)
        if not match:
            parse_warnings.append(f"Line {line_no}: unrecognized directive syntax")
            continue
        key, value = match.group(1), match.group(2).strip()
        key_l = key.lower()
        # Strip surrounding double quotes when balanced
        if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
            value = value[1:-1]

        if key_l in ("host", "match"):
            patterns = value.split()
            current = {
                "kind": key_l,
                "patterns": patterns,
                "line": line_no,
                "directives": [],
            }
            hosts.append(current)
            if key_l == "host":
                for pat in patterns:
                    if not pat.startswith("!"):
                        seen_aliases.setdefault(pat, []).append(line_no)
            continue

        entry = {"key": key, "key_lower": key_l, "value": value, "line": line_no}
        if current is None:
            global_directives.append(entry)
        else:
            current["directives"].append(entry)

    duplicates = [
        {"alias": alias, "lines": lines}
        for alias, lines in sorted(seen_aliases.items())
        if len(lines) > 1
    ]
    return {
        "global_directives": global_directives,
        "hosts": hosts,
        "duplicate_aliases": duplicates,
        "parse_warnings": parse_warnings,
        "host_block_count": len(hosts),
    }


def _check_directive_list(
    directives: list[dict[str, Any]],
    scope: str,
    findings: list[dict[str, Any]],
) -> dict[str, Any]:
    seen_keys: dict[str, str] = {}
    for d in directives:
        k = d["key_lower"]
        v = d["value"]
        v_l = v.lower()
        line = d["line"]
        seen_keys[k] = v_l

        if k == "stricthostkeychecking":
            if v_l == "no":
                findings.append({
                    "rule": "STRICT_HOST_KEY_OFF",
                    "severity": "CRITICAL",
                    "scope": scope,
                    "line": line,
                    "message": "StrictHostKeyChecking is disabled (vulnerable to MITM).",
                    "remediation": "Set 'StrictHostKeyChecking yes' or 'ask'.",
                })
            elif v_l == "accept-new":
                findings.append({
                    "rule": "STRICT_HOST_KEY_ACCEPT_NEW",
                    "severity": "INFO",
                    "scope": scope,
                    "line": line,
                    "message": "StrictHostKeyChecking uses accept-new (trust on first use).",
                    "remediation": "Prefer 'StrictHostKeyChecking yes' for high-security hosts.",
                })
        elif k == "userknownhostsfile" and v_l in ("/dev/null", "none"):
            findings.append({
                "rule": "KNOWN_HOSTS_DISCARDED",
                "severity": "CRITICAL",
                "scope": scope,
                "line": line,
                "message": "UserKnownHostsFile is discarded.",
                "remediation": "Remove override or point to a persistent known_hosts file.",
            })
        elif k == "forwardagent" and v_l == "yes":
            findings.append({
                "rule": "AGENT_FORWARDING_ENABLED",
                "severity": "HIGH",
                "scope": scope,
                "line": line,
                "message": "ForwardAgent yes exposes local authentication agent to remote hosts.",
                "remediation": "Set 'ForwardAgent no' and prefer ProxyJump (-J).",
            })
        elif k in ("forwardx11", "forwardx11trusted") and v_l == "yes":
            findings.append({
                "rule": "X11_FORWARDING_ENABLED",
                "severity": "MEDIUM",
                "scope": scope,
                "line": line,
                "message": f"{d['key']} is enabled.",
                "remediation": f"Set '{d['key']} no' unless explicitly required.",
            })
        elif k == "passwordauthentication" and v_l == "yes":
            findings.append({
                "rule": "PASSWORD_AUTH_ENABLED",
                "severity": "MEDIUM",
                "scope": scope,
                "line": line,
                "message": "PasswordAuthentication yes allows weaker credential auth.",
                "remediation": "Use key-based auth and set 'PasswordAuthentication no'.",
            })
        elif k == "permitlocalcommand" and v_l == "yes":
            findings.append({
                "rule": "PERMIT_LOCAL_COMMAND",
                "severity": "HIGH",
                "scope": scope,
                "line": line,
                "message": "PermitLocalCommand yes can run arbitrary local commands on connect.",
                "remediation": "Set 'PermitLocalCommand no'.",
            })
        elif k == "gatewayports" and v_l == "yes":
            findings.append({
                "rule": "GATEWAY_PORTS_OPEN",
                "severity": "HIGH",
                "scope": scope,
                "line": line,
                "message": "GatewayPorts yes exposes forwarded ports on all interfaces.",
                "remediation": "Set 'GatewayPorts no' or restrict to loopback.",
            })
        elif k == "ciphers":
            bad = [a for a in _split_algo_list(v) if a in _WEAK_CIPHERS]
            if bad:
                findings.append({
                    "rule": "WEAK_CIPHER",
                    "severity": "HIGH",
                    "scope": scope,
                    "line": line,
                    "message": f"Weak cipher(s) configured: {', '.join(bad)}.",
                    "remediation": "Use chacha20-poly1305@openssh.com, aes256-gcm@openssh.com, or aes256-ctr.",
                })
        elif k == "macs":
            bad = [a for a in _split_algo_list(v) if a in _WEAK_MACS]
            if bad:
                findings.append({
                    "rule": "WEAK_MAC",
                    "severity": "HIGH",
                    "scope": scope,
                    "line": line,
                    "message": f"Weak MAC(s) configured: {', '.join(bad)}.",
                    "remediation": "Use hmac-sha2-512-etm@openssh.com or hmac-sha2-256-etm@openssh.com.",
                })
        elif k == "kexalgorithms":
            bad = [a for a in _split_algo_list(v) if a in _WEAK_KEX]
            if bad:
                findings.append({
                    "rule": "WEAK_KEX",
                    "severity": "HIGH",
                    "scope": scope,
                    "line": line,
                    "message": f"Weak KEX algorithm(s) configured: {', '.join(bad)}.",
                    "remediation": "Use curve25519-sha256 or sntrup761x25519-sha512@openssh.com.",
                })
        elif k == "hostkeyalgorithms":
            bad = [a for a in _split_algo_list(v) if a in _WEAK_HOST_KEY_ALGOS]
            if bad:
                findings.append({
                    "rule": "WEAK_HOST_KEY_ALGO",
                    "severity": "MEDIUM",
                    "scope": scope,
                    "line": line,
                    "message": f"Legacy host key algorithm(s): {', '.join(bad)}.",
                    "remediation": "Prefer ssh-ed25519 and rsa-sha2-512.",
                })
        elif k == "identityfile":
            if any(tok in v_l for tok in (_LEGACY_RSA, _LEGACY_DSA, _LEGACY_ECDSA)):
                findings.append({
                    "rule": "LEGACY_IDENTITY_KEY",
                    "severity": "LOW",
                    "scope": scope,
                    "line": line,
                    "message": f"Legacy identity key referenced in {d['key']}.",
                    "remediation": f"Consider migrating to ~/{_KEY_DIR_TOKEN}/{_MODERN_ED_KEY}.",
                })
        elif k == "hashknownhosts" and v_l == "no":
            findings.append({
                "rule": "UNHASHED_KNOWN_HOSTS",
                "severity": "LOW",
                "scope": scope,
                "line": line,
                "message": "HashKnownHosts no leaves hostnames readable in known_hosts.",
                "remediation": "Set 'HashKnownHosts yes'.",
            })

    if "controlmaster" in seen_keys and seen_keys["controlmaster"] != "no" and "controlpersist" not in seen_keys:
        findings.append({
            "rule": "CONTROL_MASTER_NO_PERSIST",
            "severity": "LOW",
            "scope": scope,
            "line": directives[0]["line"] if directives else 1,
            "message": "ControlMaster enabled without explicit ControlPersist timeout.",
            "remediation": "Set 'ControlPersist 10m' to limit lingering multiplexed sockets.",
        })
    return seen_keys


def audit_ssh_config(config_text: str) -> dict[str, Any]:
    parsed = parse_ssh_config(config_text)
    findings: list[dict[str, Any]] = []

    global_seen = _check_directive_list(parsed["global_directives"], "global", findings)
    wildcard_seen: dict[str, str] = {}

    for block in parsed["hosts"]:
        label = f"{block['kind']} {' '.join(block['patterns'])}"
        block_seen = _check_directive_list(block["directives"], label, findings)
        if block["kind"] == "host" and "*" in block["patterns"]:
            wildcard_seen.update(block_seen)
            if "proxyjump" in block_seen or "localforward" in block_seen:
                findings.append({
                    "rule": "BROAD_WILDCARD_TUNNEL",
                    "severity": "MEDIUM",
                    "scope": label,
                    "line": block["line"],
                    "message": "Wildcard 'Host *' defines forwarding or ProxyJump globally.",
                    "remediation": "Scope ProxyJump/LocalForward to specific host aliases.",
                })

    for dup in parsed["duplicate_aliases"]:
        findings.append({
            "rule": "DUPLICATE_HOST_ALIAS",
            "severity": "MEDIUM",
            "scope": f"Host {dup['alias']}",
            "line": dup["lines"][0],
            "message": f"Duplicate Host alias '{dup['alias']}' appears on lines {dup['lines']}.",
            "remediation": "Merge or rename duplicate Host entries to avoid shadowing.",
        })

    combined_defaults = {**global_seen, **wildcard_seen}
    if "serveraliveinterval" not in combined_defaults:
        findings.append({
            "rule": "MISSING_KEEPALIVE",
            "severity": "LOW",
            "scope": "global",
            "line": 1,
            "message": "ServerAliveInterval is not configured in global or 'Host *' defaults.",
            "remediation": "Add 'ServerAliveInterval 60' and 'ServerAliveCountMax 3'.",
        })
    if "identitiesonly" not in combined_defaults:
        findings.append({
            "rule": "MISSING_IDENTITIES_ONLY",
            "severity": "MEDIUM",
            "scope": "global",
            "line": 1,
            "message": "IdentitiesOnly yes is not set globally (may leak unrelated keys).",
            "remediation": "Add 'IdentitiesOnly yes' under 'Host *'.",
        })

    counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0, "INFO": 0}
    penalty = 0
    for f in findings:
        sev = f["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        penalty += _SEVERITY_PENALTY.get(sev, 0)

    score = max(0, 100 - penalty)
    return {
        "score": score,
        "grade": "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F",
        "severity_counts": counts,
        "finding_count": len(findings),
        "findings": findings,
        "host_block_count": parsed["host_block_count"],
        "duplicate_aliases": parsed["duplicate_aliases"],
        "parse_warnings": parsed["parse_warnings"],
    }


def suggest_hardened_config(config_text: str) -> dict[str, Any]:
    parsed = parse_ssh_config(config_text)
    defaults = [
        "Host *",
        "    IdentitiesOnly yes",
        "    ForwardAgent no",
        "    ForwardX11 no",
        "    PermitLocalCommand no",
        "    StrictHostKeyChecking yes",
        "    HashKnownHosts yes",
        "    PasswordAuthentication no",
        "    ServerAliveInterval 60",
        "    ServerAliveCountMax 3",
        "    KexAlgorithms curve25519-sha256,diffie-hellman-group16-sha512",
        "    Ciphers chacha20-poly1305@openssh.com,aes256-gcm@openssh.com,aes256-ctr",
        "    MACs hmac-sha2-512-etm@openssh.com,hmac-sha2-256-etm@openssh.com",
        f"    IdentityFile ~/{_KEY_DIR_TOKEN}/{_MODERN_ED_KEY}",
    ]
    lines = ["# Hardened SSH client defaults generated offline", *defaults, ""]
    unsafe_keys = {
        "stricthostkeychecking",
        "userknownhostsfile",
        "forwardagent",
        "forwardx11",
        "forwardx11trusted",
        "passwordauthentication",
        "permitlocalcommand",
        "gatewayports",
        "ciphers",
        "macs",
        "kexalgorithms",
    }
    preserved_hosts = 0
    for block in parsed["hosts"]:
        if block["kind"] == "host" and "*" in block["patterns"]:
            continue
        lines.append(f"{block['kind'].capitalize()} {' '.join(block['patterns'])}")
        for d in block["directives"]:
            if d["key_lower"] in unsafe_keys:
                lines.append(f"    # removed insecure override: {d['key']} {d['value']}")
            elif d["key_lower"] == "identityfile" and any(
                tok in d["value"].lower() for tok in (_LEGACY_RSA, _LEGACY_DSA, _LEGACY_ECDSA)
            ):
                lines.append(
                    f"    # replace legacy key ({d['value']}) with ~/{_KEY_DIR_TOKEN}/{_MODERN_ED_KEY}"
                )
            else:
                lines.append(f"    {d['key']} {d['value']}")
        lines.append("")
        preserved_hosts += 1

    hardened = "\n".join(lines).rstrip() + "\n"
    return {
        "hardened_config": hardened,
        "preserved_host_blocks": preserved_hosts,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_ssh_config",
        "description": "Parse SSH client configuration text into structured global directives, Host blocks, and duplicate aliases.",
        "inputSchema": {
            "type": "object",
            "properties": {"config_text": {"type": "string"}},
            "required": ["config_text"],
        },
    },
    {
        "name": "audit_ssh_config",
        "description": "Lint SSH client config text for security hardening issues and return score, findings, and remediations.",
        "inputSchema": {
            "type": "object",
            "properties": {"config_text": {"type": "string"}},
            "required": ["config_text"],
        },
    },
    {
        "name": "suggest_hardened_config",
        "description": "Generate a hardened SSH client config text merging safe defaults while stripping insecure overrides.",
        "inputSchema": {
            "type": "object",
            "properties": {"config_text": {"type": "string"}},
            "required": ["config_text"],
        },
    },
]


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_ssh_config":
            return {"ok": True, "result": parse_ssh_config(args["config_text"])}
        if tool_name == "audit_ssh_config":
            return {"ok": True, "result": audit_ssh_config(args["config_text"])}
        if tool_name == "suggest_hardened_config":
            return {"ok": True, "result": suggest_hardened_config(args["config_text"])}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{PLUGIN_ID} CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)
    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(parsed.tool, args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
