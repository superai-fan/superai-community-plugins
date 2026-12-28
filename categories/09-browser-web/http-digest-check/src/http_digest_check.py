"""Offline RFC 9530 HTTP Content-Digest, Repr-Digest, and Want-Content-Digest tool."""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import hmac
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-http-digest-check"

_SUPPORTED_ALGOS = {
    "sha-256": (hashlib.sha256, 32),
    "sha-512": (hashlib.sha512, 64),
}
_WEAK_ALGOS = {"md5", "sha", "sha-1", "adler32", "crc32c", "unixsum", "unixcksum"}
_DICT_ENTRY_RE = re.compile(r"^\s*([a-z0-9_.*-]+)\s*=\s*:([A-Za-z0-9+/=]*):\s*(?:;.*)?$")
_WANT_ENTRY_RE = re.compile(r"^\s*([a-z0-9_.*-]+)\s*=\s*(\d{1,2})\s*(?:;.*)?$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_digest_header",
        "description": "Parse RFC 9530 Content-Digest or Repr-Digest structured-field dictionary entries.",
        "inputSchema": {
            "type": "object",
            "properties": {"header": {"type": "string"}},
            "required": ["header"],
        },
    },
    {
        "name": "generate_digest_header",
        "description": "Generate RFC 9530 Content-Digest/Repr-Digest header values using sha-256 and/or sha-512.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body": {"type": "string"},
                "is_base64": {"type": "boolean"},
                "algorithms": {"type": "array", "items": {"type": "string"}},
                "header_name": {"type": "string"},
            },
            "required": ["body"],
        },
    },
    {
        "name": "verify_content_digest",
        "description": "Verify payload bytes against an RFC 9530 Content-Digest or Repr-Digest header.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body": {"type": "string"},
                "is_base64": {"type": "boolean"},
                "header": {"type": "string"},
            },
            "required": ["body", "header"],
        },
    },
    {
        "name": "negotiate_want_digest",
        "description": "Parse Want-Content-Digest preference weights (0-10) and select the best supported algorithm.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "want_header": {"type": "string"},
                "supported": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["want_header"],
        },
    },
    {
        "name": "audit_digest_header",
        "description": "Audit RFC 9530 digest headers for weak algorithms, malformed base64 byte sequences, and length errors.",
        "inputSchema": {
            "type": "object",
            "properties": {"header": {"type": "string"}},
            "required": ["header"],
        },
    },
]


