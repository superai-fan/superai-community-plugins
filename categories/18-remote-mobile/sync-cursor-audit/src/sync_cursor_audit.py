"""Pagination Cursor & Delta-Sync Token Auditor - stdlib only.

Audits opaque cursor pagination and delta-sync sequences for duplicates, gaps,
ordering inversions, cursor loops, TTL expiry, and backfill restart safety.
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
import time
from typing import Any

PLUGIN_ID = "superai-sync-cursor-audit"

_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_pagination_pages",
        "description": "Audit a sequence of cursor-paginated pages for duplicates, loops, ordering inversions, empty non-final pages, and has_more mismatches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pages": {"type": "array", "description": "List of {cursor_in, next_cursor, has_more, items} page dicts."},
                "sort_order": {"type": "string", "enum": ["asc", "desc"], "description": "Expected sort order for sort_key (default asc)."},
                "id_field": {"type": "string", "description": "Item unique identifier field name (default id)."},
                "sort_field": {"type": "string", "description": "Optional field name checked for monotonicity (default seq or id)."},
            },
            "required": ["pages"],
        },
    },
    {
        "name": "inspect_cursor_token",
        "description": "Safely encode or decode a URL-safe base64 JSON cursor token and inspect version/expiry metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["decode", "encode"], "description": "Operation mode (default decode)."},
                "token": {"type": "string", "description": "Opaque cursor token string (required for decode)."},
                "claims": {"type": "object", "description": "Cursor JSON claims dict (required for encode)."},
                "now": {"type": "integer", "description": "Optional current Unix epoch timestamp for TTL check."},
                "max_token_bytes": {"type": "integer", "description": "Soft byte-size limit for opaque cursor tokens (default 256)."},
            },
        },
    },
    {
        "name": "check_backfill_safety",
        "description": "Verify delta-sync watermark monotonicity and detect missing sequence IDs or unsafe checkpoint restarts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "synced_ids": {"type": "array", "items": {"type": "integer"}, "description": "Ordered or unordered integer sequence IDs synced."},
                "checkpoints": {"type": "array", "items": {"type": "integer"}, "description": "Optional persisted watermark checkpoints."},
                "expected_start": {"type": "integer", "description": "Optional expected starting sequence ID."},
                "expected_end": {"type": "integer", "description": "Optional expected ending sequence ID."},
            },
            "required": ["synced_ids"],
        },
    },
    {
        "name": "compute_pagination_metrics",
        "description": "Compute pagination efficiency, duplicate waste rate, fill ratio, and recommended page size.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pages": {"type": "array", "description": "List of page dicts with items."},
                "target_page_size": {"type": "integer", "description": "Configured page size limit (default 50)."},
                "id_field": {"type": "string", "description": "Item unique identifier field name (default id)."},
            },
            "required": ["pages"],
        },
    },
]


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + padding).encode("ascii"))


def audit_pagination_pages(
    pages: list[dict[str, Any]],
    sort_order: str = "asc",
    id_field: str = "id",
    sort_field: str | None = None,
) -> dict[str, Any]:
    """Audit cursor-paginated pages for duplicates, loops, inversions, and invariants."""
    if not isinstance(pages, list) or not pages:
        return {
            "passed": False,
            "page_count": 0,
            "findings": [{"rule_id": "SCA-PAG-000", "severity": "HIGH", "message": "pages must be a non-empty list."}],
        }

    order = str(sort_order or "asc").strip().lower()
    if order not in ("asc", "desc"):
        raise ValueError("sort_order must be 'asc' or 'desc'")
    id_key = str(id_field or "id")
    s_key = str(sort_field or id_key)

    seen_ids: set[Any] = set()
    duplicate_ids: list[Any] = []
    seen_cursors: set[str] = set()
    inversions: list[dict[str, Any]] = []
    findings: list[dict[str, str]] = []
    prev_sort_val: Any = None
    total_items = 0

    for p_idx, page in enumerate(pages):
        if not isinstance(page, dict):
            findings.append({"rule_id": "SCA-PAG-001", "severity": "HIGH", "message": f"pages[{p_idx}] must be an object."})
            continue
        cursor_in = page.get("cursor_in")
        next_cursor = page.get("next_cursor")
        has_more = bool(page.get("has_more", next_cursor is not None))
        items = page.get("items") or []
        if not isinstance(items, list):
            findings.append({"rule_id": "SCA-PAG-002", "severity": "HIGH", "message": f"pages[{p_idx}].items must be a list."})
            continue

        if cursor_in is not None:
            cin = str(cursor_in)
            if cin in seen_cursors:
                findings.append({"rule_id": "SCA-PAG-003", "severity": "HIGH", "message": f"Cursor loop detected at page {p_idx}: '{cin[:32]}' already visited."})
            seen_cursors.add(cin)

        if next_cursor is not None and cursor_in is not None and str(next_cursor) == str(cursor_in):
            findings.append({"rule_id": "SCA-PAG-004", "severity": "HIGH", "message": f"Page {p_idx} next_cursor equals cursor_in (infinite loop)."})

        if has_more and not next_cursor:
            findings.append({"rule_id": "SCA-PAG-005", "severity": "HIGH", "message": f"Page {p_idx} sets has_more=true without next_cursor."})
        if not has_more and next_cursor:
            findings.append({"rule_id": "SCA-PAG-006", "severity": "MEDIUM", "message": f"Page {p_idx} emits next_cursor despite has_more=false."})
        if has_more and not items:
            findings.append({"rule_id": "SCA-PAG-007", "severity": "MEDIUM", "message": f"Page {p_idx} is empty yet reports has_more=true."})

        for item in items:
            total_items += 1
            if isinstance(item, dict):
                item_id = item.get(id_key)
                sort_val = item.get(s_key, item_id)
            else:
                item_id = item
                sort_val = item

            if item_id in seen_ids:
                duplicate_ids.append(item_id)
            else:
                seen_ids.add(item_id)

            if prev_sort_val is not None and sort_val is not None:
                try:
                    inverted = (sort_val < prev_sort_val) if order == "asc" else (sort_val > prev_sort_val)
                except TypeError:
                    inverted = False
                if inverted:
                    inversions.append({"page": p_idx, "prev": prev_sort_val, "current": sort_val})
            prev_sort_val = sort_val

    if duplicate_ids:
        findings.append(
            {
                "rule_id": "SCA-PAG-008",
                "severity": "HIGH",
                "message": f"Detected {len(duplicate_ids)} duplicate record(s) across pages (sample: {duplicate_ids[:5]}).",
            }
        )
    if inversions:
        findings.append(
            {
                "rule_id": "SCA-PAG-009",
                "severity": "HIGH",
                "message": f"Detected {len(inversions)} ordering inversion(s) for expected {order} sort on '{s_key}'.",
            }
        )

    counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    max_sev = 0
    for f in findings:
        counts[f["severity"]] += 1
        max_sev = max(max_sev, _SEVERITY_RANK[f["severity"]])

    return {
        "passed": max_sev < _SEVERITY_RANK["HIGH"],
        "page_count": len(pages),
        "total_items": total_items,
        "unique_items": len(seen_ids),
        "duplicate_count": len(duplicate_ids),
        "duplicate_ids": duplicate_ids[:20],
        "inversion_count": len(inversions),
        "inversions": inversions[:20],
        "counts": counts,
        "findings": findings,
    }


def inspect_cursor_token(
    action: str = "decode",
    token: str | None = None,
    claims: dict[str, Any] | None = None,
    now: int | None = None,
    max_token_bytes: int = 256,
) -> dict[str, Any]:
    """Safely encode or decode URL-safe base64 JSON cursor tokens with TTL checks."""
    act = str(action or "decode").strip().lower()
    cap = max(32, min(4096, int(max_token_bytes)))

    if act == "encode":
        if not isinstance(claims, dict) or not claims:
            raise ValueError("claims must be a non-empty object when action='encode'")
        raw = json.dumps(claims, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
        encoded = _b64u_encode(raw)
        return {
            "action": "encode",
            "token": encoded,
            "token_bytes": len(encoded.encode("ascii")),
            "exceeds_soft_limit": len(encoded.encode("ascii")) > cap,
            "claims": claims,
        }

    if act != "decode":
        raise ValueError(f"Unsupported action '{act}' (expected encode or decode)")
    if not isinstance(token, str) or not token.strip():
        raise ValueError("token must be a non-empty string when action='decode'")

    tok = token.strip()
    tok_bytes = len(tok.encode("utf-8"))
    warnings: list[str] = []
    if tok_bytes > cap:
        warnings.append(f"Cursor token size ({tok_bytes}B) exceeds soft limit ({cap}B).")

    try:
        decoded = json.loads(_b64u_decode(tok).decode("utf-8"))
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return {
            "action": "decode",
            "valid": False,
            "reason": f"invalid_cursor_encoding: {exc}",
            "token_bytes": tok_bytes,
            "warnings": warnings,
            "claims": None,
        }

    if not isinstance(decoded, dict):
        return {
            "action": "decode",
            "valid": False,
            "reason": "cursor_payload_not_object",
            "token_bytes": tok_bytes,
            "warnings": warnings,
            "claims": None,
        }

    current_ts = int(time.time()) if now is None else int(now)
    expired = False
    remaining_sec = None
    if "exp" in decoded:
        try:
            exp_ts = int(decoded["exp"])
            remaining_sec = exp_ts - current_ts
            expired = remaining_sec <= 0
            if expired:
                warnings.append("Cursor token is expired; caller must restart sync from last committed watermark.")
        except (TypeError, ValueError):
            warnings.append("Cursor 'exp' claim is non-integer.")

    if "v" not in decoded:
        warnings.append("Cursor omits schema version claim 'v'; versioning aids zero-downtime migrations.")

    return {
        "action": "decode",
        "valid": not expired,
        "reason": "expired" if expired else "ok",
        "expired": expired,
        "remaining_seconds": remaining_sec,
        "token_bytes": tok_bytes,
        "claims": decoded,
        "warnings": warnings,
    }


def check_backfill_safety(
    synced_ids: list[int],
    checkpoints: list[int] | None = None,
    expected_start: int | None = None,
    expected_end: int | None = None,
) -> dict[str, Any]:
    """Check delta-sync sequence gaps and checkpoint watermark monotonicity."""
    if not isinstance(synced_ids, list):
        raise ValueError("synced_ids must be a list of integers")
    ids_sorted = sorted(set(int(x) for x in synced_ids))
    dup_count = len(synced_ids) - len(ids_sorted)

    gaps: list[dict[str, int]] = []
    if ids_sorted:
        lo = ids_sorted[0] if expected_start is None else int(expected_start)
        hi = ids_sorted[-1] if expected_end is None else int(expected_end)
        id_set = set(ids_sorted)
        cur = lo
        while cur <= hi:
            if cur not in id_set:
                gap_start = cur
                while cur <= hi and cur not in id_set:
                    cur += 1
                gaps.append({"start": gap_start, "end": cur - 1, "missing_count": cur - gap_start})
            else:
                cur += 1

    watermark_monotonic = True
    if checkpoints is not None:
        cp_list = [int(c) for c in checkpoints]
        for i in range(1, len(cp_list)):
            if cp_list[i] < cp_list[i - 1]:
                watermark_monotonic = False
                break

    missing_total = sum(g["missing_count"] for g in gaps)
    safe = (missing_total == 0) and watermark_monotonic and (dup_count == 0)
    return {
        "safe": safe,
        "unique_synced": len(ids_sorted),
        "duplicate_count": dup_count,
        "missing_total": missing_total,
        "gap_count": len(gaps),
        "gaps": gaps[:20],
        "watermark_monotonic": watermark_monotonic,
        "high_watermark": ids_sorted[-1] if ids_sorted else None,
        "low_watermark": ids_sorted[0] if ids_sorted else None,
    }


def compute_pagination_metrics(
    pages: list[dict[str, Any]],
    target_page_size: int = 50,
    id_field: str = "id",
) -> dict[str, Any]:
    """Compute fill ratio, duplicate waste, and recommended page size."""
    if not isinstance(pages, list) or not pages:
        raise ValueError("pages must be a non-empty list")
    target_sz = max(1, int(target_page_size))
    id_key = str(id_field or "id")

    seen: set[Any] = set()
    total_items = 0
    non_final_sizes: list[int] = []
    for idx, page in enumerate(pages):
        items = page.get("items") or []
        total_items += len(items)
        if idx < len(pages) - 1:
            non_final_sizes.append(len(items))
        for it in items:
            seen.add(it.get(id_key) if isinstance(it, dict) else it)

    unique = len(seen)
    dup_waste_pct = round(((total_items - unique) / total_items) * 100.0, 2) if total_items else 0.0
    capacity = len(pages) * target_sz
    fill_ratio = round((total_items / capacity) * 100.0, 2) if capacity else 0.0
    avg_items = round(total_items / len(pages), 2)

    if dup_waste_pct > 5.0:
        rec_size = max(1, target_sz // 2)
        advice = "High duplicate rate detected; shrink page size or pin queries to a consistent snapshot watermark."
    elif len(pages) > 10 and avg_items >= target_sz * 0.9:
        rec_size = min(500, target_sz * 2)
        advice = "Pages consistently full across many round-trips; consider increasing page size."
    else:
        rec_size = target_sz
        advice = "Current page size is well balanced."

    return {
        "page_count": len(pages),
        "target_page_size": target_sz,
        "total_items": total_items,
        "unique_items": unique,
        "avg_items_per_page": avg_items,
        "fill_ratio_pct": fill_ratio,
        "duplicate_waste_pct": dup_waste_pct,
        "recommended_page_size": rec_size,
        "advice": advice,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "audit_pagination_pages":
        return audit_pagination_pages(
            pages=args["pages"],
            sort_order=args.get("sort_order", "asc"),
            id_field=args.get("id_field", "id"),
            sort_field=args.get("sort_field"),
        )
    if name == "inspect_cursor_token":
        return inspect_cursor_token(
            action=args.get("action", "decode"),
            token=args.get("token"),
            claims=args.get("claims"),
            now=args.get("now"),
            max_token_bytes=args.get("max_token_bytes", 256),
        )
    if name == "check_backfill_safety":
        return check_backfill_safety(
            synced_ids=args["synced_ids"],
            checkpoints=args.get("checkpoints"),
            expected_start=args.get("expected_start"),
            expected_end=args.get("expected_end"),
        )
    if name == "compute_pagination_metrics":
        return compute_pagination_metrics(
            pages=args["pages"],
            target_page_size=args.get("target_page_size", 50),
            id_field=args.get("id_field", "id"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pagination Cursor & Delta-Sync Token Auditor CLI")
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
