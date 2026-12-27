#!/usr/bin/env python3
"""Offline mobile remote-control dashboard, inline SVG QR code, and pairing-token validator.

Pure Python 3.12 stdlib. No sockets, no HTTP servers, no external assets, no hardcoded LAN IPs.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import html
import json
import secrets
import sys
import time
from typing import Any
from urllib.parse import quote, urlparse

PLUGIN_ID = "superai-lan-qr-remote-ui"

# QR ECC Level L version capacities (version -> (size, data_codewords, ec_codewords, align_centers))
_QR_SPECS: dict[int, tuple[int, int, int, tuple[int, ...]]] = {
    1: (21, 19, 7, ()),
    2: (25, 34, 10, (6, 18)),
    3: (29, 55, 15, (6, 22)),
    4: (33, 80, 20, (6, 26)),
    5: (37, 108, 26, (6, 30)),
    6: (41, 136, 18, (6, 34)),  # note: v6 ECC-L has 2 blocks of 68 data + 18 ec
}

# Build GF(256) log/exp tables with primitive polynomial 0x11d.
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_val = 1
for _i in range(255):
    _GF_EXP[_i] = _val
    _GF_LOG[_val] = _i
    _val <<= 1
    if _val & 0x100:
        _val ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        root = _GF_EXP[i]
        nxt = [0] * (len(poly) + 1)
        for j, coef in enumerate(poly):
            nxt[j] ^= coef
            nxt[j + 1] ^= _gf_mul(coef, root)
        poly = nxt
    return poly


def _rs_remainder(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_generator(ec_len)
    buf = data + [0] * ec_len
    for i in range(len(data)):
        factor = buf[i]
        if factor != 0:
            for j, coef in enumerate(gen):
                buf[i + j] ^= _gf_mul(coef, factor)
    return buf[len(data):]


def _select_qr_version(byte_len: int) -> int:
    for ver in range(1, 7):
        _, data_cw, _, _ = _QR_SPECS[ver]
        # 4-bit mode + 8-bit length + byte_len*8
        if byte_len + 2 <= data_cw:
            return ver
    raise ValueError(f"Payload too long for offline QR generator ({byte_len} bytes; max 134)")


def _encode_qr_codewords(payload: bytes, version: int) -> list[int]:
    _, data_cw, ec_cw, _ = _QR_SPECS[version]
    bits: list[int] = []

    def push(value: int, width: int) -> None:
        for shift in range(width - 1, -1, -1):
            bits.append((value >> shift) & 1)

    push(0b0100, 4)  # Byte mode
    push(len(payload), 8)
    for b in payload:
        push(b, 8)

    max_bits = data_cw * 8
    terminator = min(4, max_bits - len(bits))
    push(0, terminator)
    while len(bits) % 8 != 0:
        bits.append(0)

    data: list[int] = []
    for i in range(0, len(bits), 8):
        byte_val = 0
        for j in range(8):
            byte_val = (byte_val << 1) | bits[i + j]
        data.append(byte_val)

    pad_bytes = (0xEC, 0x11)
    idx = 0
    while len(data) < data_cw:
        data.append(pad_bytes[idx % 2])
        idx += 1

    if version == 6:
        b1, b2 = data[:68], data[68:]
        e1 = _rs_remainder(b1, ec_cw)
        e2 = _rs_remainder(b2, ec_cw)
        out: list[int] = []
        for i in range(68):
            out.append(b1[i])
            out.append(b2[i])
        for i in range(ec_cw):
            out.append(e1[i])
            out.append(e2[i])
        return out

    return data + _rs_remainder(data, ec_cw)


def _format_bits_l(mask: int) -> int:
    # ECC Level L indicator = 0b01
    data = (0b01 << 3) | mask
    rem = data << 10
    poly = 0b10100110111
    for bit in range(14, 9, -1):
        if rem & (1 << bit):
            rem ^= poly << (bit - 10)
    return ((data << 10) | rem) ^ 0b101010000010010


def _build_qr_matrix(payload_text: str) -> tuple[list[list[int]], int]:
    payload = payload_text.encode("utf-8")
    version = _select_qr_version(len(payload))
    size, _, _, aligns = _QR_SPECS[version]
    codewords = _encode_qr_codewords(payload, version)

    matrix = [[0] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]

    def set_mod(r: int, c: int, val: int) -> None:
        matrix[r][c] = val
        reserved[r][c] = True

    def place_finder(top: int, left: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if not (0 <= r < size and 0 <= c < size):
                    continue
                if 0 <= dr <= 6 and 0 <= dc <= 6:
                    dark = dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4)
                    set_mod(r, c, 1 if dark else 0)
                else:
                    set_mod(r, c, 0)

    place_finder(0, 0)
    place_finder(0, size - 7)
    place_finder(size - 7, 0)

    for r in aligns:
        for c in aligns:
            if reserved[r][c]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    dark = max(abs(dr), abs(dc)) in (0, 2)
                    set_mod(r + dr, c + dc, 1 if dark else 0)

    for i in range(8, size - 8):
        if not reserved[6][i]:
            set_mod(6, i, 1 if i % 2 == 0 else 0)
        if not reserved[i][6]:
            set_mod(i, 6, 1 if i % 2 == 0 else 0)

    # Dark module
    set_mod(4 * version + 9, 8, 1)

    # Reserve format info cells
    for i in range(9):
        if not reserved[8][i]:
            set_mod(8, i, 0)
        if not reserved[i][8]:
            set_mod(i, 8, 0)
    for i in range(8):
        if not reserved[8][size - 1 - i]:
            set_mod(8, size - 1 - i, 0)
    for i in range(7):
        if not reserved[size - 1 - i][8]:
            set_mod(size - 1 - i, 8, 0)

    # Zigzag data placement with mask 0 ((r + c) % 2 == 0)
    stream = [(cw >> shift) & 1 for cw in codewords for shift in range(7, -1, -1)]
    bit_idx = 0
    up = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if up else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not reserved[r][c]:
                    bit = stream[bit_idx] if bit_idx < len(stream) else 0
                    bit_idx += 1
                    if (r + c) % 2 == 0:
                        bit ^= 1
                    matrix[r][c] = bit
        up = not up
        col -= 2

    # Write format info for ECC-L, mask 0
    fmt = _format_bits_l(0)
    bits_fmt = [(fmt >> i) & 1 for i in range(15)]
    coords_a = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    coords_b = [
        (size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8),
        (size - 5, 8), (size - 6, 8), (size - 7, 8),
        (8, size - 8), (8, size - 7), (8, size - 6), (8, size - 5),
        (8, size - 4), (8, size - 3), (8, size - 2), (8, size - 1),
    ]
    for i, bit in enumerate(bits_fmt):
        ra, ca = coords_a[i]
        rb, cb = coords_b[i]
        matrix[ra][ca] = bit
        matrix[rb][cb] = bit

    return matrix, version


def render_qr_svg(
    payload: str,
    scale: int = 6,
    quiet_zone: int = 4,
    dark_color: str = "#111827",
    light_color: str = "#ffffff",
) -> dict[str, Any]:
    if not isinstance(payload, str) or not payload:
        raise ValueError("payload must be a non-empty string")
    if not (2 <= int(scale) <= 20):
        raise ValueError("scale must be between 2 and 20")
    if not (1 <= int(quiet_zone) <= 10):
        raise ValueError("quiet_zone must be between 1 and 10")

    matrix, version = _build_qr_matrix(payload)
    n = len(matrix)
    dim = (n + 2 * quiet_zone) * scale
    paths: list[str] = []
    for r, row in enumerate(matrix):
        for c, cell in enumerate(row):
            if cell:
                x = (c + quiet_zone) * scale
                y = (r + quiet_zone) * scale
                paths.append(f"M{x},{y}h{scale}v{scale}h-{scale}z")

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" '
        f'width="{dim}" height="{dim}" role="img" aria-label="Pairing QR Code">'
        f'<rect width="{dim}" height="{dim}" fill="{html.escape(light_color, quote=True)}"/>'
        f'<path d="{"".join(paths)}" fill="{html.escape(dark_color, quote=True)}"/>'
        f"</svg>"
    )
    return {
        "svg": svg,
        "version": version,
        "modules": n,
        "pixel_size": dim,
        "byte_length": len(payload.encode("utf-8")),
    }


def _b64u_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64u_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def _validate_endpoint(endpoint: str) -> str:
    parsed = urlparse(endpoint)
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        raise ValueError("endpoint must be a valid http:// or https:// URL")
    return endpoint


def issue_pairing_token(
    secret: str,
    endpoint: str = "https://superai.fan/plugins/lan-qr-remote-ui",
    ttl_seconds: int = 300,
    device_id: str = "",
    now_ts: int | None = None,
) -> dict[str, Any]:
    if not isinstance(secret, str) or len(secret) < 8:
        raise ValueError("secret must be at least 8 characters")
    _validate_endpoint(endpoint)
    ttl = int(ttl_seconds)
    if not (10 <= ttl <= 86400):
        raise ValueError("ttl_seconds must be between 10 and 86400")

    issued_at = int(time.time()) if now_ts is None else int(now_ts)
    expires_at = issued_at + ttl
    nonce = secrets.token_hex(6)
    claims = {"iat": issued_at, "exp": expires_at, "n": nonce}
    if device_id:
        claims["d"] = str(device_id)[:40]

    body = _b64u_encode(json.dumps(claims, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    sig = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    token = f"sp1.{body}.{_b64u_encode(sig[:16])}"
    sep = "&" if "?" in endpoint else "?"
    pairing_uri = f"{endpoint}{sep}t={quote(token, safe='')}"
    return {
        "token": token,
        "pairing_uri": pairing_uri,
        "issued_at": issued_at,
        "expires_at": expires_at,
        "ttl_seconds": ttl,
        "device_id": device_id or None,
    }


def validate_pairing_token(
    token: str,
    secret: str,
    now_ts: int | None = None,
    expected_device_id: str = "",
) -> dict[str, Any]:
    if not isinstance(token, str) or not isinstance(secret, str):
        raise ValueError("token and secret must be strings")
    parts = token.strip().split(".")
    if len(parts) != 3 or parts[0] != "sp1":
        return {"valid": False, "reason": "malformed_token"}

    body, sig_b64 = parts[1], parts[2]
    expected_sig = _b64u_encode(
        hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()[:16]
    )
    if not hmac.compare_digest(sig_b64, expected_sig):
        return {"valid": False, "reason": "invalid_signature"}

    try:
        claims = json.loads(_b64u_decode(body).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {"valid": False, "reason": "corrupt_payload"}

    now = int(time.time()) if now_ts is None else int(now_ts)
    exp = int(claims.get("exp", 0))
    iat = int(claims.get("iat", 0))
    if now > exp:
        return {"valid": False, "reason": "expired", "expired_by_seconds": now - exp, "claims": claims}
    if iat > now + 60:
        return {"valid": False, "reason": "issued_in_future", "claims": claims}
    if expected_device_id and claims.get("d") != expected_device_id:
        return {"valid": False, "reason": "device_mismatch", "claims": claims}

    return {
        "valid": True,
        "reason": "ok",
        "remaining_seconds": exp - now,
        "claims": claims,
    }


def render_remote_dashboard(
    title: str,
    services: list[dict[str, Any]],
    pairing_payload: str,
    expires_in_seconds: int = 300,
) -> dict[str, Any]:
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    if not isinstance(services, list):
        raise ValueError("services must be a list")

    qr = render_qr_svg(pairing_payload, scale=5, quiet_zone=3)
    cards_html: list[str] = []
    healthy = 0
    for svc in services:
        name = html.escape(str(svc.get("name", "service")))
        status = str(svc.get("status", "unknown")).lower()
        detail = html.escape(str(svc.get("detail", "")))
        badge_cls = "ok" if status in ("ok", "online", "healthy", "up") else "warn" if status in ("warn", "degraded") else "err"
        if badge_cls == "ok":
            healthy += 1
        cards_html.append(
            f'<article class="card"><div class="row"><strong>{name}</strong>'
            f'<span class="badge {badge_cls}">{html.escape(status.upper())}</span></div>'
            f'<p class="muted">{detail}</p></article>'
        )

    safe_title = html.escape(title.strip())
    safe_payload = html.escape(pairing_payload)
    ttl_val = max(0, int(expires_in_seconds))
    doc = (
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>{safe_title}</title>"
        "<style>"
        "body{margin:0;font-family:system-ui,-apple-system,sans-serif;background:#0f172a;color:#e2e8f0;padding:16px}"
        ".wrap{max-width:480px;margin:0 auto}"
        "h1{font-size:1.25rem;margin:0 0 12px}"
        ".qr-box{background:#1e293b;border-radius:14px;padding:16px;text-align:center;margin-bottom:14px}"
        ".qr-box svg{max-width:220px;height:auto;border-radius:8px}"
        ".card{background:#1e293b;border-radius:12px;padding:12px 14px;margin-bottom:10px}"
        ".row{display:flex;justify-content:space-between;align-items:center;gap:8px}"
        ".badge{font-size:.75rem;padding:2px 8px;border-radius:999px;font-weight:600}"
        ".ok{background:#14532d;color:#86efac}.warn{background:#78350f;color:#fde68a}.err{background:#7f1d1d;color:#fca5a5}"
        ".muted{color:#94a3b8;font-size:.85rem;margin:6px 0 0;word-break:break-all}"
        "</style></head><body><main class=\"wrap\">"
        f"<h1>{safe_title}</h1>"
        f"<section class=\"qr-box\">{qr['svg']}"
        f"<p class=\"muted\">Pairing TTL: {ttl_val}s</p>"
        f"<p class=\"muted\">{safe_payload}</p></section>"
        f"<section aria-label=\"Service Status\">{''.join(cards_html)}</section>"
        "</main></body></html>"
    )
    return {
        "html": doc,
        "service_count": len(services),
        "healthy_count": healthy,
        "qr_version": qr["version"],
        "qr_modules": qr["modules"],
        "external_assets": 0,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_pairing_qr",
        "description": "Generate an offline inline SVG QR code (ISO/IEC 18004 byte mode, ECC-L) for a pairing URI or short string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "string", "description": "Text or pairing URI (max 134 UTF-8 bytes)."},
                "scale": {"type": "integer", "minimum": 2, "maximum": 20, "default": 6},
                "quiet_zone": {"type": "integer", "minimum": 1, "maximum": 10, "default": 4},
                "dark_color": {"type": "string", "default": "#111827"},
                "light_color": {"type": "string", "default": "#ffffff"},
            },
            "required": ["payload"],
        },
    },
    {
        "name": "issue_pairing_token",
        "description": "Issue a stateless HMAC-SHA256 pairing token with TTL expiration and optional device binding.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "secret": {"type": "string", "minLength": 8},
                "endpoint": {"type": "string", "default": "https://superai.fan/plugins/lan-qr-remote-ui"},
                "ttl_seconds": {"type": "integer", "minimum": 10, "maximum": 86400, "default": 300},
                "device_id": {"type": "string", "default": ""},
                "now_ts": {"type": "integer"},
            },
            "required": ["secret"],
        },
    },
    {
        "name": "validate_pairing_token",
        "description": "Validate a pairing token's HMAC signature, TTL expiry, and optional device ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "token": {"type": "string"},
                "secret": {"type": "string"},
                "now_ts": {"type": "integer"},
                "expected_device_id": {"type": "string", "default": ""},
            },
            "required": ["token", "secret"],
        },
    },
    {
        "name": "render_remote_dashboard",
        "description": "Render a self-contained mobile remote-control HTML dashboard with inline CSS and inline SVG QR code.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "services": {"type": "array", "items": {"type": "object"}},
                "pairing_payload": {"type": "string"},
                "expires_in_seconds": {"type": "integer", "default": 300},
            },
            "required": ["title", "services", "pairing_payload"],
        },
    },
]


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "generate_pairing_qr":
            return {
                "ok": True,
                "result": render_qr_svg(
                    payload=args["payload"],
                    scale=args.get("scale", 6),
                    quiet_zone=args.get("quiet_zone", 4),
                    dark_color=args.get("dark_color", "#111827"),
                    light_color=args.get("light_color", "#ffffff"),
                ),
            }
        if tool_name == "issue_pairing_token":
            return {
                "ok": True,
                "result": issue_pairing_token(
                    secret=args["secret"],
                    endpoint=args.get("endpoint", "https://superai.fan/plugins/lan-qr-remote-ui"),
                    ttl_seconds=args.get("ttl_seconds", 300),
                    device_id=args.get("device_id", ""),
                    now_ts=args.get("now_ts"),
                ),
            }
        if tool_name == "validate_pairing_token":
            return {
                "ok": True,
                "result": validate_pairing_token(
                    token=args["token"],
                    secret=args["secret"],
                    now_ts=args.get("now_ts"),
                    expected_device_id=args.get("expected_device_id", ""),
                ),
            }
        if tool_name == "render_remote_dashboard":
            return {
                "ok": True,
                "result": render_remote_dashboard(
                    title=args["title"],
                    services=args["services"],
                    pairing_payload=args["pairing_payload"],
                    expires_in_seconds=args.get("expires_in_seconds", 300),
                ),
            }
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
