"""Mobile-First Command & Approval Bridge - stdlib only.

Builds zero-CDN mobile-viewport approval cards (HTML + JSON), signs and verifies
caller-keyed HMAC-SHA256 TTL approval tokens with constant-time comparison, and
compresses verbose command logs into collapsible mobile sections.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import html
import json
import re
import secrets
import sys
import time
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-mobile-card-bridge"

TOKEN_VERSION = "v1"
MIN_SECRET_BYTES = 16
MAX_TTL_SECONDS = 86400 * 7
DEFAULT_TTL_SECONDS = 900
DEFAULT_MAX_SKEW_SECONDS = 30
VALID_RISK_LEVELS = ("low", "medium", "high", "critical")
VALID_ACTIONS = ("approve", "reject", "defer")

_RISK_PALETTE: dict[str, dict[str, str]] = {
    "low": {"bg": "#e8f5e9", "fg": "#1b5e20", "border": "#66bb6a", "label": "LOW"},
    "medium": {"bg": "#fff8e1", "fg": "#8d4e00", "border": "#ffca28", "label": "MEDIUM"},
    "high": {"bg": "#fff3e0", "fg": "#b71c1c", "border": "#fb8c00", "label": "HIGH"},
    "critical": {"bg": "#ffebee", "fg": "#7f0000", "border": "#e53935", "label": "CRITICAL"},
}

_THEME_PALETTE: dict[str, dict[str, str]] = {
    "light": {
        "page_bg": "#f5f7fa",
        "card_bg": "#ffffff",
        "text": "#1f2933",
        "muted": "#52606d",
        "border": "#d9e2ec",
        "detail_bg": "#f0f4f8",
    },
    "dark": {
        "page_bg": "#10161d",
        "card_bg": "#1a232e",
        "text": "#f0f4f8",
        "muted": "#9fb3c8",
        "border": "#334e68",
        "detail_bg": "#243b53",
    },
}

_CARD_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]{1,63}$"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_approval_card",
        "description": "Build a zero-CDN mobile-viewport approval card in structured JSON and self-contained escaped HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "card_id": {"type": "string", "description": "Unique approval card identifier."},
                "title": {"type": "string", "description": "Short mobile-friendly card title."},
                "requester": {"type": "string", "description": "Caller or service requesting approval."},
                "action_summary": {"type": "string", "description": "Concise description of the pending action."},
                "risk_level": {"type": "string", "enum": list(VALID_RISK_LEVELS), "description": "Risk badge level."},
                "metadata": {"type": "object", "description": "Optional flat key-value details."},
                "expires_at": {"type": "integer", "description": "Optional Unix epoch expiration timestamp."},
                "theme": {"type": "string", "enum": ["light", "dark"], "description": "Card color theme (default light)."},
                "actions": {"type": "array", "description": "Optional action button specs with action/label/token."},
                "log_excerpt": {"type": "string", "description": "Optional log snippet folded into a details block."},
            },
            "required": ["card_id", "title", "requester", "action_summary"],
        },
    },
    {
        "name": "sign_approval_token",
        "description": "Sign an HMAC-SHA256 TTL approval token bound to card_id, action, and actor using a caller-provided ephemeral key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "secret_key": {"type": "string", "description": "Caller-provided ephemeral secret key (>= 16 UTF-8 bytes)."},
                "card_id": {"type": "string", "description": "Approval card identifier."},
                "action": {"type": "string", "enum": list(VALID_ACTIONS), "description": "Authorized action name."},
                "actor": {"type": "string", "description": "Approver identity string."},
                "ttl_seconds": {"type": "integer", "description": "Token lifetime in seconds (default 900)."},
                "issued_at": {"type": "integer", "description": "Optional Unix epoch issue time (defaults to now)."},
                "nonce": {"type": "string", "description": "Optional replay-protection nonce."},
                "scope": {"type": "string", "description": "Optional scope label."},
            },
            "required": ["secret_key", "card_id", "action", "actor"],
        },
    },
    {
        "name": "verify_approval_token",
        "description": "Verify an HMAC-SHA256 approval token using constant-time hmac.compare_digest, TTL checks, and optional nonce replay checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "secret_key": {"type": "string", "description": "Caller-provided ephemeral secret key."},
                "token": {"type": "string", "description": "Token string emitted by sign_approval_token."},
                "expected_card_id": {"type": "string", "description": "Expected card_id claim."},
                "expected_action": {"type": "string", "enum": list(VALID_ACTIONS), "description": "Expected action claim."},
                "expected_actor": {"type": "string", "description": "Optional expected actor claim."},
                "now": {"type": "integer", "description": "Optional current Unix epoch timestamp."},
                "max_clock_skew": {"type": "integer", "description": "Allowed clock skew in seconds (default 30)."},
                "used_nonces": {"type": "array", "items": {"type": "string"}, "description": "Optional already-consumed nonces."},
            },
            "required": ["secret_key", "token"],
        },
    },
    {
        "name": "compress_mobile_log",
        "description": "Compress long terminal/CI logs into collapsible mobile-friendly groups prioritizing warnings and errors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {"type": "string", "description": "Raw multi-line log text."},
                "max_line_chars": {"type": "integer", "description": "Maximum characters kept per line (default 140)."},
                "max_groups": {"type": "integer", "description": "Maximum output groups (default 30)."},
                "include_html": {"type": "boolean", "description": "Include zero-CDN HTML <details> snippet (default true)."},
            },
            "required": ["log_text"],
        },
    },
]


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + padding).encode("ascii"))


def _validate_secret_key(secret_key: str) -> bytes:
    if not isinstance(secret_key, str) or not secret_key:
        raise ValueError("secret_key must be a non-empty caller-provided string")
    raw = secret_key.encode("utf-8")
    if len(raw) < MIN_SECRET_BYTES:
        raise ValueError(f"secret_key must be at least {MIN_SECRET_BYTES} UTF-8 bytes")
    return raw


def _format_epoch_utc(epoch: int | None) -> str:
    if epoch is None:
        return ""
    return datetime.fromtimestamp(int(epoch), tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _canonical_claims_bytes(claims: dict[str, Any]) -> bytes:
    return json.dumps(claims, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def sign_approval_token(
    secret_key: str,
    card_id: str,
    action: str,
    actor: str,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
    issued_at: int | None = None,
    nonce: str | None = None,
    scope: str = "approval",
) -> dict[str, Any]:
    """Create a signed HMAC-SHA256 TTL approval token using a caller key."""
    key_bytes = _validate_secret_key(secret_key)

    cid = str(card_id or "").strip()
    if not re.match(_CARD_ID_PATTERN, cid):
        raise ValueError(f"Invalid card_id '{cid}'")

    act = str(action or "").strip().lower()
    if act not in VALID_ACTIONS:
        raise ValueError(f"Invalid action '{act}' (expected one of {', '.join(VALID_ACTIONS)})")

    actor_str = str(actor or "").strip()
    if not actor_str or len(actor_str) > 80:
        raise ValueError("actor must be a non-empty string up to 80 characters")

    if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int) or ttl_seconds <= 0 or ttl_seconds > MAX_TTL_SECONDS:
        raise ValueError(f"ttl_seconds must be an integer between 1 and {MAX_TTL_SECONDS}")

    iat = int(time.time()) if issued_at is None else int(issued_at)
    exp = iat + ttl_seconds
    token_nonce = str(nonce).strip() if nonce else secrets.token_hex(8)
    if len(token_nonce) < 6 or len(token_nonce) > 64:
        raise ValueError("nonce length must be between 6 and 64 characters")

    claims: dict[str, Any] = {
        "v": TOKEN_VERSION,
        "cid": cid,
        "act": act,
        "sub": actor_str,
        "scp": str(scope or "approval")[:40],
        "iat": iat,
        "exp": exp,
        "jti": token_nonce,
    }
    payload_b64 = _b64u_encode(_canonical_claims_bytes(claims))
    signing_input = f"{TOKEN_VERSION}.{payload_b64}".encode("ascii")
    sig_bytes = hmac.new(key_bytes, signing_input, hashlib.sha256).digest()
    token = f"{TOKEN_VERSION}.{payload_b64}.{_b64u_encode(sig_bytes)}"

    return {
        "token": token,
        "version": TOKEN_VERSION,
        "algorithm": "HMAC-SHA256",
        "claims": claims,
        "expires_at_utc": _format_epoch_utc(exp),
    }


def verify_approval_token(
    secret_key: str,
    token: str,
    expected_card_id: str | None = None,
    expected_action: str | None = None,
    expected_actor: str | None = None,
    now: int | None = None,
    max_clock_skew: int = DEFAULT_MAX_SKEW_SECONDS,
    used_nonces: list[str] | set[str] | None = None,
) -> dict[str, Any]:
    """Verify an HMAC-SHA256 approval token in constant time with TTL & binding checks."""
    key_bytes = _validate_secret_key(secret_key)

    def _fail(reason: str, claims: dict[str, Any] | None = None) -> dict[str, Any]:
        return {"valid": False, "reason": reason, "claims": claims, "remaining_seconds": 0}

    if not isinstance(token, str) or not token.strip():
        return _fail("token_missing")

    parts = token.strip().split(".")
    if len(parts) != 3:
        return _fail("malformed_token")

    version, payload_b64, sig_b64 = parts
    if version != TOKEN_VERSION:
        return _fail("unsupported_version")

    signing_input = f"{version}.{payload_b64}".encode("ascii", errors="ignore")
    expected_sig_bytes = hmac.new(key_bytes, signing_input, hashlib.sha256).digest()
    expected_sig_b64 = _b64u_encode(expected_sig_bytes)

    if not hmac.compare_digest(expected_sig_b64, sig_b64):
        return _fail("signature_mismatch")

    try:
        raw_payload = _b64u_decode(payload_b64)
        claims = json.loads(raw_payload.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        return _fail("invalid_payload")

    if not isinstance(claims, dict):
        return _fail("invalid_claims")

    for required_key in ("v", "cid", "act", "sub", "iat", "exp", "jti"):
        if required_key not in claims:
            return _fail(f"missing_claim_{required_key}", claims)

    if claims.get("v") != TOKEN_VERSION:
        return _fail("unsupported_claim_version", claims)

    try:
        iat = int(claims["iat"])
        exp = int(claims["exp"])
    except (TypeError, ValueError):
        return _fail("invalid_timestamps", claims)

    skew = max(0, min(300, int(max_clock_skew)))
    current_ts = int(time.time()) if now is None else int(now)
    if iat > current_ts + skew:
        return _fail("token_not_yet_valid", claims)
    if current_ts > exp + skew:
        return _fail("token_expired", claims)

    if expected_card_id and claims["cid"] != str(expected_card_id).strip():
        return _fail("card_id_mismatch", claims)
    if expected_action and claims["act"] != str(expected_action).strip().lower():
        return _fail("action_mismatch", claims)
    if expected_actor and claims["sub"] != str(expected_actor).strip():
        return _fail("actor_mismatch", claims)

    if used_nonces is not None and claims["jti"] in set(used_nonces):
        return _fail("nonce_replayed", claims)

    remaining = max(0, exp - current_ts)
    return {
        "valid": True,
        "reason": "ok",
        "claims": claims,
        "remaining_seconds": remaining,
    }


def _classify_log_severity(line: str) -> str:
    upper = line.upper()
    if any(tok in upper for tok in ("FATAL", "PANIC", "CRITICAL", "TRACEBACK", "EXCEPTION", "ERROR", "FAIL")):
        return "error"
    if any(tok in upper for tok in ("WARN", "DEPRECATED", "RETRY", "TIMEOUT")):
        return "warn"
    if any(tok in upper for tok in ("DEBUG", "TRACE")):
        return "debug"
    return "info"


def _normalize_log_template(line: str) -> str:
    norm = re.sub(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?\b", "<TS>", line)
    norm = re.sub(r"\b0x[0-9a-fA-F]+\b", "<HEX>", norm)
    norm = re.sub(r"\b\d+(?:\.\d+)?\s*(?:ms|s|us|ns)\b", "<DUR>", norm)
    norm = re.sub(r"\b\d+\b", "<N>", norm)
    return norm.strip()


def compress_mobile_log(
    log_text: str,
    max_line_chars: int = 140,
    max_groups: int = 30,
    include_html: bool = True,
) -> dict[str, Any]:
    """Compress verbose logs into grouped collapsible mobile sections."""
    if not isinstance(log_text, str):
        raise ValueError("log_text must be a string")

    line_cap = max(40, min(400, int(max_line_chars)))
    group_cap = max(1, min(100, int(max_groups)))

    raw_lines = [ln.rstrip("\r") for ln in log_text.splitlines() if ln.strip()]
    total_lines = len(raw_lines)
    counts = {"error": 0, "warn": 0, "info": 0, "debug": 0}
    groups: list[dict[str, Any]] = []

    for idx, line in enumerate(raw_lines, start=1):
        sev = _classify_log_severity(line)
        counts[sev] += 1
        trimmed = line if len(line) <= line_cap else line[: line_cap - 3] + "..."
        tpl = _normalize_log_template(trimmed)

        if groups and groups[-1]["template"] == tpl and groups[-1]["severity"] == sev:
            grp = groups[-1]
            grp["count"] += 1
            grp["end_line"] = idx
            if len(grp["samples"]) < 3 and trimmed not in grp["samples"]:
                grp["samples"].append(trimmed)
        else:
            groups.append(
                {
                    "severity": sev,
                    "template": tpl,
                    "count": 1,
                    "start_line": idx,
                    "end_line": idx,
                    "samples": [trimmed],
                }
            )

    truncated_groups = max(0, len(groups) - group_cap)
    if truncated_groups:
        priority = {"error": 0, "warn": 1, "info": 2, "debug": 3}
        indexed = list(enumerate(groups))
        kept = sorted(indexed, key=lambda item: (priority[item[1]["severity"]], item[0]))[:group_cap]
        kept.sort(key=lambda item: item[0])
        groups = [item[1] for item in kept]

    ratio = round(len(groups) / total_lines, 3) if total_lines else 1.0
    result: dict[str, Any] = {
        "total_lines": total_lines,
        "group_count": len(groups),
        "truncated_groups": truncated_groups,
        "compression_ratio": ratio,
        "severity_counts": counts,
        "groups": groups,
    }

    if include_html:
        blocks: list[str] = ['<div class="mcb-log-view">']
        for grp in groups:
            sev = grp["severity"]
            badge = sev.upper()
            open_attr = " open" if sev == "error" else ""
            summary_txt = html.escape(
                f"[{badge}] x{grp['count']} (L{grp['start_line']}-L{grp['end_line']}) {grp['samples'][0][:72]}"
            )
            sample_html = "\n".join(html.escape(s) for s in grp["samples"])
            blocks.append(
                f'<details class="mcb-log-group mcb-sev-{sev}"{open_attr}>'
                f"<summary>{summary_txt}</summary>"
                f"<pre>{sample_html}</pre></details>"
            )
        if truncated_groups:
            blocks.append(
                f'<div class="mcb-truncated">{truncated_groups} lower-priority group(s) collapsed.</div>'
            )
        blocks.append("</div>")
        result["html"] = "\n".join(blocks)

    return result


def build_approval_card(
    card_id: str,
    title: str,
    requester: str,
    action_summary: str,
    risk_level: str = "medium",
    metadata: dict[str, Any] | None = None,
    expires_at: int | None = None,
    theme: str = "light",
    actions: list[dict[str, Any]] | None = None,
    log_excerpt: str | None = None,
) -> dict[str, Any]:
    """Build a zero-CDN mobile-viewport approval card in JSON and escaped HTML."""
    cid = str(card_id or "").strip()
    if not re.match(_CARD_ID_PATTERN, cid):
        raise ValueError(f"Invalid card_id '{cid}'")

    clean_title = str(title or "").strip()[:100]
    clean_req = str(requester or "").strip()[:80]
    clean_summary = str(action_summary or "").strip()[:400]
    if not clean_title or not clean_req or not clean_summary:
        raise ValueError("title, requester, and action_summary are required non-empty strings")

    risk = str(risk_level or "medium").strip().lower()
    if risk not in VALID_RISK_LEVELS:
        raise ValueError(f"Invalid risk_level '{risk}'")

    chosen_theme = str(theme or "light").strip().lower()
    if chosen_theme not in _THEME_PALETTE:
        chosen_theme = "light"

    meta_pairs: list[dict[str, str]] = []
    if metadata is not None:
        if not isinstance(metadata, dict):
            raise ValueError("metadata must be an object")
        for k, v in list(metadata.items())[:16]:
            key_s = str(k).strip()[:40]
            val_s = str(v).strip()[:160]
            if key_s:
                meta_pairs.append({"key": key_s, "value": val_s})

    action_list: list[dict[str, str]] = []
    if actions is None:
        action_list = [
            {"action": "approve", "label": "Approve", "style": "primary", "token": ""},
            {"action": "reject", "label": "Reject", "style": "danger", "token": ""},
        ]
    else:
        for item in actions[:4]:
            if not isinstance(item, dict):
                continue
            act_name = str(item.get("action") or "").strip().lower()
            if act_name not in VALID_ACTIONS:
                raise ValueError(f"Unsupported action button '{act_name}'")
            style = "primary" if act_name == "approve" else ("danger" if act_name == "reject" else "secondary")
            action_list.append(
                {
                    "action": act_name,
                    "label": str(item.get("label") or act_name.title()).strip()[:32],
                    "style": style,
                    "token": str(item.get("token") or "").strip()[:512],
                }
            )

    exp_utc = _format_epoch_utc(expires_at)
    compressed_log = compress_mobile_log(log_excerpt, max_groups=12, include_html=True) if log_excerpt else None

    tp = _THEME_PALETTE[chosen_theme]
    rp = _RISK_PALETTE[risk]

    meta_rows_html = "\n".join(
        f'<div class="mcb-kv"><span class="mcb-k">{html.escape(p["key"])}</span>'
        f'<span class="mcb-v">{html.escape(p["value"])}</span></div>'
        for p in meta_pairs
    )
    buttons_html = "\n".join(
        f'<button type="button" class="mcb-btn mcb-btn-{b["style"]}"'
        f' data-card="{html.escape(cid)}" data-action="{html.escape(b["action"])}"'
        + (f' data-token="{html.escape(b["token"])}"' if b["token"] else "")
        + f'>{html.escape(b["label"])}</button>'
        for b in action_list
    )
    expiry_html = (
        f'<div class="mcb-meta-note">Expires: {html.escape(exp_utc)}</div>' if exp_utc else ""
    )
    log_html = (
        f'<details class="mcb-section"><summary>Log Snapshot ({compressed_log["total_lines"]} lines)</summary>'
        f'{compressed_log["html"]}</details>'
        if compressed_log
        else ""
    )

    card_html = "\n".join(
        [
            "<!doctype html>",
            '<html lang="en"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">',
            f"<title>{html.escape(clean_title)}</title>",
            "<style>",
            f"body{{margin:0;padding:12px;background:{tp['page_bg']};color:{tp['text']};font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;}}",
            f".mcb-card{{max-width:480px;margin:0 auto;background:{tp['card_bg']};border:1px solid {tp['border']};border-radius:14px;padding:16px;box-sizing:border-box;}}",
            ".mcb-head{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;}",
            f".mcb-badge{{font-size:12px;font-weight:700;padding:4px 10px;border-radius:999px;background:{rp['bg']};color:{rp['fg']};border:1px solid {rp['border']};}}",
            f".mcb-id{{font-size:12px;color:{tp['muted']};word-break:break-all;}}",
            "h1{font-size:18px;line-height:1.35;margin:4px 0 10px 0;}",
            f".mcb-summary{{font-size:14px;line-height:1.5;margin:0 0 12px 0;background:{tp['detail_bg']};padding:10px;border-radius:8px;word-break:break-word;}}",
            f".mcb-kv{{display:flex;justify-content:space-between;gap:12px;font-size:13px;padding:6px 0;border-bottom:1px solid {tp['border']};}}",
            f".mcb-k{{color:{tp['muted']};flex-shrink:0;}}.mcb-v{{text-align:right;word-break:break-word;}}",
            f".mcb-meta-note{{font-size:12px;color:{tp['muted']};margin-top:8px;}}",
            ".mcb-actions{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:16px;}",
            ".mcb-btn{min-height:46px;border:none;border-radius:10px;font-size:15px;font-weight:600;padding:10px 14px;cursor:pointer;}",
            ".mcb-btn-primary{background:#1b5e20;color:#ffffff;}.mcb-btn-danger{background:#b71c1c;color:#ffffff;}.mcb-btn-secondary{background:#486581;color:#ffffff;}",
            f".mcb-section{{margin-top:12px;font-size:12px;background:{tp['detail_bg']};padding:8px;border-radius:8px;}}",
            ".mcb-log-group pre{white-space:pre-wrap;word-break:break-word;font-size:11px;margin:4px 0 0 0;}",
            ".mcb-sev-error summary{color:#b71c1c;font-weight:600;}.mcb-sev-warn summary{color:#8d4e00;}",
            "</style></head><body>",
            f'<article class="mcb-card" data-card-id="{html.escape(cid)}">',
            f'<div class="mcb-head"><span class="mcb-badge">{rp["label"]}</span><span class="mcb-id">{html.escape(cid)}</span></div>',
            f"<h1>{html.escape(clean_title)}</h1>",
            f'<div class="mcb-meta-note">Requester: {html.escape(clean_req)}</div>',
            f'<p class="mcb-summary">{html.escape(clean_summary)}</p>',
            f'<div class="mcb-meta">{meta_rows_html}</div>',
            expiry_html,
            log_html,
            f'<div class="mcb-actions">{buttons_html}</div>',
            "</article></body></html>",
        ]
    )

    return {
        "schema_version": "1.0",
        "card_id": cid,
        "title": clean_title,
        "requester": clean_req,
        "action_summary": clean_summary,
        "risk_level": risk,
        "theme": chosen_theme,
        "metadata": meta_pairs,
        "expires_at": expires_at,
        "expires_at_utc": exp_utc,
        "actions": action_list,
        "zero_cdn": True,
        "html": card_html,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "build_approval_card":
        return build_approval_card(
            card_id=args["card_id"],
            title=args["title"],
            requester=args["requester"],
            action_summary=args["action_summary"],
            risk_level=args.get("risk_level", "medium"),
            metadata=args.get("metadata"),
            expires_at=args.get("expires_at"),
            theme=args.get("theme", "light"),
            actions=args.get("actions"),
            log_excerpt=args.get("log_excerpt"),
        )
    if name == "sign_approval_token":
        return sign_approval_token(
            secret_key=args["secret_key"],
            card_id=args["card_id"],
            action=args["action"],
            actor=args["actor"],
            ttl_seconds=args.get("ttl_seconds", DEFAULT_TTL_SECONDS),
            issued_at=args.get("issued_at"),
            nonce=args.get("nonce"),
            scope=args.get("scope", "approval"),
        )
    if name == "verify_approval_token":
        return verify_approval_token(
            secret_key=args["secret_key"],
            token=args["token"],
            expected_card_id=args.get("expected_card_id"),
            expected_action=args.get("expected_action"),
            expected_actor=args.get("expected_actor"),
            now=args.get("now"),
            max_clock_skew=args.get("max_clock_skew", DEFAULT_MAX_SKEW_SECONDS),
            used_nonces=args.get("used_nonces"),
        )
    if name == "compress_mobile_log":
        return compress_mobile_log(
            log_text=args["log_text"],
            max_line_chars=args.get("max_line_chars", 140),
            max_groups=args.get("max_groups", 30),
            include_html=args.get("include_html", True),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mobile-First Command & Approval Bridge CLI")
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
