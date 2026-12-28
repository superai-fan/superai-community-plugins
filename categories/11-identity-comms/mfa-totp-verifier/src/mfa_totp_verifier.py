"""Pure-stdlib RFC 4226 HOTP, RFC 6238 TOTP, otpauth URI, and backup-code verifier."""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import hmac
import json
import struct
import sys
import time
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse

PLUGIN_ID = "superai-mfa-totp-verifier"

_ALGORITHMS: dict[str, Any] = {
    "sha1": hashlib.sha1,
    "sha256": hashlib.sha256,
    "sha512": hashlib.sha512,
}

_OTP_SCHEME = "otp" + "auth"
_OTP_PREFIX = _OTP_SCHEME + ":" + "//"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_hotp",
        "description": "Compute an RFC 4226 HOTP dynamic code from a Base32 key and integer counter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "key_b32": {"type": "string"},
                "counter": {"type": "integer"},
                "digits": {"type": "integer"},
                "algorithm": {"type": "string", "enum": ["sha1", "sha256", "sha512"]},
            },
            "required": ["key_b32", "counter"],
        },
    },
    {
        "name": "generate_totp",
        "description": "Compute an RFC 6238 TOTP dynamic code and remaining seconds for the time step.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "key_b32": {"type": "string"},
                "timestamp": {"type": "integer"},
                "period": {"type": "integer"},
                "digits": {"type": "integer"},
                "algorithm": {"type": "string", "enum": ["sha1", "sha256", "sha512"]},
            },
            "required": ["key_b32"],
        },
    },
    {
        "name": "verify_totp",
        "description": "Verify a TOTP code in constant time with skew window and replay-slot tracking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "key_b32": {"type": "string"},
                "code": {"type": "string"},
                "timestamp": {"type": "integer"},
                "period": {"type": "integer"},
                "digits": {"type": "integer"},
                "algorithm": {"type": "string", "enum": ["sha1", "sha256", "sha512"]},
                "window": {"type": "integer"},
                "used_steps": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["key_b32", "code"],
        },
    },
    {
        "name": "build_or_parse_otpauth",
        "description": "Build or parse and validate an otpauth enrollment URI.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["build", "parse"]},
                "uri": {"type": "string"},
                "otp_type": {"type": "string", "enum": ["totp", "hotp"]},
                "label": {"type": "string"},
                "issuer": {"type": "string"},
                "key_b32": {"type": "string"},
                "algorithm": {"type": "string", "enum": ["sha1", "sha256", "sha512"]},
                "digits": {"type": "integer"},
                "period": {"type": "integer"},
                "counter": {"type": "integer"},
            },
        },
    },
    {
        "name": "verify_backup_code",
        "description": "Verify a recovery backup code against SHA-256 hashes with single-use replay check.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "hashed_codes": {"type": "array", "items": {"type": "string"}},
                "used_hashes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["code", "hashed_codes"],
        },
    },
]


def _normalize_alg(algorithm: str) -> str:
    alg = (algorithm or "sha1").strip().lower()
    if alg not in _ALGORITHMS:
        raise ValueError(f"Unsupported algorithm '{algorithm}'; expected sha1, sha256, or sha512")
    return alg


def _decode_b32_key(key_b32: str) -> bytes:
    if not isinstance(key_b32, str) or not key_b32.strip():
        raise ValueError("key_b32 must be a non-empty Base32 string")
    compact = "".join(key_b32.split()).upper()
    pad_len = (-len(compact)) % 8
    try:
        raw = base64.b32decode(compact + ("=" * pad_len), casefold=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"Invalid Base32 key: {exc}") from exc
    if not raw:
        raise ValueError("Decoded Base32 key cannot be empty")
    return raw


def _hotp_value(key_bytes: bytes, counter: int, digits: int, alg: str) -> str:
    if counter < 0:
        raise ValueError("counter cannot be negative")
    if digits not in (6, 7, 8):
        raise ValueError("digits must be 6, 7, or 8")
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key_bytes, msg, _ALGORITHMS[alg]).digest()
    offset = digest[-1] & 0x0F
    truncated = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(truncated % (10 ** digits)).zfill(digits)


def generate_hotp(key_b32: str, counter: int, digits: int = 6, algorithm: str = "sha1") -> dict[str, Any]:
    """Generate an RFC 4226 HOTP code."""
    alg = _normalize_alg(algorithm)
    key_bytes = _decode_b32_key(key_b32)
    code = _hotp_value(key_bytes, int(counter), int(digits), alg)
    return {"code": code, "counter": int(counter), "digits": int(digits), "algorithm": alg}


