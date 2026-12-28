"""Pure-stdlib bilingual CN/EN PII redaction gateway with reversible token vault."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-pii-redact-gateway"

_ID_WEIGHTS = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
_ID_CHECKS = "10X98765432"

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_CN_ID_RE = re.compile(r"(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)")
_BANK_CARD_RE = re.compile(r"(?<!\d)\d{4}(?:[ -]?\d{4}){2,3}(?:[ -]?\d{1,3})?(?!\d)")
_CN_PHONE_RE = re.compile(r"(?<!\d)(?:\+?86[- ]?)?1[3-9]\d{9}(?!\d)")
_US_PHONE_RE = re.compile(r"(?<!\d)(?:\+1[- .]?)?\(?\d{3}\)?[- .]\d{3}[- .]\d{4}(?!\d)")
_IPV4_RE = re.compile(r"(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)")
_TOKEN_RE = re.compile(r"\[[A-Z0-9_]+_\d+\]")

_ALL_ENTITIES = ("EMAIL", "CN_ID", "BANK_CARD", "CN_PHONE", "US_PHONE", "IPV4", "CUSTOM")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "redact_pii",
        "description": "Redact bilingual CN/EN PII and custom words using a reversible token vault.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Input text to redact."},
                "custom_words": {"type": "array", "items": {"type": "string"}, "description": "Optional sensitive words."},
                "entities": {"type": "array", "items": {"type": "string"}, "description": "Subset of entity types to redact."},
                "vault": {"type": "object", "description": "Existing token-to-value vault for consistent tokens."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "restore_pii",
        "description": "Restore redacted placeholder tokens using the provided vault dictionary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Redacted text containing [TYPE_N] tokens."},
                "vault": {"type": "object", "description": "Token-to-original mapping returned by redact_pii."},
            },
            "required": ["text", "vault"],
        },
    },
    {
        "name": "detect_pii",
        "description": "Detect PII entities and return offsets and masked previews only.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Input text to inspect."},
                "custom_words": {"type": "array", "items": {"type": "string"}},
                "entities": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["text"],
        },
    },
]


def is_valid_cn_id(value: str) -> bool:
    """Validate an 18-digit Chinese Resident ID card via ISO 7064 Mod 11-2."""
    if len(value) != 18 or not value[:17].isdigit():
        return False
    total = sum(int(d) * w for d, w in zip(value[:17], _ID_WEIGHTS))
    return _ID_CHECKS[total % 11] == value[17].upper()


def is_valid_luhn(value: str) -> bool:
    """Validate a payment/bank card digit sequence using the Luhn checksum."""
    digits = re.sub(r"[ -]", "", value)
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    for idx, ch in enumerate(reversed(digits)):
        num = int(ch)
        if idx % 2 == 1:
            num *= 2
            if num > 9:
                num -= 9
        total += num
    return total % 10 == 0


def is_valid_ipv4(value: str) -> bool:
    """Verify every IPv4 octet is between 0 and 255."""
    parts = value.split(".")
    if len(parts) != 4:
        return False
    for p in parts:
        if not p.isdigit() or (len(p) > 1 and p.startswith("0")):
            return False
        if not (0 <= int(p) <= 255):
            return False
    return True


def _mask(value: str, kind: str) -> str:
    if kind == "EMAIL":
        local, _, domain = value.partition("@")
        return f"{local[:1]}***@{domain}"
    if kind == "CUSTOM":
        return "*" * max(2, len(value))
    if len(value) <= 6:
        return "***"
    return f"{value[:2]}***{value[-2:]}"


def _find_entities(
    text: str,
    custom_words: list[str] | None = None,
    entities: list[str] | None = None,
) -> list[dict[str, Any]]:
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    enabled = {e.upper() for e in entities} if entities is not None else set(_ALL_ENTITIES)
    invalid = enabled - set(_ALL_ENTITIES)
    if invalid:
        raise ValueError(f"Unsupported entity types: {sorted(invalid)}")

    occupied: list[tuple[int, int]] = []
    matches: list[dict[str, Any]] = []

    def overlaps(s: int, e: int) -> bool:
        return any(not (e <= os_ or s >= oe) for os_, oe in occupied)

    def record(kind: str, start: int, end: int, raw: str, checksum_ok: bool | None = None) -> None:
        if overlaps(start, end):
            return
        occupied.append((start, end))
        line = text.count("\n", 0, start) + 1
        matches.append({
            "kind": kind,
            "start": start,
            "end": end,
            "line": line,
            "raw": raw,
            "preview": _mask(raw, kind),
            "checksum_valid": checksum_ok,
        })

    if "EMAIL" in enabled:
        for m in _EMAIL_RE.finditer(text):
            record("EMAIL", m.start(), m.end(), m.group(0))
    if "CN_ID" in enabled:
        for m in _CN_ID_RE.finditer(text):
            val = m.group(0)
            if is_valid_cn_id(val):
                record("CN_ID", m.start(), m.end(), val, checksum_ok=True)
    if "BANK_CARD" in enabled:
        for m in _BANK_CARD_RE.finditer(text):
            val = m.group(0)
            digits = re.sub(r"[ -]", "", val)
            if 13 <= len(digits) <= 19 and is_valid_luhn(val):
                record("BANK_CARD", m.start(), m.end(), val, checksum_ok=True)
    if "CN_PHONE" in enabled:
        for m in _CN_PHONE_RE.finditer(text):
            record("CN_PHONE", m.start(), m.end(), m.group(0))
    if "US_PHONE" in enabled:
        for m in _US_PHONE_RE.finditer(text):
            record("US_PHONE", m.start(), m.end(), m.group(0))
    if "IPV4" in enabled:
        for m in _IPV4_RE.finditer(text):
            val = m.group(0)
            if is_valid_ipv4(val):
                record("IPV4", m.start(), m.end(), val)
    if "CUSTOM" in enabled and custom_words:
        sorted_words = sorted({str(w).strip() for w in custom_words if str(w).strip()}, key=len, reverse=True)
        for word in sorted_words:
            flags = re.IGNORECASE if word.isascii() else 0
            for m in re.finditer(re.escape(word), text, flags=flags):
                record("CUSTOM", m.start(), m.end(), m.group(0))

    matches.sort(key=lambda item: item["start"])
    return matches


def redact_pii(
    text: str,
    custom_words: list[str] | None = None,
    entities: list[str] | None = None,
    vault: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Redact PII entities into deterministic reversible placeholder tokens."""
    found = _find_entities(text, custom_words=custom_words, entities=entities)
    out_vault: dict[str, str] = dict(vault) if vault else {}
    reverse_map: dict[tuple[str, str], str] = {}
    counters: dict[str, int] = {}

    for tok, orig in out_vault.items():
        m = re.match(r"^\[([A-Z0-9_]+)_(\d+)\]$", tok)
        if m:
            kind, idx = m.group(1), int(m.group(2))
            reverse_map[(kind, orig)] = tok
            counters[kind] = max(counters.get(kind, 0), idx)

    parts: list[str] = []
    detections: list[dict[str, Any]] = []
    stats: dict[str, int] = {}
    cursor = 0

    for item in found:
        kind = item["kind"]
        raw = item["raw"]
        key = (kind, raw)
        if key in reverse_map:
            tok = reverse_map[key]
        else:
            counters[kind] = counters.get(kind, 0) + 1
            tok = f"[{kind}_{counters[kind]}]"
            out_vault[tok] = raw
            reverse_map[key] = tok
        parts.append(text[cursor : item["start"]])
        parts.append(tok)
        cursor = item["end"]
        stats[kind] = stats.get(kind, 0) + 1
        detections.append({
            "kind": kind,
            "token": tok,
            "line": item["line"],
            "start": item["start"],
            "end": item["end"],
            "preview": item["preview"],
            "checksum_valid": item["checksum_valid"],
        })

    parts.append(text[cursor:])
    return {
        "redacted_text": "".join(parts),
        "vault": out_vault,
        "total_redacted": len(detections),
        "stats": stats,
        "detections": detections,
    }