def _decode_body(args: dict[str, Any]) -> bytes:
    body = args.get("body")
    if not isinstance(body, str):
        raise ValueError("body must be a string")
    if args.get("is_base64", False):
        try:
            return base64.b64decode(body, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(f"Invalid base64 body: {exc}") from exc
    return body.encode("utf-8")


def _parse_dictionary(header: str) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    entries: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    if not header.strip():
        errors.append({"code": "empty_header", "message": "Digest header is empty."})
        return entries, errors

    seen: set[str] = set()
    for part in header.split(","):
        raw = part.strip()
        if not raw:
            continue
        match = _DICT_ENTRY_RE.match(raw)
        if not match:
            errors.append({"code": "invalid_sf_dictionary", "raw": raw, "message": f"Invalid RFC 9530 byte-sequence member: {raw}."})
            continue
        algo = match.group(1).lower()
        b64_val = match.group(2)
        if algo in seen:
            errors.append({"code": "duplicate_algorithm", "raw": raw, "message": f"Duplicate digest algorithm '{algo}'."})
        seen.add(algo)
        try:
            digest_bytes = base64.b64decode(b64_val, validate=True)
            valid_b64 = True
        except (binascii.Error, ValueError):
            digest_bytes = b""
            valid_b64 = False
            errors.append({"code": "invalid_base64", "raw": raw, "message": f"Invalid base64 digest for '{algo}'."})
        entries.append(
            {
                "algorithm": algo,
                "base64": b64_val,
                "byte_length": len(digest_bytes),
                "valid_base64": valid_b64,
                "supported": algo in _SUPPORTED_ALGOS,
                "hex": digest_bytes.hex() if valid_b64 else None,
            }
        )
    return entries, errors


def _parse_digest_header(args: dict[str, Any]) -> dict[str, Any]:
    header = args.get("header")
    if not isinstance(header, str):
        raise ValueError("header must be a string")
    entries, errors = _parse_dictionary(header)
    return {
        "entry_count": len(entries),
        "entries": entries,
        "errors": errors,
        "valid_syntax": len(errors) == 0 and len(entries) > 0,
    }


def _generate_digest_header(args: dict[str, Any]) -> dict[str, Any]:
    payload = _decode_body(args)
    raw_algos = args.get("algorithms") or ["sha-256"]
    if not isinstance(raw_algos, list) or not raw_algos:
        raise ValueError("algorithms must be a non-empty list of strings")
    header_name = str(args.get("header_name", "Content-Digest")).strip() or "Content-Digest"

    members: list[str] = []
    details: dict[str, dict[str, Any]] = {}
    for raw_algo in raw_algos:
        algo = str(raw_algo).strip().lower()
        if algo not in _SUPPORTED_ALGOS:
            raise ValueError(f"Unsupported digest algorithm: {algo} (supported: {', '.join(sorted(_SUPPORTED_ALGOS))})")
        fn, expected_len = _SUPPORTED_ALGOS[algo]
        digest = fn(payload).digest()
        b64 = base64.b64encode(digest).decode("ascii")
        members.append(f"{algo}=:{b64}:")
        details[algo] = {"base64": b64, "hex": digest.hex(), "byte_length": expected_len}

    header_value = ", ".join(members)
    return {
        "header_name": header_name,
        "header_value": header_value,
        "full_header": f"{header_name}: {header_value}",
        "payload_bytes": len(payload),
        "digests": details,
    }


def _verify_content_digest(args: dict[str, Any]) -> dict[str, Any]:
    payload = _decode_body(args)
    header = args.get("header")
    if not isinstance(header, str):
        raise ValueError("header must be a string")
    entries, parse_errors = _parse_dictionary(header)
    checks: list[dict[str, Any]] = []
    any_verified = False
    any_mismatch = False

    for entry in entries:
        algo = entry["algorithm"]
        if not entry["valid_base64"]:
            checks.append({"algorithm": algo, "status": "invalid_base64"})
            any_mismatch = True
            continue
        if algo not in _SUPPORTED_ALGOS:
            checks.append({"algorithm": algo, "status": "unsupported"})
            continue
        fn, expected_len = _SUPPORTED_ALGOS[algo]
        actual_bytes = fn(payload).digest()
        actual_b64 = base64.b64encode(actual_bytes).decode("ascii")
        if entry["byte_length"] != expected_len:
            checks.append({"algorithm": algo, "status": "length_mismatch", "expected_bytes": expected_len, "actual_bytes": entry["byte_length"]})
            any_mismatch = True
            continue
        matched = hmac.compare_digest(actual_b64, entry["base64"])
        if matched:
            any_verified = True
            checks.append({"algorithm": algo, "status": "verified"})
        else:
            any_mismatch = True
            checks.append({"algorithm": algo, "status": "digest_mismatch", "expected_base64": actual_b64, "received_base64": entry["base64"]})

    return {
        "verified": any_verified and not any_mismatch and len(parse_errors) == 0,
        "payload_bytes": len(payload),
        "checks": checks,
        "parse_errors": parse_errors,
    }


def _negotiate_want_digest(args: dict[str, Any]) -> dict[str, Any]:
    want_header = args.get("want_header")
    if not isinstance(want_header, str):
        raise ValueError("want_header must be a string")
    raw_supported = args.get("supported") or ["sha-512", "sha-256"]
    if not isinstance(raw_supported, list):
        raise ValueError("supported must be a list of strings")
    supported = {str(a).strip().lower() for a in raw_supported}

    preferences: list[dict[str, Any]] = []
    errors: list[str] = []
    for part in want_header.split(","):
        raw = part.strip()
        if not raw:
            continue
        match = _WANT_ENTRY_RE.match(raw)
        if not match:
            errors.append(f"Invalid Want-Content-Digest member: {raw}")
            continue
        algo = match.group(1).lower()
        weight = int(match.group(2))
        if weight < 0 or weight > 10:
            errors.append(f"Preference weight out of range (0..10) for '{algo}': {weight}")
            continue
        preferences.append({"algorithm": algo, "weight": weight, "supported": algo in supported})

    candidates = [p for p in preferences if p["supported"] and p["weight"] > 0]
    candidates.sort(key=lambda item: (-item["weight"], 0 if item["algorithm"] == "sha-512" else 1))
    selected = candidates[0]["algorithm"] if candidates else None
    return {
        "selected": selected,
        "preferences": preferences,
        "errors": errors,
    }


def _audit_digest_header(args: dict[str, Any]) -> dict[str, Any]:
    header = args.get("header")
    if not isinstance(header, str):
        raise ValueError("header must be a string")
    entries, parse_errors = _parse_dictionary(header)
    findings: list[dict[str, Any]] = []
    penalty = 0

    for err in parse_errors:
        findings.append({"code": err["code"], "severity": "high", "message": err["message"]})
        penalty += 20

    has_strong = False
    for entry in entries:
        algo = entry["algorithm"]
        if algo in _WEAK_ALGOS:
            findings.append({"code": "weak_digest_algorithm", "severity": "high", "algorithm": algo, "message": f"Weak or deprecated algorithm '{algo}' is disallowed by RFC 9530."})
            penalty += 30
        elif algo in _SUPPORTED_ALGOS:
            has_strong = True
            _, expected_len = _SUPPORTED_ALGOS[algo]
            if entry["valid_base64"] and entry["byte_length"] != expected_len:
                findings.append({"code": "digest_length_mismatch", "severity": "high", "algorithm": algo, "message": f"Expected {expected_len} bytes for '{algo}', got {entry['byte_length']}."})
                penalty += 25
        else:
            findings.append({"code": "unrecognized_algorithm", "severity": "low", "algorithm": algo, "message": f"Algorithm '{algo}' is not in the standard sha-256/sha-512 set."})
            penalty += 6

    if entries and not has_strong:
        findings.append({"code": "no_strong_algorithm", "severity": "high", "message": "Include sha-256 or sha-512 for RFC 9530 integrity protection."})
        penalty += 20

    return {
        "entry_count": len(entries),
        "score": max(0, 100 - penalty),
        "finding_count": len(findings),
        "findings": findings,
    }


_HANDLERS = {
    "parse_digest_header": _parse_digest_header,
    "generate_digest_header": _generate_digest_header,
    "verify_content_digest": _verify_content_digest,
    "negotiate_want_digest": _negotiate_want_digest,
    "audit_digest_header": _audit_digest_header,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        result = handler(args)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline RFC 9530 HTTP Digest header verifier.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool <name>"}))
        return 1
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