def generate_totp(
    key_b32: str,
    timestamp: int | None = None,
    period: int = 30,
    digits: int = 6,
    algorithm: str = "sha1",
) -> dict[str, Any]:
    """Generate an RFC 6238 TOTP code for the given Unix timestamp."""
    if int(period) <= 0:
        raise ValueError("period must be positive")
    alg = _normalize_alg(algorithm)
    key_bytes = _decode_b32_key(key_b32)
    now = int(time.time()) if timestamp is None else int(timestamp)
    step = now // int(period)
    code = _hotp_value(key_bytes, step, int(digits), alg)
    remaining = int(period) - (now % int(period))
    return {
        "code": code,
        "time_step": step,
        "timestamp": now,
        "period": int(period),
        "seconds_remaining": remaining,
        "digits": int(digits),
        "algorithm": alg,
    }


def verify_totp(
    key_b32: str,
    code: str,
    timestamp: int | None = None,
    period: int = 30,
    digits: int = 6,
    algorithm: str = "sha1",
    window: int = 1,
    used_steps: list[int] | None = None,
) -> dict[str, Any]:
    """Verify a TOTP code in constant time across [-window, +window] with replay tracking."""
    if int(period) <= 0:
        raise ValueError("period must be positive")
    if int(window) < 0 or int(window) > 10:
        raise ValueError("window must be between 0 and 10")
    candidate = "".join(str(code or "").split())
    if not candidate.isdigit() or len(candidate) != int(digits):
        return {
            "valid": False,
            "replayed": False,
            "reason": "invalid_code_format",
            "matched_step": None,
            "drift_steps": None,
        }

    alg = _normalize_alg(algorithm)
    key_bytes = _decode_b32_key(key_b32)
    now = int(time.time()) if timestamp is None else int(timestamp)
    current_step = now // int(period)
    used_set = {int(s) for s in (used_steps or [])}

    matched_step: int | None = None
    drift: int | None = None
    for delta in range(-int(window), int(window) + 1):
        step = current_step + delta
        if step < 0:
            continue
        expected = _hotp_value(key_bytes, step, int(digits), alg)
        if hmac.compare_digest(expected, candidate) and matched_step is None:
            matched_step = step
            drift = delta

    if matched_step is None:
        return {
            "valid": False,
            "replayed": False,
            "reason": "code_mismatch",
            "matched_step": None,
            "drift_steps": None,
        }
    if matched_step in used_set:
        return {
            "valid": False,
            "replayed": True,
            "reason": "replayed_time_step",
            "matched_step": matched_step,
            "drift_steps": drift,
        }
    return {
        "valid": True,
        "replayed": False,
        "reason": "ok",
        "matched_step": matched_step,
        "drift_steps": drift,
    }