def restore_pii(text: str, vault: dict[str, str]) -> dict[str, Any]:
    """Restore placeholder tokens in text using the supplied vault."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if not isinstance(vault, dict):
        raise ValueError("vault must be an object")
    restored_count = 0
    missing: list[str] = []

    def repl(match: re.Match[str]) -> str:
        nonlocal restored_count
        tok = match.group(0)
        if tok in vault:
            restored_count += 1
            return str(vault[tok])
        if tok not in missing:
            missing.append(tok)
        return tok

    restored = _TOKEN_RE.sub(repl, text)
    return {
        "restored_text": restored,
        "restored_count": restored_count,
        "missing_tokens": missing,
    }


def detect_pii(
    text: str,
    custom_words: list[str] | None = None,
    entities: list[str] | None = None,
) -> dict[str, Any]:
    """Detect PII without returning raw sensitive values."""
    found = _find_entities(text, custom_words=custom_words, entities=entities)
    stats: dict[str, int] = {}
    safe_list: list[dict[str, Any]] = []
    for item in found:
        stats[item["kind"]] = stats.get(item["kind"], 0) + 1
        safe_list.append({
            "kind": item["kind"],
            "line": item["line"],
            "start": item["start"],
            "end": item["end"],
            "preview": item["preview"],
            "checksum_valid": item["checksum_valid"],
        })
    return {"total_detected": len(safe_list), "stats": stats, "detections": safe_list}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "redact_pii":
            return {"ok": True, "result": redact_pii(
                args["text"],
                args.get("custom_words"),
                args.get("entities"),
                args.get("vault"),
            )}
        if tool_name == "restore_pii":
            return {"ok": True, "result": restore_pii(args["text"], args["vault"])}
        if tool_name == "detect_pii":
            return {"ok": True, "result": detect_pii(
                args["text"],
                args.get("custom_words"),
                args.get("entities"),
            )}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Bilingual PII redaction gateway")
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
