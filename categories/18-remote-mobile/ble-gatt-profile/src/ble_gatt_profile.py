"""BLE GATT Service & Characteristic Modeler - stdlib only.

Validates declarative Bluetooth LE GATT UUIDs, property/permission bitmasks,
CCCD descriptor rules, ATT MTU payload chunking, and renders Markdown specs.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ble-gatt-profile"

_UUID16_PATTERN = r"^(?:0[xX])?([0-9A-Fa-f]{4})$"
_UUID128_PATTERN = r"^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$"
_BT_BASE_SUFFIX = "-0000-1000-8000-00805f9b34fb"

PROPERTY_BITS: dict[str, int] = {
    "broadcast": 0x01,
    "read": 0x02,
    "write_no_resp": 0x04,
    "write": 0x08,
    "notify": 0x10,
    "indicate": 0x20,
    "auth_signed_writes": 0x40,
    "extended_props": 0x80,
}

VALID_PERMISSIONS = {
    "read",
    "read_encrypted",
    "read_authenticated",
    "write",
    "write_encrypted",
    "write_authenticated",
}

KNOWN_SERVICES: dict[str, str] = {
    "1800": "Generic Access",
    "1801": "Generic Attribute",
    "180a": "Device Information",
    "180d": "Heart Rate",
    "180f": "Battery Service",
    "181a": "Environmental Sensing",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_gatt_profile",
        "description": "Validate a declarative BLE GATT profile covering UUID syntax, duplicate checks, property/permission bitmasks, and CCCD rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "object", "description": "Declarative GATT profile with name and services list."},
            },
            "required": ["profile"],
        },
    },
    {
        "name": "encode_property_bitmask",
        "description": "Encode BLE characteristic property names into an integer/hex bitmask (or decode a bitmask integer).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "properties": {"type": "array", "items": {"type": "string"}, "description": "Property flag names."},
                "bitmask": {"type": "integer", "description": "Optional integer bitmask to decode (0..255)."},
            },
        },
    },
    {
        "name": "calculate_mtu_chunks",
        "description": "Calculate ATT MTU usable payload size, chunk count, and estimated transfer time for a BLE payload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload_bytes": {"type": "integer", "description": "Total payload bytes to transfer."},
                "mtu": {"type": "integer", "description": "Negotiated ATT MTU (23..517, default 247)."},
                "att_opcode_overhead": {"type": "integer", "description": "ATT header overhead bytes (default 3)."},
                "conn_interval_ms": {"type": "number", "description": "Connection interval in ms (7.5..4000, default 15.0)."},
                "packets_per_interval": {"type": "integer", "description": "Estimated packets sent per interval (default 4)."},
            },
            "required": ["payload_bytes"],
        },
    },
    {
        "name": "render_gatt_markdown",
        "description": "Render a clean Markdown specification table from a validated BLE GATT profile.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "object", "description": "Declarative GATT profile dictionary."},
            },
            "required": ["profile"],
        },
    },
]


def _normalize_uuid(raw: Any) -> tuple[str | None, str]:
    text = str(raw or "").strip()
    m16 = re.match(_UUID16_PATTERN, text)
    if m16:
        short = m16.group(1).lower()
        return f"0000{short}{_BT_BASE_SUFFIX}", "16-bit"
    if re.match(_UUID128_PATTERN, text):
        return text.lower(), "128-bit"
    return None, "invalid"


def encode_property_bitmask(
    properties: list[str] | None = None,
    bitmask: int | None = None,
) -> dict[str, Any]:
    """Encode BLE characteristic property flags to bitmask, or decode bitmask to flags."""
    if bitmask is not None:
        if isinstance(bitmask, bool) or not isinstance(bitmask, int) or not (0 <= bitmask <= 0xFF):
            raise ValueError("bitmask must be an integer in 0..255")
        flags = [name for name, bit in PROPERTY_BITS.items() if bitmask & bit]
        return {
            "bitmask": bitmask,
            "hex": f"0x{bitmask:02x}",
            "properties": flags,
            "requires_cccd": bool(bitmask & (PROPERTY_BITS["notify"] | PROPERTY_BITS["indicate"])),
        }

    if not isinstance(properties, list):
        raise ValueError("Provide either properties list or bitmask integer")

    mask = 0
    normalized: list[str] = []
    unknown: list[str] = []
    for raw in properties:
        key = str(raw).strip().lower()
        if key not in PROPERTY_BITS:
            unknown.append(key)
            continue
        bit = PROPERTY_BITS[key]
        if not (mask & bit):
            normalized.append(key)
        mask |= bit

    if unknown:
        raise ValueError(f"Unsupported property flag(s): {', '.join(unknown)}")

    return {
        "bitmask": mask,
        "hex": f"0x{mask:02x}",
        "properties": normalized,
        "requires_cccd": bool(mask & (PROPERTY_BITS["notify"] | PROPERTY_BITS["indicate"])),
    }


def validate_gatt_profile(profile: dict[str, Any]) -> dict[str, Any]:
    """Validate a declarative BLE GATT profile and return normalized metadata."""
    if not isinstance(profile, dict):
        return {"valid": False, "errors": ["profile must be an object"], "warnings": [], "services": []}

    errors: list[str] = []
    warnings: list[str] = []
    name = str(profile.get("name") or "").strip()
    if not name:
        errors.append("profile 'name' is required")

    raw_services = profile.get("services")
    if not isinstance(raw_services, list) or not raw_services:
        errors.append("profile 'services' must be a non-empty list")
        return {"valid": False, "name": name, "errors": errors, "warnings": warnings, "services": []}

    seen_service_uuids: set[str] = set()
    seen_handles: set[int] = set()
    normalized_services: list[dict[str, Any]] = []
    total_chars = 0

    for s_idx, svc in enumerate(raw_services):
        if not isinstance(svc, dict):
            errors.append(f"services[{s_idx}] must be an object")
            continue
        s_name = str(svc.get("name") or f"service-{s_idx + 1}").strip()
        s_uuid, s_kind = _normalize_uuid(svc.get("uuid"))
        if s_uuid is None:
            errors.append(f"service '{s_name}': invalid UUID '{svc.get('uuid')}'")
            continue
        if s_uuid in seen_service_uuids:
            errors.append(f"service '{s_name}': duplicate UUID '{s_uuid}'")
        seen_service_uuids.add(s_uuid)

        s_handle = svc.get("handle")
        if s_handle is not None:
            if isinstance(s_handle, bool) or not isinstance(s_handle, int) or not (1 <= s_handle <= 0xFFFF):
                errors.append(f"service '{s_name}': invalid handle {s_handle!r}")
            elif s_handle in seen_handles:
                errors.append(f"service '{s_name}': duplicate handle 0x{s_handle:04x}")
            else:
                seen_handles.add(s_handle)

        raw_chars = svc.get("characteristics")
        if not isinstance(raw_chars, list) or not raw_chars:
            warnings.append(f"service '{s_name}' has no characteristics declared")
            raw_chars = []

        seen_char_uuids: set[str] = set()
        norm_chars: list[dict[str, Any]] = []
        for c_idx, ch in enumerate(raw_chars):
            if not isinstance(ch, dict):
                errors.append(f"service '{s_name}' char[{c_idx}] must be an object")
                continue
            c_name = str(ch.get("name") or f"char-{c_idx + 1}").strip()
            c_uuid, c_kind = _normalize_uuid(ch.get("uuid"))
            if c_uuid is None:
                errors.append(f"service '{s_name}' char '{c_name}': invalid UUID '{ch.get('uuid')}'")
                continue
            if c_uuid in seen_char_uuids:
                errors.append(f"service '{s_name}' char '{c_name}': duplicate characteristic UUID '{c_uuid}'")
            seen_char_uuids.add(c_uuid)

            raw_props = ch.get("properties") or []
            try:
                enc = encode_property_bitmask(properties=list(raw_props))
            except ValueError as exc:
                errors.append(f"service '{s_name}' char '{c_name}': {exc}")
                continue

            perms = [str(p).strip().lower() for p in (ch.get("permissions") or [])]
            bad_perms = [p for p in perms if p not in VALID_PERMISSIONS]
            if bad_perms:
                errors.append(f"service '{s_name}' char '{c_name}': invalid permission(s): {', '.join(bad_perms)}")

            descriptors = [str(d).strip().lower() for d in (ch.get("descriptors") or [])]
            if enc["requires_cccd"] and not any(d in ("cccd", "2902", "0x2902") for d in descriptors):
                warnings.append(f"service '{s_name}' char '{c_name}': notify/indicate enabled without CCCD (0x2902) descriptor")

            if ("write" in enc["properties"] or "write_no_resp" in enc["properties"]) and not any("write" in p for p in perms):
                warnings.append(f"service '{s_name}' char '{c_name}': writable property without explicit write permission")

            max_len = int(ch.get("max_length", 20))
            if max_len < 1 or max_len > 512:
                errors.append(f"service '{s_name}' char '{c_name}': max_length {max_len} outside 1..512")

            total_chars += 1
            norm_chars.append(
                {
                    "name": c_name,
                    "uuid": c_uuid,
                    "uuid_kind": c_kind,
                    "properties": enc["properties"],
                    "bitmask_hex": enc["hex"],
                    "permissions": perms,
                    "descriptors": descriptors,
                    "max_length": max_len,
                }
            )

        short_code = s_uuid[4:8] if s_uuid.endswith(_BT_BASE_SUFFIX) else ""
        normalized_services.append(
            {
                "name": s_name,
                "uuid": s_uuid,
                "uuid_kind": s_kind,
                "standard_name": KNOWN_SERVICES.get(short_code, ""),
                "primary": bool(svc.get("primary", True)),
                "characteristics": norm_chars,
            }
        )

    return {
        "valid": len(errors) == 0,
        "name": name,
        "service_count": len(normalized_services),
        "characteristic_count": total_chars,
        "errors": errors,
        "warnings": warnings,
        "services": normalized_services,
    }


def calculate_mtu_chunks(
    payload_bytes: int,
    mtu: int = 247,
    att_opcode_overhead: int = 3,
    conn_interval_ms: float = 15.0,
    packets_per_interval: int = 4,
) -> dict[str, Any]:
    """Compute BLE ATT MTU chunking metrics and estimated transfer latency."""
    if isinstance(payload_bytes, bool) or not isinstance(payload_bytes, int) or payload_bytes < 0:
        raise ValueError("payload_bytes must be a non-negative integer")
    if isinstance(mtu, bool) or not isinstance(mtu, int) or mtu < 23 or mtu > 517:
        raise ValueError("mtu must be an integer between 23 and 517")
    overhead = max(1, min(16, int(att_opcode_overhead)))
    usable = max(1, mtu - overhead)
    interval = max(7.5, min(4000.0, float(conn_interval_ms)))
    ppi = max(1, min(20, int(packets_per_interval)))

    chunk_count = int(math.ceil(payload_bytes / usable)) if payload_bytes > 0 else 0
    intervals_needed = int(math.ceil(chunk_count / ppi)) if chunk_count > 0 else 0
    est_ms = round(intervals_needed * interval, 2)
    throughput_kbps = round((payload_bytes * 8.0) / est_ms, 2) if est_ms > 0 else 0.0
    last_chunk = (payload_bytes % usable) or (usable if payload_bytes > 0 else 0)

    return {
        "payload_bytes": payload_bytes,
        "mtu": mtu,
        "att_opcode_overhead": overhead,
        "usable_bytes_per_chunk": usable,
        "chunk_count": chunk_count,
        "last_chunk_bytes": last_chunk,
        "conn_interval_ms": interval,
        "packets_per_interval": ppi,
        "intervals_needed": intervals_needed,
        "estimated_transfer_ms": est_ms,
        "effective_throughput_kbps": throughput_kbps,
    }


def render_gatt_markdown(profile: dict[str, Any]) -> dict[str, Any]:
    """Render a concise Markdown specification from a validated GATT profile."""
    report = validate_gatt_profile(profile)
    if not report["valid"]:
        raise ValueError("Invalid GATT profile: " + "; ".join(report["errors"]))

    lines: list[str] = [
        f"# GATT Profile: {report['name']}",
        "",
        f"- Services: {report['service_count']}",
        f"- Characteristics: {report['characteristic_count']}",
        "",
    ]
    for svc in report["services"]:
        std = f" ({svc['standard_name']})" if svc["standard_name"] else ""
        kind = "Primary" if svc["primary"] else "Secondary"
        lines.append(f"## {svc['name']}{std}")
        lines.append(f"- UUID: `{svc['uuid']}` ({svc['uuid_kind']}, {kind})")
        lines.append("")
        if svc["characteristics"]:
            lines.append("| Characteristic | UUID | Properties | Bitmask | Permissions | Max Bytes |")
            lines.append("| --- | --- | --- | --- | --- | ---: |")
            for ch in svc["characteristics"]:
                props = ", ".join(ch["properties"])
                perms = ", ".join(ch["permissions"]) or "-"
                lines.append(
                    f"| {ch['name']} | `{ch['uuid']}` | {props} | `{ch['bitmask_hex']}` | {perms} | {ch['max_length']} |"
                )
            lines.append("")

    return {
        "name": report["name"],
        "service_count": report["service_count"],
        "characteristic_count": report["characteristic_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "validate_gatt_profile":
        return validate_gatt_profile(profile=args["profile"])
    if name == "encode_property_bitmask":
        return encode_property_bitmask(
            properties=args.get("properties"),
            bitmask=args.get("bitmask"),
        )
    if name == "calculate_mtu_chunks":
        return calculate_mtu_chunks(
            payload_bytes=args["payload_bytes"],
            mtu=args.get("mtu", 247),
            att_opcode_overhead=args.get("att_opcode_overhead", 3),
            conn_interval_ms=args.get("conn_interval_ms", 15.0),
            packets_per_interval=args.get("packets_per_interval", 4),
        )
    if name == "render_gatt_markdown":
        return render_gatt_markdown(profile=args["profile"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="BLE GATT Service & Characteristic Modeler CLI")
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
