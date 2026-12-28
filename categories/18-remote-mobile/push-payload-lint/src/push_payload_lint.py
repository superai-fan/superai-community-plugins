"""Mobile Push Payload Size & Compliance Linter - stdlib only.

Validates APNs, FCM, and WebPush JSON payloads for UTF-8 byte limits,
localization key parity, collapse-key/TTL sanity, lock-screen truncation
previews, badge/channel rules, and plaintext sensitive-field hygiene.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-push-payload-lint"

PLATFORM_LIMITS_BYTES: dict[str, int] = {
    "apns": 4096,
    "apns_voip": 5120,
    "fcm": 4096,
    "webpush": 4096,
}
SOFT_WARN_RATIO = 0.85
FCM_MAX_TTL_SECONDS = 2419200  # 28 days
COLLAPSE_KEY_MAX_LEN = 64

_SENSITIVE_KEY_TOKENS = (
    "password",
    "passwd",
    "secret",
    "api_key",
    "apikey",
    "token",
    "ssn",
    "credit_card",
    "cvv",
    "private_key",
)

_TRUNCATION_BUDGETS: dict[str, dict[str, int]] = {
    "ios_compact": {"title": 38, "body": 110},
    "ios_expanded": {"title": 64, "body": 220},
    "android_compact": {"title": 42, "body": 100},
    "android_expanded": {"title": 65, "body": 240},
    "web_desktop": {"title": 50, "body": 140},
}

_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_push_payload",
        "description": "Validate APNs, FCM, or WebPush payload UTF-8 byte size, collapse-key/TTL sanity, badges, channels, and sensitive fields.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "platform": {"type": "string", "enum": list(PLATFORM_LIMITS_BYTES.keys()), "description": "Target push gateway platform."},
                "payload": {"type": "object", "description": "Push notification JSON payload dictionary."},
                "headers": {"type": "object", "description": "Optional transport headers (e.g., apns-collapse-id, apns-expiration, TTL)."},
                "catalog": {"type": "object", "description": "Optional locale -> {key: template} mapping for inline localization parity checks."},
            },
            "required": ["platform", "payload"],
        },
    },
    {
        "name": "check_localization_parity",
        "description": "Verify localization keys exist across all provided locales and placeholder counts match loc-args.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object", "description": "Push notification JSON payload."},
                "catalog": {"type": "object", "description": "Mapping of locale code -> {loc_key: format_string}."},
            },
            "required": ["payload", "catalog"],
        },
    },
    {
        "name": "preview_lockscreen_truncation",
        "description": "Generate compact and expanded lock-screen truncation previews across iOS, Android, and Web.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Notification title text."},
                "body": {"type": "string", "description": "Notification body text."},
                "payload": {"type": "object", "description": "Optional payload to extract title/body automatically."},
            },
        },
    },
    {
        "name": "compare_platform_limits",
        "description": "Compare a payload's compact UTF-8 byte size against APNs, APNs VoIP, FCM, and WebPush size limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object", "description": "Push notification JSON payload dictionary."},
            },
            "required": ["payload"],
        },
    },
]


def _compact_json_bytes(payload: dict[str, Any]) -> int:
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return len(encoded)


def _walk_keys(obj: Any, prefix: str = "") -> list[tuple[str, Any]]:
    pairs: list[tuple[str, Any]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            full = f"{prefix}.{k}" if prefix else str(k)
            pairs.append((full, v))
            pairs.extend(_walk_keys(v, full))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            pairs.extend(_walk_keys(item, f"{prefix}[{idx}]"))
    return pairs


def _extract_title_body(payload: dict[str, Any]) -> tuple[str, str]:
    aps = payload.get("aps")
    if isinstance(aps, dict):
        alert = aps.get("alert")
        if isinstance(alert, str):
            return "", alert
        if isinstance(alert, dict):
            return str(alert.get("title") or ""), str(alert.get("body") or "")

    notif = payload.get("notification")
    if isinstance(notif, dict):
        return str(notif.get("title") or ""), str(notif.get("body") or "")

    msg = payload.get("message")
    if isinstance(msg, dict) and isinstance(msg.get("notification"), dict):
        mn = msg["notification"]
        return str(mn.get("title") or ""), str(mn.get("body") or "")

    return str(payload.get("title") or ""), str(payload.get("body") or "")


def _count_placeholders(template: str) -> int:
    # Supports Apple (%@, %1$@, %d), Android/printf (%s, %1$s, %d), and {0}/{name} styles
    positional = re.findall(r"%(\d+)\$[@sdf]", template)
    if positional:
        return max(int(n) for n in positional)
    sequential = re.findall(r"(?<!%)%[@sdf]", template)
    if sequential:
        return len(sequential)
    braces = re.findall(r"\{(\d+)\}", template)
    if braces:
        return max(int(n) for n in braces) + 1
    return 0


def _extract_loc_refs(payload: dict[str, Any]) -> list[dict[str, Any]]:
    refs: list[dict[str, Any]] = []
    aps = payload.get("aps")
    if isinstance(aps, dict) and isinstance(aps.get("alert"), dict):
        alert = aps["alert"]
        if alert.get("title-loc-key"):
            refs.append(
                {
                    "field": "aps.alert.title-loc-key",
                    "key": str(alert["title-loc-key"]),
                    "args": alert.get("title-loc-args", []),
                }
            )
        if alert.get("loc-key"):
            refs.append(
                {
                    "field": "aps.alert.loc-key",
                    "key": str(alert["loc-key"]),
                    "args": alert.get("loc-args", []),
                }
            )

    notif = payload.get("notification")
    if isinstance(notif, dict):
        if notif.get("title_loc_key"):
            refs.append(
                {
                    "field": "notification.title_loc_key",
                    "key": str(notif["title_loc_key"]),
                    "args": notif.get("title_loc_args", []),
                }
            )
        if notif.get("body_loc_key"):
            refs.append(
                {
                    "field": "notification.body_loc_key",
                    "key": str(notif["body_loc_key"]),
                    "args": notif.get("body_loc_args", []),
                }
            )
    return refs


def check_localization_parity(
    payload: dict[str, Any],
    catalog: dict[str, dict[str, str]],
) -> dict[str, Any]:
    """Check localization keys and placeholder counts across all supplied locales."""
    if not isinstance(payload, dict) or not isinstance(catalog, dict):
        return {
            "passed": False,
            "checked_refs": 0,
            "findings": [{"rule_id": "PPL-LOC-000", "severity": "HIGH", "message": "payload and catalog must be objects."}],
        }

    refs = _extract_loc_refs(payload)
    findings: list[dict[str, str]] = []
    locales = sorted(catalog.keys())

    for ref in refs:
        key = ref["key"]
        args = ref["args"]
        arg_count = len(args) if isinstance(args, list) else -1
        if arg_count == -1:
            findings.append(
                {
                    "rule_id": "PPL-LOC-001",
                    "severity": "HIGH",
                    "message": f"{ref['field']} args must be a list for key '{key}'.",
                }
            )
            continue

        seen_counts: dict[str, int] = {}
        for loc in locales:
            table = catalog.get(loc)
            if not isinstance(table, dict) or key not in table:
                findings.append(
                    {
                        "rule_id": "PPL-LOC-002",
                        "severity": "HIGH",
                        "message": f"Missing localization key '{key}' in locale '{loc}'.",
                    }
                )
                continue
            ph_count = _count_placeholders(str(table[key]))
            seen_counts[loc] = ph_count
            if ph_count != arg_count:
                findings.append(
                    {
                        "rule_id": "PPL-LOC-003",
                        "severity": "HIGH",
                        "message": f"Locale '{loc}' key '{key}' expects {ph_count} placeholder(s) but payload passes {arg_count}.",
                    }
                )

        if len(set(seen_counts.values())) > 1:
            findings.append(
                {
                    "rule_id": "PPL-LOC-004",
                    "severity": "MEDIUM",
                    "message": f"Inconsistent placeholder counts across locales for '{key}': {seen_counts}.",
                }
            )

    high_count = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "passed": high_count == 0,
        "checked_refs": len(refs),
        "locales": locales,
        "findings": findings,
    }


def _truncate_text(text: str, limit: int) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    return text[: max(1, limit - 1)].rstrip() + "…", True


def preview_lockscreen_truncation(
    title: str = "",
    body: str = "",
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate compact and expanded lock-screen truncation previews across platforms."""
    if payload is not None and isinstance(payload, dict):
        ext_title, ext_body = _extract_title_body(payload)
        title = title or ext_title
        body = body or ext_body

    clean_title = str(title or "").strip()
    clean_body = str(body or "").strip()
    previews: dict[str, dict[str, Any]] = {}
    any_truncated = False

    for surface, budget in _TRUNCATION_BUDGETS.items():
        t_out, t_cut = _truncate_text(clean_title, budget["title"])
        b_out, b_cut = _truncate_text(clean_body, budget["body"])
        any_truncated = any_truncated or t_cut or b_cut
        previews[surface] = {
            "title": t_out,
            "title_truncated": t_cut,
            "title_len": len(clean_title),
            "title_limit": budget["title"],
            "body": b_out,
            "body_truncated": b_cut,
            "body_len": len(clean_body),
            "body_limit": budget["body"],
        }

    return {
        "source_title_len": len(clean_title),
        "source_body_len": len(clean_body),
        "any_truncated": any_truncated,
        "previews": previews,
    }