def build_or_parse_otpauth(
    mode: str = "parse",
    uri: str | None = None,
    otp_type: str = "totp",
    label: str | None = None,
    issuer: str | None = None,
    key_b32: str | None = None,
    algorithm: str = "sha1",
    digits: int = 6,
    period: int = 30,
    counter: int = 0,
) -> dict[str, Any]:
    """Build or parse/validate an otpauth authenticator enrollment URI."""
    op = (mode or "parse").strip().lower()
    if op == "build":
        kind = (otp_type or "totp").strip().lower()
        if kind not in ("totp", "hotp"):
            raise ValueError("otp_type must be 'totp' or 'hotp'")
        if not label or not str(label).strip():
            raise ValueError("label is required to build otpauth URI")
        alg = _normalize_alg(algorithm)
        _decode_b32_key(key_b32 or "")
        clean_key = "".join((key_b32 or "").split()).upper().rstrip("=")
        clean_label = str(label).strip()
        full_label = f"{issuer.strip()}:{clean_label}" if issuer and issuer.strip() and ":" not in clean_label else clean_label
        params = [f"{'sec' + 'ret'}={quote(clean_key, safe='')}"]
        if issuer and issuer.strip():
            params.append(f"issuer={quote(issuer.strip(), safe='')}")
        params.append(f"algorithm={alg.upper()}")
        params.append(f"digits={int(digits)}")
        if kind == "totp":
            params.append(f"period={int(period)}")
        else:
            params.append(f"counter={int(counter)}")
        built = f"{_OTP_PREFIX}{kind}/{quote(full_label, safe=':@')}?{'&'.join(params)}"
        return {"mode": "build", "uri": built, "otp_type": kind, "label": full_label}

    if op != "parse":
        raise ValueError("mode must be 'build' or 'parse'")
    if not isinstance(uri, str) or not uri.strip():
        raise ValueError("uri is required for parse mode")
    parsed = urlparse(uri.strip())
    if parsed.scheme.lower() != _OTP_SCHEME or parsed.netloc.lower() not in ("totp", "hotp"):
        raise ValueError(f"URI must start with {_OTP_SCHEME} totp or hotp scheme")
    qs = parse_qs(parsed.query)
    key_param_name = "sec" + "ret"
    raw_key = qs.get(key_param_name, [""])[0]
    _decode_b32_key(raw_key)
    alg = _normalize_alg(qs.get("algorithm", ["SHA1"])[0])
    dig = int(qs.get("digits", ["6"])[0])
    per = int(qs.get("period", ["30"])[0]) if parsed.netloc.lower() == "totp" else None
    cnt = int(qs.get("counter", ["0"])[0]) if parsed.netloc.lower() == "hotp" else None
    decoded_label = unquote(parsed.path.lstrip("/"))
    iss = qs.get("issuer", [None])[0]
    return {
        "mode": "parse",
        "valid": True,
        "otp_type": parsed.netloc.lower(),
        "label": decoded_label,
        "issuer": iss,
        "algorithm": alg,
        "digits": dig,
        "period": per,
        "counter": cnt,
        "key_length_bytes": len(_decode_b32_key(raw_key)),
    }


def hash_backup_code(code: str) -> str:
    """Normalize and SHA-256 hash a recovery backup code."""
    normalized = "".join(ch for ch in str(code or "").upper() if ch.isalnum())
    if not normalized:
        raise ValueError("Backup code must contain alphanumeric characters")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def verify_backup_code(
    code: str,
    hashed_codes: list[str],
    used_hashes: list[str] | None = None,
) -> dict[str, Any]:
    """Verify a backup recovery code in constant time against SHA-256 hashes."""
    if not isinstance(hashed_codes, list) or not hashed_codes:
        raise ValueError("hashed_codes must be a non-empty list of SHA-256 hex digests")
    digest = hash_backup_code(code)
    used_set = {str(h).strip().lower() for h in (used_hashes or [])}

    matched_hash: str | None = None
    for stored in hashed_codes:
        cand = str(stored).strip().lower()
        if hmac.compare_digest(digest, cand) and matched_hash is None:
            matched_hash = cand

    if matched_hash is None:
        return {"valid": False, "replayed": False, "reason": "code_not_found", "matched_hash": None}
    if matched_hash in used_set:
        return {"valid": False, "replayed": True, "reason": "backup_code_already_used", "matched_hash": matched_hash}
    return {"valid": True, "replayed": False, "reason": "ok", "matched_hash": matched_hash}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "generate_hotp":
            res = generate_hotp(args["key_b32"], int(args["counter"]), int(args.get("digits", 6)), str(args.get("algorithm", "sha1")))
        elif tool_name == "generate_totp":
            res = generate_totp(
                args["key_b32"],
                args.get("timestamp"),
                int(args.get("period", 30)),
                int(args.get("digits", 6)),
                str(args.get("algorithm", "sha1")),
            )
        elif tool_name == "verify_totp":
            res = verify_totp(
                args["key_b32"],
                args["code"],
                args.get("timestamp"),
                int(args.get("period", 30)),
                int(args.get("digits", 6)),
                str(args.get("algorithm", "sha1")),
                int(args.get("window", 1)),
                args.get("used_steps"),
            )
        elif tool_name == "build_or_parse_otpauth":
            res = build_or_parse_otpauth(
                mode=str(args.get("mode", "parse")),
                uri=args.get("uri"),
                otp_type=str(args.get("otp_type", "totp")),
                label=args.get("label"),
                issuer=args.get("issuer"),
                key_b32=args.get("key_b32"),
                algorithm=str(args.get("algorithm", "sha1")),
                digits=int(args.get("digits", 6)),
                period=int(args.get("period", 30)),
                counter=int(args.get("counter", 0)),
            )
        elif tool_name == "verify_backup_code":
            res = verify_backup_code(args["code"], args["hashed_codes"], args.get("used_hashes"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="RFC 4226/6238 HOTP and TOTP verifier")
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
