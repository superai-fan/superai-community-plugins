"""Contact Clean Vault — JSON/CSV/vCard normalizer, E.164 validator, deduper & PII masker."""

from __future__ import annotations

import argparse
import csv
from difflib import SequenceMatcher
import io
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-contact-clean-vault"

_EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
_E164_RE = re.compile(r"^\+[1-9]\d{6,14}$")
_COUNTRY_RE = re.compile(r"^\+[1-9]\d{0,3}$")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "normalize_contacts",
        "description": "Parse and normalize contacts from JSON list, CSV string, or vCard text with E.164 phone and email validation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_format": {"type": "string", "enum": ["json", "csv", "vcard"], "default": "json"},
                "records": {"type": "array", "items": {"type": "object"}},
                "raw_text": {"type": "string"},
                "default_country_code": {"type": "string", "default": "+1"},
            },
        },
    },
    {
        "name": "merge_duplicate_contacts",
        "description": "Detect and merge exact email/phone duplicates and fuzzy name duplicates across contact records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "similarity_threshold": {"type": "number", "minimum": 0.5, "maximum": 1.0, "default": 0.86},
                "default_country_code": {"type": "string", "default": "+1"},
            },
            "required": ["records"],
        },
    },
    {
        "name": "export_masked_directory",
        "description": "Export normalized contacts as json, csv, or vcard with configurable PII masking (none, partial, full).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "output_format": {"type": "string", "enum": ["json", "csv", "vcard"], "default": "json"},
                "mask_level": {"type": "string", "enum": ["none", "partial", "full"], "default": "partial"},
                "default_country_code": {"type": "string", "default": "+1"},
            },
            "required": ["records"],
        },
    },
]


def _normalize_name(raw: str) -> str:
    return re.sub(r"\s+", " ", raw.strip())


def _normalize_email(raw: str) -> tuple[str, bool]:
    cleaned = raw.strip().lower()
    if not cleaned:
        return "", True
    return cleaned, bool(_EMAIL_RE.match(cleaned))


def _normalize_phone_e164(raw: str, default_country_code: str = "+1") -> tuple[str, bool]:
    cc = default_country_code.strip()
    if not _COUNTRY_RE.match(cc):
        raise ValueError(f"Invalid default_country_code: {default_country_code!r}")
    stripped = raw.strip()
    if not stripped:
        return "", True
    has_plus = stripped.startswith("+")
    digits = re.sub(r"\D+", "", stripped)
    if not digits:
        return stripped, False
    if stripped.startswith("00") and len(digits) > 4:
        candidate = f"+{digits[2:]}"
    elif has_plus:
        candidate = f"+{digits}"
    else:
        national = digits.lstrip("0") if len(digits) > 10 else digits
        candidate = f"{cc}{national}"
    return candidate, bool(_E164_RE.match(candidate))


def _parse_vcard(raw_text: str) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    unfolded_lines: list[str] = []
    for line in raw_text.replace("\r\n", "\n").splitlines():
        if line.startswith((" ", "\t")) and unfolded_lines:
            unfolded_lines[-1] += line[1:]
        else:
            unfolded_lines.append(line)

    for line in unfolded_lines:
        upper = line.strip().upper()
        if upper == "BEGIN:VCARD":
            current = {}
            continue
        if upper == "END:VCARD":
            if current is not None:
                records.append(current)
            current = None
            continue
        if current is None or ":" not in line:
            continue
        key_part, value = line.split(":", 1)
        base_key = key_part.split(";", 1)[0].strip().upper()
        val = value.strip()
        if base_key == "FN":
            current["name"] = val
        elif base_key == "N" and "name" not in current:
            parts = [p.strip() for p in val.split(";") if p.strip()]
            current["name"] = " ".join(reversed(parts[:2])) if len(parts) >= 2 else " ".join(parts)
        elif base_key == "EMAIL" and "email" not in current:
            current["email"] = val
        elif base_key == "TEL" and "phone" not in current:
            current["phone"] = val
        elif base_key == "ORG":
            current["org"] = val.replace(";", " ").strip()
        elif base_key == "TITLE":
            current["title"] = val
        elif base_key == "ADR":
            current["address"] = " ".join(p.strip() for p in val.split(";") if p.strip())
    return records


def _parse_csv(raw_text: str) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(raw_text.strip()))
    rows: list[dict[str, str]] = []
    for row in reader:
        normalized_row = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k is not None}
        rows.append(normalized_row)
    return rows


