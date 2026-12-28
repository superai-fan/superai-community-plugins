"""Offline HMAC-signed event check-in code and SVG ticket card kit (pure stdlib)."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-qr-batch-checkin"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "issue_ticket_batch",
        "description": "Issue HMAC-SHA256-signed check-in codes and SVG ticket matrices for attendees.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_id": {"type": "string"},
                "signing_key": {"type": "string", "description": "Caller-provided ephemeral HMAC key."},
                "attendees": {"type": "array", "items": {"type": "object"}},
                "expires_epoch": {"type": "integer"},
                "include_svg": {"type": "boolean"},
            },
            "required": ["event_id", "signing_key", "attendees"],
        },
    },
    {
        "name": "verify_checkin_code",
        "description": "Verify a check-in code signature, event_id, and expiry in constant time.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "event_id": {"type": "string"},
                "signing_key": {"type": "string"},
                "now_epoch": {"type": "integer"},
            },
            "required": ["code", "event_id", "signing_key"],
        },
    },
    {
        "name": "redeem_ticket_offline",
        "description": "Process offline scan records and detect invalid, expired, or duplicate check-ins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_id": {"type": "string"},
                "signing_key": {"type": "string"},
                "scans": {"type": "array", "items": {"type": "object"}},
                "now_epoch": {"type": "integer"},
                "already_redeemed": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["event_id", "signing_key", "scans"],
        },
    },
    {
        "name": "render_ticket_sheet_html",
        "description": "Render a printable zero-CDN HTML contact sheet of issued ticket cards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_id": {"type": "string"},
                "signing_key": {"type": "string"},
                "attendees": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "expires_epoch": {"type": "integer"},
            },
            "required": ["event_id", "signing_key", "attendees"],
        },
    },
]


def _sanitize_field(val: str, name: str) -> str:
    cleaned = str(val or "").strip()
    if not cleaned or "|" in cleaned:
        raise ValueError(f"{name} must be non-empty and must not contain '|'")
    return cleaned


def _sign_body(body: str, signing_key: str) -> str:
    digest = hmac.new(signing_key.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()
    return digest[:16].upper()


def _build_matrix_svg(code: str, size_px: int = 126) -> str:
    """Render a deterministic 21x21 inline SVG matrix with finder corners."""
    n = 21
    cell = size_px / n
    grid = [[False] * n for _ in range(n)]

    def _draw_finder(r0: int, c0: int) -> None:
        for r in range(7):
            for c in range(7):
                border = r in (0, 6) or c in (0, 6)
                center = 2 <= r <= 4 and 2 <= c <= 4
                grid[r0 + r][c0 + c] = border or center

    _draw_finder(0, 0)
    _draw_finder(0, n - 7)
    _draw_finder(n - 7, 0)

    digest_bytes = hashlib.sha256(code.encode("utf-8")).digest() + hashlib.sha512(code.encode("utf-8")).digest()
    bits: list[bool] = []
    for byte in digest_bytes:
        for shift in range(7, -1, -1):
            bits.append(bool((byte >> shift) & 1))

    bi = 0
    for r in range(n):
        for c in range(n):
            in_tl = r < 8 and c < 8
            in_tr = r < 8 and c >= n - 8
            in_bl = r >= n - 8 and c < 8
            if in_tl or in_tr or in_bl:
                continue
            grid[r][c] = bits[bi % len(bits)]
            bi += 1

    rects = [
        f'<rect x="{c * cell:.2f}" y="{r * cell:.2f}" width="{cell + 0.15:.2f}" height="{cell + 0.15:.2f}" fill="#111827"/>'
        for r in range(n)
        for c in range(n)
        if grid[r][c]
    ]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size_px}" height="{size_px}" '
        f'viewBox="0 0 {size_px} {size_px}" role="img" aria-label="Check-in matrix">'
        f'<rect width="{size_px}" height="{size_px}" fill="#ffffff"/>'
        + "".join(rects)
        + "</svg>"
    )


def issue_ticket_batch(
    event_id: str,
    signing_key: str,
    attendees: list[dict[str, Any]],
    expires_epoch: int = 0,
    include_svg: bool = True,
) -> dict[str, Any]:
    """Sign attendee check-in tickets with caller-provided ephemeral key."""
    ev = _sanitize_field(event_id, "event_id")
    if not isinstance(signing_key, str) or len(signing_key) < 8:
        raise ValueError("signing_key must be a string of at least 8 characters")
    if not isinstance(attendees, list) or not attendees:
        raise ValueError("attendees must be a non-empty list")
    if isinstance(expires_epoch, bool) or not isinstance(expires_epoch, int) or expires_epoch < 0:
        raise ValueError("expires_epoch must be a non-negative integer")

    tickets: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, att in enumerate(attendees):
        if not isinstance(att, dict) or "id" not in att:
            raise ValueError(f"attendees[{idx}] must include id")
        aid = _sanitize_field(str(att["id"]), f"attendees[{idx}].id")
        if aid in seen_ids:
            raise ValueError(f"Duplicate attendee id: {aid}")
        seen_ids.add(aid)
        tier = _sanitize_field(str(att.get("tier") or "STD"), f"attendees[{idx}].tier")
        name = str(att.get("name") or aid).strip()
        seat = str(att.get("seat") or "-").strip()
        body = f"TKT1|{ev}|{aid}|{tier}|{expires_epoch}"
        sig = _sign_body(body, signing_key)
        code = f"{body}|{sig}"
        item: dict[str, Any] = {
            "attendee_id": aid,
            "name": name,
            "tier": tier,
            "seat": seat,
            "event_id": ev,
            "expires_epoch": expires_epoch,
            "code": code,
            "short_id": sig[:8],
        }
        if include_svg:
            item["svg_matrix"] = _build_matrix_svg(code)
        tickets.append(item)

    return {
        "plugin_id": PLUGIN_ID,
        "event_id": ev,
        "ticket_count": len(tickets),
        "tickets": tickets,
    }


def verify_checkin_code(
    code: str,
    event_id: str,
    signing_key: str,
    now_epoch: int | None = None,
) -> dict[str, Any]:
    """Verify check-in code format, signature (constant-time), event ID, and expiry."""
    if not isinstance(code, str) or not isinstance(signing_key, str) or len(signing_key) < 8:
        raise ValueError("Invalid code or signing_key")
    parts = code.strip().split("|")
    if len(parts) != 6 or parts[0] != "TKT1":
        return {"plugin_id": PLUGIN_ID, "valid": False, "reason": "malformed_code"}
    prefix, ev, aid, tier, exp_str, sig = parts
    try:
        exp = int(exp_str)
    except ValueError:
        return {"plugin_id": PLUGIN_ID, "valid": False, "reason": "invalid_expiry"}

    body = f"{prefix}|{ev}|{aid}|{tier}|{exp}"
    expected_sig = _sign_body(body, signing_key)
    if not hmac.compare_digest(sig.upper(), expected_sig):
        return {"plugin_id": PLUGIN_ID, "valid": False, "reason": "invalid_signature"}
    if ev != event_id.strip():
        return {"plugin_id": PLUGIN_ID, "valid": False, "reason": "wrong_event", "ticket_event_id": ev}
    if exp > 0 and now_epoch is not None and int(now_epoch) > exp:
        return {"plugin_id": PLUGIN_ID, "valid": False, "reason": "expired", "attendee_id": aid, "expires_epoch": exp}

    return {
        "plugin_id": PLUGIN_ID,
        "valid": True,
        "reason": "ok",
        "event_id": ev,
        "attendee_id": aid,
        "tier": tier,
        "expires_epoch": exp,
        "short_id": expected_sig[:8],
    }


def redeem_ticket_offline(
    event_id: str,
    signing_key: str,
    scans: list[dict[str, Any]],
    now_epoch: int | None = None,
    already_redeemed: list[str] | None = None,
) -> dict[str, Any]:
    """Process offline check-in scans and catch duplicate or invalid redemptions."""
    if not isinstance(scans, list):
        raise ValueError("scans must be a list")
    redeemed: dict[str, dict[str, Any]] = {
        str(aid): {"scanner_id": "preloaded", "timestamp": None} for aid in (already_redeemed or [])
    }
    results: list[dict[str, Any]] = []
    counts = {"accepted": 0, "duplicate": 0, "rejected": 0}

    for idx, scan in enumerate(scans):
        if not isinstance(scan, dict) or "code" not in scan:
            raise ValueError(f"scans[{idx}] must include code")
        code = str(scan["code"])
        scanner = str(scan.get("scanner_id") or "gate-1")
        ts = scan.get("timestamp")
        scan_now = now_epoch if ts is None else (int(ts) if isinstance(ts, int) else now_epoch)
        ver = verify_checkin_code(code, event_id, signing_key, now_epoch=scan_now)
        if not ver["valid"]:
            counts["rejected"] += 1
            results.append({"index": idx, "status": "rejected", "reason": ver["reason"], "scanner_id": scanner})
            continue
        aid = ver["attendee_id"]
        if aid in redeemed:
            counts["duplicate"] += 1
            results.append({
                "index": idx,
                "status": "duplicate",
                "attendee_id": aid,
                "scanner_id": scanner,
                "first_redeemed_by": redeemed[aid]["scanner_id"],
            })
            continue
        redeemed[aid] = {"scanner_id": scanner, "timestamp": ts}
        counts["accepted"] += 1
        results.append({"index": idx, "status": "accepted", "attendee_id": aid, "tier": ver["tier"], "scanner_id": scanner})

    return {
        "plugin_id": PLUGIN_ID,
        "event_id": event_id,
        "counts": counts,
        "unique_attendees_checked_in": len(redeemed),
        "results": results,
    }


def render_ticket_sheet_html(
    event_id: str,
    signing_key: str,
    attendees: list[dict[str, Any]],
    title: str = "Event Check-In Ticket Sheet",
    expires_epoch: int = 0,
) -> dict[str, Any]:
    """Build a zero-CDN, zero-JS printable HTML sheet of check-in ticket cards."""
    batch = issue_ticket_batch(
        event_id=event_id,
        signing_key=signing_key,
        attendees=attendees,
        expires_epoch=expires_epoch,
        include_svg=True,
    )
    cards = []
    for t in batch["tickets"]:
        cards.append(
            '<article class="card">'
            f'<div class="meta"><h2>{html.escape(t["name"])}</h2>'
            f'<p><strong>ID:</strong> {html.escape(t["attendee_id"])}</p>'
            f'<p><strong>Tier:</strong> {html.escape(t["tier"])} | <strong>Seat:</strong> {html.escape(t["seat"])}</p>'
            f'<p class="sig">Ref #{html.escape(t["short_id"])}</p></div>'
            f'<div class="qr">{t["svg_matrix"]}</div>'
            "</article>"
        )
    doc = (
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"<title>{html.escape(title)}</title>"
        "<style>"
        "body{font-family:system-ui,sans-serif;margin:24px;background:#f8fafc;color:#0f172a}"
        "h1{font-size:20px;margin-bottom:16px}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(310px,1fr));gap:16px}"
        ".card{display:flex;justify-content:space-between;align-items:center;padding:14px;"
        "background:#fff;border:1px solid #cbd5e1;border-radius:10px;break-inside:avoid}"
        ".meta h2{margin:0 0 6px;font-size:16px}.meta p{margin:3px 0;font-size:13px}"
        ".sig{font-family:monospace;color:#475569}@media print{body{background:#fff;margin:8px}}"
        "</style></head><body>"
        f"<h1>{html.escape(title)} ({html.escape(batch['event_id'])})</h1>"
        '<section class="grid">' + "".join(cards) + "</section></body></html>"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "event_id": batch["event_id"],
        "ticket_count": batch["ticket_count"],
        "html": doc,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for qr-batch-checkin."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "issue_ticket_batch":
        return issue_ticket_batch(**args)
    if name == "verify_checkin_code":
        return verify_checkin_code(**args)
    if name == "redeem_ticket_offline":
        return redeem_ticket_offline(**args)
    if name == "render_ticket_sheet_html":
        return render_ticket_sheet_html(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Offline HMAC check-in code and ticket card kit.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
