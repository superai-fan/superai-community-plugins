"""Pure-stdlib UUID (v1/v3/v4/v5/v7) and Crockford Base32 ULID toolkit."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-uuid-ulid-toolkit"

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_CROCKFORD_MAP = {ch: idx for idx, ch in enumerate(_CROCKFORD)}
_CROCKFORD_MAP.update({"O": 0, "I": 1, "L": 1})
_ULID_RE = re.compile(r"^[0-7][0-9A-HJKMNP-TV-Z]{25}$", re.IGNORECASE)
_UUID_EPOCH_OFFSET_100NS = 0x01B21DD213814000  # Oct 15, 1582 -> Jan 1, 1970

_NAMESPACES: dict[str, uuid.UUID] = {
    "dns": uuid.NAMESPACE_DNS,
    "url": uuid.NAMESPACE_URL,
    "oid": uuid.NAMESPACE_OID,
    "x500": uuid.NAMESPACE_X500,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_ids",
        "description": "Generate UUID (v1/v3/v4/v5/v7) or ULID identifiers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["uuid1", "uuid3", "uuid4", "uuid5", "uuid7", "ulid"]},
                "count": {"type": "integer"},
                "namespace": {"type": "string"},
                "name": {"type": "string"},
                "timestamp_ms": {"type": "integer"},
                "monotonic": {"type": "boolean"},
            },
            "required": ["kind"],
        },
    },
    {
        "name": "inspect_id",
        "description": "Parse and inspect a UUID or ULID extracting version, variant, timestamp, and encodings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
            },
            "required": ["value"],
        },
    },
    {
        "name": "convert_id",
        "description": "Convert a UUID/ULID to canonical, hex, urn, ulid_base32, or bytes_hex format.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
                "output_format": {"type": "string", "enum": ["canonical", "hex", "urn", "ulid_base32", "bytes_hex"]},
            },
            "required": ["value", "output_format"],
        },
    },
    {
        "name": "check_monotonic_order",
        "description": "Verify strict ascending lexicographic and timestamp order for a sequence of IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["ids"],
        },
    },
    {
        "name": "validate_id_batch",
        "description": "Validate a batch of UUID/ULID strings and report versions, duplicates, and errors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ids": {"type": "array", "items": {"type": "string"}},
                "expected_kind": {"type": "string"},
            },
            "required": ["ids"],
        },
    },
]


def _encode_crockford_128(val: int) -> str:
    chars = ["0"] * 26
    cur = val & ((1 << 128) - 1)
    for idx in range(25, -1, -1):
        chars[idx] = _CROCKFORD[cur & 0x1F]
        cur >>= 5
    return "".join(chars)


def _decode_crockford_128(text: str) -> int:
    cleaned = text.strip().upper()
    if len(cleaned) != 26:
        raise ValueError("ULID must be exactly 26 Crockford Base32 characters")
    if cleaned[0] not in "01234567":
        raise ValueError("ULID first character must be in 0..7 (128-bit overflow guard)")
    val = 0
    for ch in cleaned:
        digit = _CROCKFORD_MAP.get(ch)
        if digit is None:
            raise ValueError(f"Invalid Crockford Base32 character: {ch!r}")
        val = (val << 5) | digit
    return val


def _make_uuid7(ts_ms: int, rand_a: int | None = None) -> uuid.UUID:
    ts48 = ts_ms & ((1 << 48) - 1)
    ra = (int.from_bytes(os.urandom(2), "big") & 0x0FFF) if rand_a is None else (rand_a & 0x0FFF)
    rb = int.from_bytes(os.urandom(8), "big") & ((1 << 62) - 1)
    num = (ts48 << 80) | (0x7 << 76) | (ra << 64) | (0b10 << 62) | rb
    return uuid.UUID(int=num)


def _make_ulid(ts_ms: int, rand80: int | None = None) -> tuple[str, int]:
    ts48 = ts_ms & ((1 << 48) - 1)
    rnd = int.from_bytes(os.urandom(10), "big") if rand80 is None else (rand80 & ((1 << 80) - 1))
    return _encode_crockford_128((ts48 << 80) | rnd), rnd


def _resolve_namespace(ns: str | None) -> uuid.UUID:
    if not ns:
        return uuid.NAMESPACE_DNS
    low = ns.strip().lower()
    if low in _NAMESPACES:
        return _NAMESPACES[low]
    return uuid.UUID(ns.strip())


def _parse_any_id(value: str) -> tuple[str, int, uuid.UUID]:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Identifier must be a non-empty string")
    raw = value.strip()
    if len(raw) == 26 and _ULID_RE.match(raw):
        num = _decode_crockford_128(raw)
        return "ulid", num, uuid.UUID(int=num)
    try:
        u = uuid.UUID(raw)
        return "uuid", u.int, u
    except ValueError as exc:
        raise ValueError(f"Invalid UUID or ULID: {value!r}") from exc


def _extract_timestamp_ms(kind: str, u: uuid.UUID) -> int | None:
    if kind == "ulid":
        return (u.int >> 80) & ((1 << 48) - 1)
    if u.version == 7:
        return (u.int >> 80) & ((1 << 48) - 1)
    if u.version == 1:
        return max(0, (u.time - _UUID_EPOCH_OFFSET_100NS) // 10_000)
    return None


def _ms_to_iso(ts_ms: int | None) -> str | None:
    if ts_ms is None:
        return None
    try:
        return datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).isoformat()
    except (OverflowError, OSError, ValueError):
        return None


def generate_ids(
    kind: str,
    count: int = 1,
    namespace: str | None = None,
    name: str | None = None,
    timestamp_ms: int | None = None,
    monotonic: bool = True,
) -> dict[str, Any]:
    """Generate one or more UUID or ULID identifiers."""
    if count < 1 or count > 200:
        raise ValueError("count must be between 1 and 200")
    now_ms = int(timestamp_ms if timestamp_ms is not None else time.time() * 1000)
    ids: list[str] = []

    if kind == "uuid1":
        ids = [str(uuid.uuid1()) for _ in range(count)]
    elif kind in ("uuid3", "uuid5"):
        if name is None:
            raise ValueError(f"{kind} requires 'name'")
        ns_uuid = _resolve_namespace(namespace)
        fn = uuid.uuid3 if kind == "uuid3" else uuid.uuid5
        ids = [str(fn(ns_uuid, str(name))) for _ in range(count)]
    elif kind == "uuid4":
        ids = [str(uuid.uuid4()) for _ in range(count)]
    elif kind == "uuid7":
        rand_seq = int.from_bytes(os.urandom(2), "big") & 0x03FF
        for idx in range(count):
            ids.append(str(_make_uuid7(now_ms, rand_a=(rand_seq + idx) if monotonic else None)))
    elif kind == "ulid":
        last_rnd: int | None = None
        for idx in range(count):
            if monotonic and last_rnd is not None:
                val, last_rnd = _make_ulid(now_ms, rand80=last_rnd + 1)
            else:
                val, last_rnd = _make_ulid(now_ms)
            ids.append(val)
    else:
        raise ValueError(f"Unsupported kind: {kind!r}")

    return {"kind": kind, "count": len(ids), "timestamp_ms": now_ms if kind in ("uuid7", "ulid") else None, "ids": ids}


def inspect_id(value: str) -> dict[str, Any]:
    """Parse and inspect a UUID or ULID string."""
    kind, num, u = _parse_any_id(value)
    ts_ms = _extract_timestamp_ms(kind, u)
    return {
        "input": value,
        "detected_kind": kind,
        "version": u.version if kind == "uuid" else None,
        "variant": u.variant if kind == "uuid" else None,
        "canonical": _encode_crockford_128(num) if kind == "ulid" else str(u),
        "uuid_str": str(u),
        "hex": u.hex,
        "urn": u.urn,
        "ulid_base32": _encode_crockford_128(num),
        "bytes_hex": u.bytes.hex(" "),
        "timestamp_ms": ts_ms,
        "timestamp_iso": _ms_to_iso(ts_ms),
    }


def convert_id(value: str, output_format: str) -> dict[str, Any]:
    """Convert a UUID or ULID between standard representations."""
    if output_format not in ("canonical", "hex", "urn", "ulid_base32", "bytes_hex"):
        raise ValueError(f"Unsupported output_format: {output_format!r}")
    info = inspect_id(value)
    key = "uuid_str" if output_format == "canonical" else output_format
    return {"input": value, "output_format": output_format, "output": info[key]}


def check_monotonic_order(ids: list[str]) -> dict[str, Any]:
    """Check strict lexicographic and timestamp ordering across a list of IDs."""
    if not isinstance(ids, list) or len(ids) < 2:
        raise ValueError("ids must contain at least 2 identifiers")
    parsed = [inspect_id(str(v)) for v in ids]
    lex_violations: list[dict[str, Any]] = []
    ts_regressions: list[dict[str, Any]] = []
    for i in range(1, len(parsed)):
        prev, cur = parsed[i - 1], parsed[i]
        if cur["canonical"] <= prev["canonical"]:
            lex_violations.append({"index": i, "prev": prev["input"], "curr": cur["input"]})
        if prev["timestamp_ms"] is not None and cur["timestamp_ms"] is not None:
            if cur["timestamp_ms"] < prev["timestamp_ms"]:
                ts_regressions.append({
                    "index": i,
                    "prev_ts": prev["timestamp_ms"],
                    "curr_ts": cur["timestamp_ms"],
                })
    return {
        "count": len(ids),
        "strictly_monotonic": len(lex_violations) == 0,
        "lex_violation_count": len(lex_violations),
        "lex_violations": lex_violations,
        "timestamp_regression_count": len(ts_regressions),
        "timestamp_regressions": ts_regressions,
    }


def validate_id_batch(ids: list[str], expected_kind: str | None = None) -> dict[str, Any]:
    """Validate a batch of UUID/ULID strings summarizing versions, duplicates, and errors."""
    if not isinstance(ids, list):
        raise ValueError("ids must be a list of strings")
    valid_count = 0
    invalid: list[dict[str, Any]] = []
    seen: set[str] = set()
    duplicates: list[str] = []
    version_counts: dict[str, int] = {}

    for idx, raw in enumerate(ids):
        try:
            info = inspect_id(str(raw))
        except ValueError as exc:
            invalid.append({"index": idx, "value": raw, "error": str(exc)})
            continue
        label = "ulid" if info["detected_kind"] == "ulid" else f"uuid{info['version']}"
        if expected_kind and label != expected_kind and info["detected_kind"] != expected_kind:
            invalid.append({"index": idx, "value": raw, "error": f"Expected {expected_kind}, got {label}"})
            continue
        valid_count += 1
        version_counts[label] = version_counts.get(label, 0) + 1
        sig = info["hex"]
        if sig in seen:
            duplicates.append(str(raw))
        seen.add(sig)

    return {
        "total": len(ids),
        "valid_count": valid_count,
        "invalid_count": len(invalid),
        "duplicate_count": len(duplicates),
        "duplicates": duplicates,
        "version_counts": version_counts,
        "invalid": invalid,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "generate_ids":
            res = generate_ids(
                kind=str(args["kind"]),
                count=int(args.get("count", 1)),
                namespace=args.get("namespace"),
                name=args.get("name"),
                timestamp_ms=int(args["timestamp_ms"]) if args.get("timestamp_ms") is not None else None,
                monotonic=bool(args.get("monotonic", True)),
            )
        elif tool_name == "inspect_id":
            res = inspect_id(value=args["value"])
        elif tool_name == "convert_id":
            res = convert_id(value=args["value"], output_format=str(args["output_format"]))
        elif tool_name == "check_monotonic_order":
            res = check_monotonic_order(ids=args["ids"])
        elif tool_name == "validate_id_batch":
            res = validate_id_batch(ids=args["ids"], expected_kind=args.get("expected_kind"))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="UUID & ULID toolkit")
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
