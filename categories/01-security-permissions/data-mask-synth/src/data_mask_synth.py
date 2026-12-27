"""Pure-stdlib format-preserving PII masker and deterministic synthetic data generator."""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import hmac
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-data-mask-synth"

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}|\d{3}[\s.-]01\d{2})\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CARD_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_DATE_RE = re.compile(r"\b(19|20)\d{2}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])\b")

_FIRST_NAMES = (
    "Avery", "Blake", "Casey", "Devon", "Emery", "Finley", "Harper", "Jordan",
    "Kai", "Logan", "Morgan", "Parker", "Quinn", "Riley", "Rowan", "Sawyer",
)
_LAST_NAMES = (
    "Adams", "Bennett", "Carter", "Dawson", "Ellis", "Foster", "Grant", "Hayes",
    "Ingram", "Jensen", "Keller", "Lawson", "Miller", "Nolan", "Owens", "Pierce",
)
_SYNTH_DOMAINS = ("example.com", "example.org", "sandbox.test")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "mask_text",
        "description": "Detect and deterministically mask emails, phones, IDs, cards, and dates in text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "salt": {"type": "string"},
                "mode": {"type": "string", "enum": ["synthetic", "tokenize", "redact"]},
            },
            "required": ["text"],
        },
    },
    {
        "name": "mask_records",
        "description": "Mask structured JSON records with field-type rules and emit an audit report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "field_rules": {"type": "object", "description": "Optional field->type override map."},
                "salt": {"type": "string"},
                "mode": {"type": "string", "enum": ["synthetic", "tokenize", "redact"]},
            },
            "required": ["records"],
        },
    },
    {
        "name": "generate_synthetic_records",
        "description": "Generate deterministic fictional test records using RFC 2606 domains and dummy phones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "count": {"type": "integer"},
                "seed": {"type": "string"},
                "include_card": {"type": "boolean"},
            },
            "required": ["count"],
        },
    },
    {
        "name": "verify_masked",
        "description": "Verify masked text or records contain zero residual original PII values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "originals": {"type": "array", "items": {"type": "string"}},
                "masked_output": {"description": "Masked text string or JSON records array."},
                "check_patterns": {"type": "boolean"},
            },
            "required": ["originals", "masked_output"],
        },
    },
    {
        "name": "generate_luhn_card",
        "description": "Generate a deterministic Luhn-valid synthetic card number and verify check digit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed": {"type": "string"},
                "prefix": {"type": "string"},
                "length": {"type": "integer"},
            },
            "required": ["seed"],
        },
    },
]


def _hmac_bytes(value: str, salt: str, purpose: str) -> bytes:
    key = salt.encode("utf-8")
    msg = f"{purpose}:{value}".encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).digest()


def _hmac_int(value: str, salt: str, purpose: str) -> int:
    return int.from_bytes(_hmac_bytes(value, salt, purpose)[:8], "big")


def _luhn_check_digit(partial: str) -> str:
    digits = [int(c) for c in partial]
    total = 0
    for idx, d in enumerate(reversed(digits)):
        if idx % 2 == 0:
            doubled = d * 2
            total += doubled - 9 if doubled > 9 else doubled
        else:
            total += d
    return str((10 - (total % 10)) % 10)


def is_luhn_valid(number: str) -> bool:
    """Validate a numeric string with the Luhn checksum algorithm."""
    digits_only = re.sub(r"\D", "", number)
    if len(digits_only) < 13 or len(digits_only) > 19:
        return False
    return _luhn_check_digit(digits_only[:-1]) == digits_only[-1]


def generate_luhn_card(seed: str, prefix: str = "400000", length: int = 16) -> dict[str, Any]:
    """Generate a deterministic Luhn-valid synthetic payment card number."""
    if not isinstance(seed, str) or not seed:
        raise ValueError("seed must be a non-empty string")
    clean_prefix = re.sub(r"\D", "", str(prefix))
    if not clean_prefix or len(clean_prefix) >= length - 1:
        raise ValueError("prefix must be digits shorter than length - 1")
    if not (13 <= length <= 19):
        raise ValueError("length must be between 13 and 19")
    needed = length - len(clean_prefix) - 1
    digest = _hmac_bytes(seed, "synth-card", "luhn")
    body_digits = "".join(str(b % 10) for b in digest)
    while len(body_digits) < needed:
        digest = hashlib.sha256(digest).digest()
        body_digits += "".join(str(b % 10) for b in digest)
    partial = clean_prefix + body_digits[:needed]
    number = partial + _luhn_check_digit(partial)
    grouped = " ".join(number[i:i + 4] for i in range(0, len(number), 4))
    return {
        "number": number,
        "formatted": grouped,
        "last4": number[-4:],
        "length": len(number),
        "luhn_valid": is_luhn_valid(number),
    }