def _canonicalize_record(raw: dict[str, Any], default_country_code: str) -> tuple[dict[str, Any], list[str]]:
    warnings: list[str] = []
    name = _normalize_name(str(raw.get("name") or raw.get("full_name") or raw.get("fn") or ""))
    email, email_ok = _normalize_email(str(raw.get("email") or raw.get("mail") or ""))
    phone, phone_ok = _normalize_phone_e164(
        str(raw.get("phone") or raw.get("tel") or raw.get("mobile") or ""),
        default_country_code,
    )
    if not name:
        warnings.append("Missing contact name")
    if not email_ok:
        warnings.append(f"Invalid email syntax: {email!r}")
    if not phone_ok:
        warnings.append(f"Invalid E.164 phone: {phone!r}")

    rec: dict[str, Any] = {
        "name": name,
        "email": email if email_ok else "",
        "phone": phone if phone_ok else "",
        "org": _normalize_name(str(raw.get("org") or raw.get("company") or "")),
        "title": _normalize_name(str(raw.get("title") or raw.get("role") or "")),
        "address": _normalize_name(str(raw.get("address") or "")),
        "email_valid": email_ok,
        "phone_valid": phone_ok,
    }
    if not email_ok and email:
        rec["raw_email"] = email
    if not phone_ok and phone:
        rec["raw_phone"] = phone
    return rec, warnings


def normalize_contacts(
    *,
    source_format: str = "json",
    records: list[dict[str, Any]] | None = None,
    raw_text: str | None = None,
    default_country_code: str = "+1",
) -> dict[str, Any]:
    fmt = source_format.strip().lower()
    if fmt == "json":
        if records is not None:
            raw_list = records
        elif raw_text:
            parsed = json.loads(raw_text)
            if not isinstance(parsed, list):
                raise ValueError("JSON raw_text must decode to a list of contact objects")
            raw_list = parsed
        else:
            raise ValueError("Provide records or raw_text for json format")
    elif fmt == "csv":
        if not raw_text:
            raise ValueError("raw_text is required for csv format")
        raw_list = _parse_csv(raw_text)
    elif fmt == "vcard":
        if not raw_text:
            raise ValueError("raw_text is required for vcard format")
        raw_list = _parse_vcard(raw_text)
    else:
        raise ValueError(f"Unsupported source_format: {source_format!r}")

    contacts: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_list):
        if not isinstance(item, dict):
            raise ValueError(f"Contact entry at index {idx} must be an object")
        rec, item_warns = _canonicalize_record(item, default_country_code)
        contacts.append(rec)
        if item_warns:
            warnings.append({"index": idx, "name": rec["name"], "issues": item_warns})

    return {
        "count": len(contacts),
        "valid_email_count": sum(1 for c in contacts if c["email"] and c["email_valid"]),
        "valid_phone_count": sum(1 for c in contacts if c["phone"] and c["phone_valid"]),
        "warning_count": len(warnings),
        "warnings": warnings,
        "contacts": contacts,
    }


def _records_are_duplicates(
    a: dict[str, Any],
    b: dict[str, Any],
    threshold: float,
    cluster_names: list[str] | None = None,
) -> tuple[bool, str]:
    if a["email"] and b["email"] and a["email"] == b["email"]:
        return True, "exact_email"
    if a["phone"] and b["phone"] and a["phone"] == b["phone"]:
        return True, "exact_phone"
    name_b = b["name"].lower()
    if name_b:
        candidates = cluster_names if cluster_names is not None else [a["name"].lower()]
        for name_a in candidates:
            if not name_a:
                continue
            ratio = SequenceMatcher(None, name_a, name_b).ratio()
            if ratio >= threshold:
                org_match = (not a["org"] or not b["org"] or a["org"].lower() == b["org"].lower())
                if org_match:
                    return True, f"fuzzy_name:{ratio:.2f}"
    return False, ""


def merge_duplicate_contacts(
    records: list[dict[str, Any]],
    *,
    similarity_threshold: float = 0.86,
    default_country_code: str = "+1",
) -> dict[str, Any]:
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    if not (0.5 <= float(similarity_threshold) <= 1.0):
        raise ValueError("similarity_threshold must be between 0.5 and 1.0")

    norm = normalize_contacts(
        source_format="json",
        records=records,
        default_country_code=default_country_code,
    )["contacts"]

    merged: list[dict[str, Any]] = []
    cluster_names: list[list[str]] = []
    audit: list[dict[str, Any]] = []
    for idx, rec in enumerate(norm):
        matched_idx = -1
        reason = ""
        for m_idx, target in enumerate(merged):
            is_dup, dup_reason = _records_are_duplicates(
                target, rec, float(similarity_threshold), cluster_names=cluster_names[m_idx]
            )
            if is_dup:
                matched_idx = m_idx
                reason = dup_reason
                break
        if matched_idx < 0:
            entry = dict(rec)
            entry["alt_emails"] = []
            entry["alt_phones"] = []
            entry["merged_count"] = 1
            merged.append(entry)
            cluster_names.append([rec["name"].lower()] if rec["name"] else [])
        else:
            target = merged[matched_idx]
            for field in ("name", "org", "title", "address"):
                if len(rec[field]) > len(target[field]):
                    target[field] = rec[field]
            if rec["name"] and rec["name"].lower() not in cluster_names[matched_idx]:
                cluster_names[matched_idx].append(rec["name"].lower())
            if rec["email"] and rec["email"] != target["email"]:
                if not target["email"]:
                    target["email"] = rec["email"]
                elif rec["email"] not in target["alt_emails"]:
                    target["alt_emails"].append(rec["email"])
            if rec["phone"] and rec["phone"] != target["phone"]:
                if not target["phone"]:
                    target["phone"] = rec["phone"]
                elif rec["phone"] not in target["alt_phones"]:
                    target["alt_phones"].append(rec["phone"])
            target["merged_count"] += 1
            audit.append({"source_index": idx, "merged_into": matched_idx, "reason": reason})

    return {
        "input_count": len(norm),
        "merged_count": len(merged),
        "duplicates_removed": len(norm) - len(merged),
        "merge_audit": audit,
        "contacts": merged,
    }


