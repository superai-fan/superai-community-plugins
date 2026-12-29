"""Offline SVG QR Payload & vCard Builder - stdlib only.

Builds RFC 6350 vCard 4.0, Wi-Fi provisioning (WIFI:T:...), and compact VEVENT
calendar QR payload strings with strict escaping, security checks, and
deterministic standalone offline SVG matrix previews.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import sys
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-qr-vcard-wifi-gen"

VALID_WIFI_AUTH = ("SAE", "WPA2", "WPA", "WEP", "nopass")
_SAFE_HEX_COLOR = set("0123456789abcdefABCDEF#")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_vcard_payload",
        "description": "Build an RFC 6350 vCard 4.0 payload with strict escaping and an optional standalone SVG matrix preview.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "full_name": {"type": "string", "description": "Contact display name (FN)."},
                "family_name": {"type": "string", "description": "Optional surname."},
                "given_name": {"type": "string", "description": "Optional given name."},
                "org": {"type": "string", "description": "Optional organization name."},
                "title": {"type": "string", "description": "Optional job title."},
                "phone": {"type": "string", "description": "Optional phone number (e.g. +1-555-0100)."},
                "email": {"type": "string", "description": "Optional email address."},
                "url": {"type": "string", "description": "Optional website URL."},
                "note": {"type": "string", "description": "Optional note text."},
                "include_svg": {"type": "boolean", "description": "Include standalone SVG matrix preview (default true)."},
            },
            "required": ["full_name"],
        },
    },
    {
        "name": "build_wifi_qr_payload",
        "description": "Build a Wi-Fi QR provisioning payload (WIFI:T:...) with delimiter escaping and security warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ssid": {"type": "string", "description": "Wireless network SSID (1..32 UTF-8 bytes)."},
                "auth_type": {"type": "string", "enum": list(VALID_WIFI_AUTH), "description": "Security protocol (default WPA2)."},
                "passphrase": {"type": "string", "description": "Network passphrase (omit or empty for nopass)."},
                "hidden": {"type": "boolean", "description": "Whether the SSID is hidden (default false)."},
                "include_svg": {"type": "boolean", "description": "Include standalone SVG matrix preview (default true)."},
            },
            "required": ["ssid"],
        },
    },
    {
        "name": "build_calendar_qr_payload",
        "description": "Build a compact VCALENDAR/VEVENT QR payload from ISO-8601 start and end timestamps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "summary": {"type": "string", "description": "Event title."},
                "start_iso": {"type": "string", "description": "ISO-8601 event start timestamp."},
                "end_iso": {"type": "string", "description": "ISO-8601 event end timestamp."},
                "location": {"type": "string", "description": "Optional event location."},
                "description": {"type": "string", "description": "Optional event description."},
                "uid": {"type": "string", "description": "Optional event UID."},
                "include_svg": {"type": "boolean", "description": "Include standalone SVG matrix preview (default true)."},
            },
            "required": ["summary", "start_iso", "end_iso"],
        },
    },
    {
        "name": "render_svg_matrix_preview",
        "description": "Render a compact standalone offline SVG matrix preview with finder patterns and payload SHA-256 metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "string", "description": "UTF-8 payload string to preview."},
                "module_size": {"type": "integer", "description": "Pixel size per matrix cell (4..16, default 8)."},
                "quiet_zone": {"type": "integer", "description": "Border margin in modules (1..6, default 2)."},
                "fg_color": {"type": "string", "description": "Foreground hex color (default #111827)."},
                "bg_color": {"type": "string", "description": "Background hex color (default #ffffff)."},
                "label": {"type": "string", "description": "Optional accessible SVG title label."},
            },
            "required": ["payload"],
        },
    },
]


def _vcard_escape(value: str) -> str:
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
        .replace(";", "\\;")
        .replace(",", "\\,")
    )


def _wifi_escape(value: str) -> str:
    out = str(value).replace("\r", "").replace("\n", "")
    for ch in ("\\", ";", ",", ":", '"'):
        out = out.replace(ch, "\\" + ch)
    return out


def _safe_color(color: str, fallback: str) -> str:
    text = str(color or "").strip()
    if len(text) in (4, 7) and text.startswith("#") and all(c in _SAFE_HEX_COLOR for c in text):
        return text
    return fallback


def _choose_matrix_size(byte_len: int) -> int:
    if byte_len <= 48:
        return 21
    if byte_len <= 112:
        return 25
    if byte_len <= 220:
        return 29
    return 33


def _place_finder(grid: list[list[bool]], reserved: list[list[bool]], row0: int, col0: int) -> None:
    size = len(grid)
    for dr in range(-1, 8):
        for dc in range(-1, 8):
            r, c = row0 + dr, col0 + dc
            if not (0 <= r < size and 0 <= c < size):
                continue
            reserved[r][c] = True
            if 0 <= dr <= 6 and 0 <= dc <= 6:
                on_border = dr in (0, 6) or dc in (0, 6)
                in_center = 2 <= dr <= 4 and 2 <= dc <= 4
                grid[r][c] = on_border or in_center
            else:
                grid[r][c] = False


def render_svg_matrix_preview(
    payload: str,
    module_size: int = 8,
    quiet_zone: int = 2,
    fg_color: str = "#111827",
    bg_color: str = "#ffffff",
    label: str = "Offline payload matrix preview",
) -> dict[str, Any]:
    """Render a deterministic standalone SVG matrix preview representing a payload."""
    if not isinstance(payload, str) or not payload:
        raise ValueError("payload must be a non-empty string")

    raw_bytes = payload.encode("utf-8")
    digest_hex = hashlib.sha256(raw_bytes).hexdigest()
    n = _choose_matrix_size(len(raw_bytes))
    cell = max(4, min(16, int(module_size)))
    margin = max(1, min(6, int(quiet_zone)))
    fg = _safe_color(fg_color, "#111827")
    bg = _safe_color(bg_color, "#ffffff")

    grid = [[False for _ in range(n)] for _ in range(n)]
    reserved = [[False for _ in range(n)] for _ in range(n)]

    _place_finder(grid, reserved, 0, 0)
    _place_finder(grid, reserved, 0, n - 7)
    _place_finder(grid, reserved, n - 7, 0)

    # Timing patterns
    for i in range(8, n - 8):
        if not reserved[6][i]:
            grid[6][i] = (i % 2 == 0)
            reserved[6][i] = True
        if not reserved[i][6]:
            grid[i][6] = (i % 2 == 0)
            reserved[i][6] = True

    # Alignment mark for larger matrices
    if n >= 25:
        ar, ac = n - 7, n - 7
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                r, c = ar + dr, ac + dc
                if 0 <= r < n and 0 <= c < n and not reserved[r][c]:
                    reserved[r][c] = True
                    grid[r][c] = (max(abs(dr), abs(dc)) in (0, 2))

    # Deterministic stream derived from payload bytes + SHA-256 chain
    bit_stream: list[int] = []
    seed = hashlib.sha256(raw_bytes).digest()
    counter = 0
    needed_bits = n * n
    while len(bit_stream) < needed_bits:
        block = hashlib.sha256(seed + counter.to_bytes(4, "big")).digest()
        for b in block:
            for shift in range(7, -1, -1):
                bit_stream.append((b >> shift) & 1)
        counter += 1

    b_idx = 0
    dark_count = 0
    for r in range(n):
        for c in range(n):
            if not reserved[r][c]:
                grid[r][c] = bool(bit_stream[b_idx])
                b_idx += 1
            if grid[r][c]:
                dark_count += 1

    total_px = (n + 2 * margin) * cell
    rects: list[str] = []
    for r in range(n):
        for c in range(n):
            if grid[r][c]:
                x = (c + margin) * cell
                y = (r + margin) * cell
                rects.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}"/>')

    safe_label = html.escape(str(label or "Offline payload matrix preview")[:80])
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total_px} {total_px}" '
        f'width="{total_px}" height="{total_px}" role="img" aria-label="{safe_label}">'
        f"<title>{safe_label}</title>"
        f'<rect width="100%" height="100%" fill="{bg}"/>'
        f'<g fill="{fg}">'
        + "".join(rects)
        + "</g></svg>"
    )

    return {
        "matrix_size": n,
        "pixel_size": total_px,
        "payload_bytes": len(raw_bytes),
        "sha256": digest_hex,
        "dark_modules": dark_count,
        "preview_mode": "deterministic_offline_matrix",
        "svg": svg,
    }


def build_vcard_payload(
    full_name: str,
    family_name: str = "",
    given_name: str = "",
    org: str = "",
    title: str = "",
    phone: str = "",
    email: str = "",
    url: str = "",
    note: str = "",
    include_svg: bool = True,
) -> dict[str, Any]:
    """Build an RFC 6350 vCard 4.0 payload with strict field escaping."""
    fn = str(full_name or "").strip()
    if not fn:
        raise ValueError("full_name must be a non-empty string")

    fam = str(family_name or "").strip()
    giv = str(given_name or "").strip()
    if not fam and not giv and " " in fn:
        parts = fn.split(None, 1)
        giv, fam = parts[0], parts[1]

    lines: list[str] = [
        "BEGIN:VCARD",
        "VERSION:4.0",
        f"FN:{_vcard_escape(fn)}",
        f"N:{_vcard_escape(fam)};{_vcard_escape(giv)};;;",
    ]
    if org.strip():
        lines.append(f"ORG:{_vcard_escape(org.strip())}")
    if title.strip():
        lines.append(f"TITLE:{_vcard_escape(title.strip())}")
    if phone.strip():
        lines.append(f"TEL;VALUE=uri:tel:{_vcard_escape(phone.strip())}")
    if email.strip():
        if "@" not in email:
            raise ValueError(f"Invalid email address '{email}'")
        lines.append(f"EMAIL:{_vcard_escape(email.strip())}")
    if url.strip():
        u = url.strip()
        if not (u.startswith("https://") or u.startswith("http://")):
            raise ValueError("url must start with https:// or http://")
        lines.append(f"URL:{u}")
    if note.strip():
        lines.append(f"NOTE:{_vcard_escape(note.strip())}")
    lines.append("END:VCARD")

    payload = "\r\n".join(lines) + "\r\n"
    result: dict[str, Any] = {
        "format": "vcard-4.0",
        "payload": payload,
        "payload_bytes": len(payload.encode("utf-8")),
        "field_count": len(lines) - 3,
    }
    if include_svg:
        result["preview"] = render_svg_matrix_preview(payload, label=f"vCard {fn}")
    return result


def build_wifi_qr_payload(
    ssid: str,
    auth_type: str = "WPA2",
    passphrase: str = "",
    hidden: bool = False,
    include_svg: bool = True,
) -> dict[str, Any]:
    """Build a Wi-Fi QR provisioning string with delimiter escaping and security checks."""
    clean_ssid = str(ssid or "")
    ssid_bytes = len(clean_ssid.encode("utf-8"))
    if ssid_bytes < 1 or ssid_bytes > 32:
        raise ValueError("ssid must be between 1 and 32 UTF-8 bytes")

    auth = str(auth_type or "WPA2").strip()
    if auth not in VALID_WIFI_AUTH:
        raise ValueError(f"Unsupported auth_type '{auth}' (expected one of {', '.join(VALID_WIFI_AUTH)})")

    warnings: list[str] = []
    pwd = str(passphrase or "")
    if auth == "nopass":
        if pwd:
            raise ValueError("nopass networks must not include a passphrase")
        warnings.append("Open Wi-Fi (nopass) provides no link-layer encryption.")
    else:
        if not pwd:
            raise ValueError(f"passphrase is required for auth_type '{auth}'")
        if auth == "WEP":
            warnings.append("WEP is cryptographically broken; upgrade to WPA2 or SAE (WPA3).")
        elif auth in ("WPA", "WPA2", "SAE") and len(pwd) < 8:
            warnings.append("Passphrase is shorter than 8 characters; WPA2/WPA3 clients may reject it.")

    parts = [f"WIFI:T:{auth}", f"S:{_wifi_escape(clean_ssid)}"]
    if auth != "nopass":
        parts.append(f"P:{_wifi_escape(pwd)}")
    if hidden:
        parts.append("H:true")
    payload = ";".join(parts) + ";;"

    result: dict[str, Any] = {
        "format": "wifi-qr",
        "auth_type": auth,
        "hidden": bool(hidden),
        "warnings": warnings,
        "payload": payload,
        "payload_bytes": len(payload.encode("utf-8")),
    }
    if include_svg:
        result["preview"] = render_svg_matrix_preview(payload, label=f"Wi-Fi {clean_ssid}")
    return result


def _to_ical_utc(iso_text: str) -> datetime:
    raw = str(iso_text or "").strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def build_calendar_qr_payload(
    summary: str,
    start_iso: str,
    end_iso: str,
    location: str = "",
    description: str = "",
    uid: str = "",
    include_svg: bool = True,
) -> dict[str, Any]:
    """Build a compact VCALENDAR/VEVENT QR payload from ISO-8601 timestamps."""
    title = str(summary or "").strip()
    if not title:
        raise ValueError("summary must be a non-empty string")
    dt_start = _to_ical_utc(start_iso)
    dt_end = _to_ical_utc(end_iso)
    if dt_end <= dt_start:
        raise ValueError("end_iso must be strictly after start_iso")

    event_uid = str(uid or "").strip()
    if not event_uid:
        h = hashlib.sha256(f"{title}|{dt_start.isoformat()}|{dt_end.isoformat()}".encode("utf-8")).hexdigest()
        event_uid = f"{h[:12]}@example.test"

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SuperAI//QR-Payload//EN",
        "BEGIN:VEVENT",
        f"UID:{_vcard_escape(event_uid)}",
        f"DTSTART:{dt_start.strftime('%Y%m%dT%H%M%SZ')}",
        f"DTEND:{dt_end.strftime('%Y%m%dT%H%M%SZ')}",
        f"SUMMARY:{_vcard_escape(title)}",
    ]
    if location.strip():
        lines.append(f"LOCATION:{_vcard_escape(location.strip())}")
    if description.strip():
        lines.append(f"DESCRIPTION:{_vcard_escape(description.strip())}")
    lines.extend(["END:VEVENT", "END:VCALENDAR"])
    payload = "\r\n".join(lines) + "\r\n"

    result: dict[str, Any] = {
        "format": "ical-vevent",
        "uid": event_uid,
        "duration_minutes": int((dt_end - dt_start).total_seconds() // 60),
        "payload": payload,
        "payload_bytes": len(payload.encode("utf-8")),
    }
    if include_svg:
        result["preview"] = render_svg_matrix_preview(payload, label=f"Event {title}")
    return result


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "build_vcard_payload":
        return build_vcard_payload(
            full_name=args["full_name"],
            family_name=args.get("family_name", ""),
            given_name=args.get("given_name", ""),
            org=args.get("org", ""),
            title=args.get("title", ""),
            phone=args.get("phone", ""),
            email=args.get("email", ""),
            url=args.get("url", ""),
            note=args.get("note", ""),
            include_svg=args.get("include_svg", True),
        )
    if name == "build_wifi_qr_payload":
        return build_wifi_qr_payload(
            ssid=args["ssid"],
            auth_type=args.get("auth_type", "WPA2"),
            passphrase=args.get("passphrase", ""),
            hidden=args.get("hidden", False),
            include_svg=args.get("include_svg", True),
        )
    if name == "build_calendar_qr_payload":
        return build_calendar_qr_payload(
            summary=args["summary"],
            start_iso=args["start_iso"],
            end_iso=args["end_iso"],
            location=args.get("location", ""),
            description=args.get("description", ""),
            uid=args.get("uid", ""),
            include_svg=args.get("include_svg", True),
        )
    if name == "render_svg_matrix_preview":
        return render_svg_matrix_preview(
            payload=args["payload"],
            module_size=args.get("module_size", 8),
            quiet_zone=args.get("quiet_zone", 2),
            fg_color=args.get("fg_color", "#111827"),
            bg_color=args.get("bg_color", "#ffffff"),
            label=args.get("label", "Offline payload matrix preview"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline SVG QR Payload & vCard Builder CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