def _mask_email(val: str, salt: str, mode: str) -> str:
    if mode == "redact":
        return "[REDACTED_EMAIL]"
    digest = _hmac_bytes(val.lower(), salt, "email").hex()
    if mode == "tokenize":
        return f"TOK_EMAIL_{digest[:12]}"
    domain = _SYNTH_DOMAINS[_hmac_int(val.lower(), salt, "email-dom") % len(_SYNTH_DOMAINS)]
    return f"user-{digest[:8]}@{domain}"


def _mask_phone(val: str, salt: str, mode: str) -> str:
    if mode == "redact":
        return "[REDACTED_PHONE]"
    num = _hmac_int(val, salt, "phone")
    if mode == "tokenize":
        return f"TOK_PHONE_{num % 10**10:010d}"
    return f"+1-555-01{num % 100:02d}"


def _mask_ssn(val: str, salt: str, mode: str) -> str:
    if mode == "redact":
        return "[REDACTED_ID]"
    num = _hmac_int(val, salt, "ssn")
    if mode == "tokenize":
        return f"TOK_ID_{num % 10**10:010d}"
    # Use invalid-for-issuance area 900-999 reserved for synthetic data.
    area = 900 + (num % 99)
    group = 10 + ((num >> 8) % 89)
    serial = 1000 + ((num >> 16) % 8999)
    return f"{area}-{group}-{serial}"


def _mask_card(val: str, salt: str, mode: str) -> str:
    if mode == "redact":
        return "[REDACTED_CARD]"
    digits = re.sub(r"\D", "", val)
    if mode == "tokenize":
        return f"TOK_CARD_{_hmac_bytes(digits, salt, 'card').hex()[:12]}"
    synth = generate_luhn_card(f"{salt}:{digits}", prefix="400000", length=len(digits))
    if "-" in val:
        return "-".join(synth["number"][i:i + 4] for i in range(0, len(synth["number"]), 4))
    if " " in val:
        return synth["formatted"]
    return synth["number"]


def _mask_name(val: str, salt: str, mode: str) -> str:
    if mode == "redact":
        return "[REDACTED_NAME]"
    h = _hmac_int(val.strip().lower(), salt, "name")
    if mode == "tokenize":
        return f"TOK_NAME_{h % 10**10:010d}"
    first = _FIRST_NAMES[h % len(_FIRST_NAMES)]
    last = _LAST_NAMES[(h >> 8) % len(_LAST_NAMES)]
    return f"{first} {last}"


def _mask_date(val: str, salt: str, mode: str) -> str:
    if mode == "redact":
        return "[REDACTED_DATE]"
    if mode == "tokenize":
        return f"TOK_DATE_{_hmac_bytes(val, salt, 'date').hex()[:10]}"
    try:
        parsed = _dt.date.fromisoformat(val)
    except ValueError:
        return "[REDACTED_DATE]"
    offset = (_hmac_int(val, salt, "date-shift") % 365) - 182
    if offset == 0:
        offset = 17
    shifted = parsed + _dt.timedelta(days=offset)
    return shifted.isoformat()


def _mask_generic_id(val: str, salt: str, mode: str) -> str:
    if mode == "redact":
        return "[REDACTED_ID]"
    digest = _hmac_bytes(val, salt, "generic-id").hex()
    if mode == "tokenize":
        return f"TOK_ID_{digest[:12]}"
    out: list[str] = []
    idx = 0
    for ch in val:
        if ch.isdigit():
            out.append(str(int(digest[idx % len(digest)], 16) % 10))
            idx += 1
        elif ch.isalpha():
            base = ord("A") if ch.isupper() else ord("a")
            out.append(chr(base + (int(digest[idx % len(digest)], 16) % 26)))
            idx += 1
        else:
            out.append(ch)
    return "".join(out)