def _mask_email(email: str, level: str) -> str:
    if not email or level == "none" or "@" not in email:
        return email
    local, domain = email.split("@", 1)
    if level == "full":
        return "***@***"
    prefix = local[:1] if local else "*"
    dom_parts = domain.split(".")
    dom_head = dom_parts[0][:1] + "***" if dom_parts[0] else "***"
    dom_tail = "." + ".".join(dom_parts[1:]) if len(dom_parts) > 1 else ""
    return f"{prefix}***@{dom_head}{dom_tail}"


def _mask_phone(phone: str, level: str) -> str:
    if not phone or level == "none":
        return phone
    if level == "full":
        return "***"
    if len(phone) <= 6:
        return phone[:2] + "***"
    return f"{phone[:3]}****{phone[-4:]}"


def _mask_address(address: str, level: str) -> str:
    if not address or level == "none":
        return address
    if level == "full":
        return "[REDACTED]"
    return address[:6] + "..." if len(address) > 6 else "***"


def _csv_safe(val: str) -> str:
    if val and val[0] in _FORMULA_PREFIXES:
        return "'" + val
    return val


def _escape_vcard(val: str) -> str:
    return val.replace("\\", "\\\\").replace(";", r"\;").replace(",", r"\,").replace("\n", r"\n")


def export_masked_directory(
    records: list[dict[str, Any]],
    *,
    output_format: str = "json",
    mask_level: str = "partial",
    default_country_code: str = "+1",
) -> dict[str, Any]:
    fmt = output_format.strip().lower()
    if fmt not in ("json", "csv", "vcard"):
        raise ValueError(f"Unsupported output_format: {output_format!r}")
    lvl = mask_level.strip().lower()
    if lvl not in ("none", "partial", "full"):
        raise ValueError(f"Unsupported mask_level: {mask_level!r}")

    norm = normalize_contacts(
        source_format="json",
        records=records,
        default_country_code=default_country_code,
    )["contacts"]

    masked = [
        {
            "name": c["name"],
            "email": _mask_email(c["email"], lvl),
            "phone": _mask_phone(c["phone"], lvl),
            "org": c["org"],
            "title": c["title"],
            "address": _mask_address(c["address"], lvl),
        }
        for c in norm
    ]

    if fmt == "json":
        content = json.dumps(masked, ensure_ascii=False, indent=2)
    elif fmt == "csv":
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=["name", "email", "phone", "org", "title", "address"])
        writer.writeheader()
        for row in masked:
            writer.writerow({k: _csv_safe(str(v)) for k, v in row.items()})
        content = buf.getvalue()
    else:
        cards: list[str] = []
        for c in masked:
            lines = ["BEGIN:VCARD", "VERSION:3.0", f"FN:{_escape_vcard(c['name'])}"]
            if c["org"]:
                lines.append(f"ORG:{_escape_vcard(c['org'])}")
            if c["title"]:
                lines.append(f"TITLE:{_escape_vcard(c['title'])}")
            if c["email"]:
                lines.append(f"EMAIL:{_escape_vcard(c['email'])}")
            if c["phone"]:
                lines.append(f"TEL:{_escape_vcard(c['phone'])}")
            if c["address"]:
                lines.append(f"ADR:;;{_escape_vcard(c['address'])};;;;")
            lines.append("END:VCARD")
            cards.append("\r\n".join(lines))
        content = "\r\n".join(cards)

    return {
        "output_format": fmt,
        "mask_level": lvl,
        "count": len(masked),
        "content": content,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "normalize_contacts":
            return {
                "ok": True,
                "result": normalize_contacts(
                    source_format=str(args.get("source_format", "json")),
                    records=args.get("records"),
                    raw_text=args.get("raw_text"),
                    default_country_code=str(args.get("default_country_code", "+1")),
                ),
            }
        if tool_name == "merge_duplicate_contacts":
            return {
                "ok": True,
                "result": merge_duplicate_contacts(
                    records=args["records"],
                    similarity_threshold=float(args.get("similarity_threshold", 0.86)),
                    default_country_code=str(args.get("default_country_code", "+1")),
                ),
            }
        if tool_name == "export_masked_directory":
            return {
                "ok": True,
                "result": export_masked_directory(
                    records=args["records"],
                    output_format=str(args.get("output_format", "json")),
                    mask_level=str(args.get("mask_level", "partial")),
                    default_country_code=str(args.get("default_country_code", "+1")),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Contact Clean Vault CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON --args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(parsed.tool, args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