def compare_platform_limits(payload: dict[str, Any]) -> dict[str, Any]:
    """Compare compact UTF-8 payload byte size against all supported platform limits."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    size = _compact_json_bytes(payload)
    platforms: dict[str, dict[str, Any]] = {}
    for plat, limit in PLATFORM_LIMITS_BYTES.items():
        remaining = limit - size
        utilization = round((size / limit) * 100.0, 2)
        platforms[plat] = {
            "limit_bytes": limit,
            "remaining_bytes": remaining,
            "utilization_pct": utilization,
            "fits": size <= limit,
            "near_limit": size >= int(limit * SOFT_WARN_RATIO),
        }
    return {
        "payload_bytes": size,
        "fits_all": all(info["fits"] for info in platforms.values()),
        "platforms": platforms,
    }


def lint_push_payload(
    platform: str,
    payload: dict[str, Any],
    headers: dict[str, Any] | None = None,
    catalog: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Validate push payload byte size, platform rules, collapse/TTL, and PII hygiene."""
    plat = str(platform or "").strip().lower()
    if plat not in PLATFORM_LIMITS_BYTES:
        raise ValueError(f"Unsupported platform '{plat}' (expected one of {', '.join(PLATFORM_LIMITS_BYTES)})")
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")

    hdrs = headers if isinstance(headers, dict) else {}
    findings: list[dict[str, str]] = []

    def _add(rule_id: str, severity: str, message: str) -> None:
        findings.append({"rule_id": rule_id, "severity": severity, "message": message})

    size = _compact_json_bytes(payload)
    limit = PLATFORM_LIMITS_BYTES[plat]
    if size > limit:
        _add("PPL-SIZ-001", "HIGH", f"Payload size {size} bytes exceeds {plat} limit of {limit} bytes.")
    elif size >= int(limit * SOFT_WARN_RATIO):
        _add("PPL-SIZ-002", "MEDIUM", f"Payload size {size} bytes is at {round(size/limit*100, 1)}% of {plat} limit ({limit}B).")

    # Sensitive key scan
    for key_path, val in _walk_keys(payload):
        leaf = key_path.rsplit(".", 1)[-1].lower()
        if any(tok in leaf for tok in _SENSITIVE_KEY_TOKENS) and val not in (None, ""):
            _add("PPL-SEC-001", "HIGH", f"Potential sensitive field '{key_path}' present in plaintext push payload.")

    # Collapse key & TTL checks
    collapse_key = hdrs.get("apns-collapse-id") or payload.get("collapse_key")
    if collapse_key is not None:
        ck = str(collapse_key)
        if not ck.strip():
            _add("PPL-HDR-001", "MEDIUM", "collapse_key / apns-collapse-id must not be blank.")
        elif len(ck.encode("utf-8")) > COLLAPSE_KEY_MAX_LEN:
            _add("PPL-HDR-002", "HIGH", f"collapse_key length ({len(ck.encode('utf-8'))}B) exceeds {COLLAPSE_KEY_MAX_LEN}B cap.")

    ttl_val = hdrs.get("TTL", payload.get("time_to_live"))
    if ttl_val is not None:
        if isinstance(ttl_val, bool) or not isinstance(ttl_val, int):
            _add("PPL-TTL-001", "HIGH", "TTL / time_to_live must be an integer number of seconds.")
        elif ttl_val < 0:
            _add("PPL-TTL-002", "HIGH", f"Negative TTL ({ttl_val}s) is invalid.")
        elif plat == "fcm" and ttl_val > FCM_MAX_TTL_SECONDS:
            _add("PPL-TTL-003", "HIGH", f"FCM TTL ({ttl_val}s) exceeds 28-day maximum ({FCM_MAX_TTL_SECONDS}s).")

    # Platform-specific checks
    if plat in ("apns", "apns_voip"):
        aps = payload.get("aps")
        if not isinstance(aps, dict):
            _add("PPL-APN-001", "HIGH", "APNs payload must contain an 'aps' object.")
        else:
            badge = aps.get("badge")
            if badge is not None and (isinstance(badge, bool) or not isinstance(badge, int) or badge < 0):
                _add("PPL-APN-002", "HIGH", f"APNs badge must be a non-negative integer (got {badge!r}).")
            content_avail = aps.get("content-available")
            if content_avail == 1 and aps.get("alert") is not None:
                _add("PPL-APN-003", "MEDIUM", "Background silent push (content-available=1) should not mix visible alert.")
            if content_avail == 1 and str(hdrs.get("apns-priority", "")) == "10":
                _add("PPL-APN-004", "HIGH", "APNs requires apns-priority=5 (not 10) for background pushes.")
    elif plat == "fcm":
        android = payload.get("android")
        notif = payload.get("notification")
        if isinstance(notif, dict):
            android_notif = android.get("notification") if isinstance(android, dict) else None
            channel = (android_notif or {}).get("channel_id") if isinstance(android_notif, dict) else None
            if not channel and not notif.get("android_channel_id"):
                _add("PPL-FCM-001", "MEDIUM", "FCM notification omits Android channel_id (required for Android 8+ targeting).")
            if "data" in payload and not isinstance(payload["data"], dict):
                _add("PPL-FCM-002", "HIGH", "FCM 'data' field must be an object.")
        data_block = payload.get("data")
        if isinstance(data_block, dict):
            non_str = [k for k, v in data_block.items() if not isinstance(v, str)]
            if non_str:
                _add("PPL-FCM-003", "HIGH", f"FCM data map values must be strings; non-string keys: {', '.join(non_str)}.")
    elif plat == "webpush":
        title, body = _extract_title_body(payload)
        if not title and not body:
            _add("PPL-WEB-001", "MEDIUM", "WebPush payload lacks both title and body.")
        icon = payload.get("icon")
        if isinstance(icon, str) and icon.startswith("http://"):
            _add("PPL-WEB-002", "HIGH", "WebPush icon must use HTTPS or a relative path, not HTTP.")

    if catalog is not None:
        loc_res = check_localization_parity(payload, catalog)
        findings.extend(loc_res["findings"])

    counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    max_sev = 0
    for item in findings:
        counts[item["severity"]] += 1
        max_sev = max(max_sev, _SEVERITY_RANK[item["severity"]])

    trunc = preview_lockscreen_truncation(payload=payload)
    return {
        "passed": max_sev < _SEVERITY_RANK["HIGH"],
        "platform": plat,
        "payload_bytes": size,
        "limit_bytes": limit,
        "remaining_bytes": limit - size,
        "counts": counts,
        "truncation_warning": trunc["any_truncated"],
        "findings": findings,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "lint_push_payload":
        return lint_push_payload(
            platform=args["platform"],
            payload=args["payload"],
            headers=args.get("headers"),
            catalog=args.get("catalog"),
        )
    if name == "check_localization_parity":
        return check_localization_parity(
            payload=args["payload"],
            catalog=args["catalog"],
        )
    if name == "preview_lockscreen_truncation":
        return preview_lockscreen_truncation(
            title=args.get("title", ""),
            body=args.get("body", ""),
            payload=args.get("payload"),
        )
    if name == "compare_platform_limits":
        return compare_platform_limits(payload=args["payload"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mobile Push Payload Size & Compliance Linter CLI")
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