def mask_text(text: str, salt: str = "default-salt", mode: str = "synthetic") -> dict[str, Any]:
    """Detect and mask PII entities inside free-form text."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    norm_mode = mode.strip().lower()
    if norm_mode not in ("synthetic", "tokenize", "redact"):
        raise ValueError("mode must be 'synthetic', 'tokenize', or 'redact'")

    counts = {"email": 0, "phone": 0, "ssn": 0, "card": 0, "date": 0}
    masked = text

    def _sub_email(m: re.Match[str]) -> str:
        counts["email"] += 1
        return _mask_email(m.group(0), salt, norm_mode)

    def _sub_ssn(m: re.Match[str]) -> str:
        counts["ssn"] += 1
        return _mask_ssn(m.group(0), salt, norm_mode)

    def _sub_card(m: re.Match[str]) -> str:
        raw = m.group(0)
        if not is_luhn_valid(raw):
            return raw
        counts["card"] += 1
        return _mask_card(raw, salt, norm_mode)

    def _sub_phone(m: re.Match[str]) -> str:
        counts["phone"] += 1
        return _mask_phone(m.group(0), salt, norm_mode)

    def _sub_date(m: re.Match[str]) -> str:
        counts["date"] += 1
        return _mask_date(m.group(0), salt, norm_mode)

    masked = _EMAIL_RE.sub(_sub_email, masked)
    masked = _CARD_RE.sub(_sub_card, masked)
    masked = _SSN_RE.sub(_sub_ssn, masked)
    masked = _PHONE_RE.sub(_sub_phone, masked)
    masked = _DATE_RE.sub(_sub_date, masked)

    return {
        "mode": norm_mode,
        "masked_text": masked,
        "replacements": counts,
        "total_replacements": sum(counts.values()),
    }


def _infer_field_type(field_name: str, value: Any) -> str:
    low = field_name.strip().lower()
    if "email" in low or "mail" in low:
        return "email"
    if "phone" in low or "mobile" in low or "tel" in low:
        return "phone"
    if "ssn" in low or "national_id" in low:
        return "ssn"
    if "card" in low or "pan" in low or "cc_" in low:
        return "card"
    if "name" in low and "file" not in low and "user" not in low:
        return "name"
    if "birth" in low or "dob" in low or low.endswith("_date") or low == "date":
        return "date"
    if low.endswith("_id") or low in ("id", "passport", "license_no"):
        return "id"
    if isinstance(value, str):
        if _EMAIL_RE.fullmatch(value.strip()):
            return "email"
        if _SSN_RE.fullmatch(value.strip()):
            return "ssn"
        if _DATE_RE.fullmatch(value.strip()):
            return "date"
    return "text"


def _mask_field(ftype: str, value: Any, salt: str, mode: str) -> tuple[Any, int]:
    if not isinstance(value, str):
        return value, 0
    if ftype == "email":
        return _mask_email(value, salt, mode), 1
    if ftype == "phone":
        return _mask_phone(value, salt, mode), 1
    if ftype == "ssn":
        return _mask_ssn(value, salt, mode), 1
    if ftype == "card":
        return _mask_card(value, salt, mode), 1
    if ftype == "name":
        return _mask_name(value, salt, mode), 1
    if ftype == "date":
        return _mask_date(value, salt, mode), 1
    if ftype == "id":
        return _mask_generic_id(value, salt, mode), 1
    if ftype == "skip":
        return value, 0
    res = mask_text(value, salt=salt, mode=mode)
    return res["masked_text"], res["total_replacements"]


def mask_records(
    records: list[dict[str, Any]],
    field_rules: dict[str, str] | None = None,
    salt: str = "default-salt",
    mode: str = "synthetic",
) -> dict[str, Any]:
    """Mask structured JSON records and return a detailed masking audit report."""
    if not isinstance(records, list):
        raise ValueError("records must be a list of objects")
    norm_mode = mode.strip().lower()
    if norm_mode not in ("synthetic", "tokenize", "redact"):
        raise ValueError("mode must be 'synthetic', 'tokenize', or 'redact'")
    rules = {str(k).lower(): str(v).lower() for k, v in (field_rules or {}).items()}

    masked_records: list[dict[str, Any]] = []
    field_hits: dict[str, int] = {}
    total_masked = 0

    for rec in records:
        if not isinstance(rec, dict):
            raise ValueError("Each record must be a JSON object")
        out_rec: dict[str, Any] = {}
        for k, v in rec.items():
            ftype = rules.get(str(k).lower()) or _infer_field_type(str(k), v)
            new_v, cnt = _mask_field(ftype, v, salt, norm_mode)
            out_rec[k] = new_v
            if cnt > 0:
                field_hits[k] = field_hits.get(k, 0) + cnt
                total_masked += cnt
        masked_records.append(out_rec)

    return {
        "mode": norm_mode,
        "records_processed": len(records),
        "total_fields_masked": total_masked,
        "field_hits": field_hits,
        "masked_records": masked_records,
    }


def generate_synthetic_records(
    count: int,
    seed: str = "superai-synth-2026",
    include_card: bool = True,
) -> dict[str, Any]:
    """Generate deterministic fictional user records safe for QA/testing."""
    if not isinstance(count, int) or count < 1 or count > 200:
        raise ValueError("count must be an integer between 1 and 200")
    records: list[dict[str, Any]] = []
    base_date = _dt.date(1985, 1, 1)
    for idx in range(count):
        tag = f"{seed}:{idx}"
        h = _hmac_int(tag, seed, "synth-rec")
        first = _FIRST_NAMES[h % len(_FIRST_NAMES)]
        last = _LAST_NAMES[(h >> 8) % len(_LAST_NAMES)]
        domain = _SYNTH_DOMAINS[(h >> 16) % len(_SYNTH_DOMAINS)]
        dob = base_date + _dt.timedelta(days=h % (365 * 20))
        rec: dict[str, Any] = {
            "user_id": f"SYN-{idx + 1:04d}",
            "full_name": f"{first} {last}",
            "email": f"{first.lower()}.{last.lower()}.{idx + 1}@{domain}",
            "phone": f"+1-555-01{idx % 100:02d}",
            "birth_date": dob.isoformat(),
            "national_id": f"{900 + (idx % 99)}-{10 + (h % 89)}-{1000 + (h % 8999)}",
        }
        if include_card:
            card = generate_luhn_card(tag, prefix="400000", length=16)
            rec["test_card"] = card["formatted"]
            rec["test_card_luhn_valid"] = card["luhn_valid"]
        records.append(rec)
    return {"seed": seed, "count": len(records), "records": records}


def verify_masked(
    originals: list[str],
    masked_output: str | list[Any] | dict[str, Any],
    check_patterns: bool = False,
) -> dict[str, Any]:
    """Verify masked output has zero residual occurrences of original PII values."""
    if not isinstance(originals, list):
        raise ValueError("originals must be a list of strings")
    haystack = masked_output if isinstance(masked_output, str) else json.dumps(masked_output, ensure_ascii=False)
    leaked: list[str] = []
    for item in originals:
        needle = str(item).strip()
        if not needle:
            continue
        if needle.lower() in haystack.lower():
            leaked.append(needle)
        else:
            compact = re.sub(r"[\s.-]", "", needle)
            if len(compact) >= 9 and compact.isdigit() and compact in re.sub(r"[\s.-]", "", haystack):
                leaked.append(needle)

    residual_patterns: dict[str, int] = {}
    if check_patterns:
        residual_patterns["email"] = len(_EMAIL_RE.findall(haystack))
        residual_patterns["ssn"] = len(_SSN_RE.findall(haystack))
        residual_patterns["phone"] = len(_PHONE_RE.findall(haystack))
        residual_patterns["luhn_card"] = sum(1 for m in _CARD_RE.findall(haystack) if is_luhn_valid(m))

    passed = len(leaked) == 0 and (
        not check_patterns or all(v == 0 for v in residual_patterns.values())
    )
    return {
        "zero_residual_leaks": len(leaked) == 0,
        "leaked_values": leaked,
        "residual_patterns": residual_patterns,
        "verdict": "pass" if passed else "fail",
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "mask_text":
            result = mask_text(
                args["text"],
                salt=str(args.get("salt", "default-salt")),
                mode=str(args.get("mode", "synthetic")),
            )
        elif tool_name == "mask_records":
            result = mask_records(
                args["records"],
                field_rules=args.get("field_rules"),
                salt=str(args.get("salt", "default-salt")),
                mode=str(args.get("mode", "synthetic")),
            )
        elif tool_name == "generate_synthetic_records":
            result = generate_synthetic_records(
                int(args["count"]),
                seed=str(args.get("seed", "superai-synth-2026")),
                include_card=bool(args.get("include_card", True)),
            )
        elif tool_name == "verify_masked":
            result = verify_masked(
                args["originals"],
                args["masked_output"],
                check_patterns=bool(args.get("check_patterns", False)),
            )
        elif tool_name == "generate_luhn_card":
            result = generate_luhn_card(
                args["seed"],
                prefix=str(args.get("prefix", "400000")),
                length=int(args.get("length", 16)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline PII masking and synthetic generator")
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
