"""Offline OWASP MASVS-inspired mobile app security review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-sec-skill"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_mobile_storage_tls",
        "description": "Audit OS keystore/keychain storage, cleartext blocking, TLS floor, and pinning.",
        "input_schema": {
            "type": "object",
            "properties": {
                "hardware_backed_keystore": {"type": "boolean"},
                "no_plaintext_creds": {"type": "boolean"},
                "cleartext_disabled": {"type": "boolean"},
                "tls_min_1_2": {"type": "boolean"},
                "tls_pinning_enabled": {"type": "boolean"},
                "backup_pin_configured": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_deeplinks_webview",
        "description": "Audit verified deep links, URI allowlists, WebView file access, and JS bridges.",
        "input_schema": {
            "type": "object",
            "properties": {
                "verified_app_links": {"type": "boolean"},
                "uri_allowlist_enforced": {"type": "boolean"},
                "webview_file_access_disabled": {"type": "boolean"},
                "webview_js_bridge_restricted": {"type": "boolean"},
                "webview_debug_disabled": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_release_hardening",
        "description": "Audit debug flags, obfuscation, embedded tokens, and backup exclusion.",
        "input_schema": {
            "type": "object",
            "properties": {
                "debuggable_disabled": {"type": "boolean"},
                "no_hardcoded_tokens": {"type": "boolean"},
                "obfuscation_enabled": {"type": "boolean"},
                "sensitive_backup_excluded": {"type": "boolean"},
                "screen_capture_guarded": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "build_masvs_checklist",
        "description": "Build an OWASP MASVS-inspired mobile security checklist (L1 or L2).",
        "input_schema": {
            "type": "object",
            "properties": {
                "level": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "render_mobile_sec_review",
        "description": "Render a Markdown mobile app security review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "app_name": {"type": "string"},
                "storage_tls": {"type": "object"},
                "links_webview": {"type": "object"},
                "hardening": {"type": "object"},
            },
            "required": ["app_name"],
        },
    },
]


def _audit_mobile_storage_tls(args: dict[str, Any]) -> dict[str, Any]:
    keystore = bool(args.get("hardware_backed_keystore", False))
    no_plain = bool(args.get("no_plaintext_creds", False))
    no_clear = bool(args.get("cleartext_disabled", False))
    tls_ok = bool(args.get("tls_min_1_2", False))
    pin = bool(args.get("tls_pinning_enabled", False))
    bak_pin = bool(args.get("backup_pin_configured", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if not no_plain:
        blockers.append("Remove plaintext credentials/tokens from shared prefs, plist, or unencrypted SQLite.")
    if not keystore:
        blockers.append("Store auth tokens and keys inside OS hardware-backed Keystore/Keychain.")
    if not no_clear:
        blockers.append("Disable cleartext HTTP traffic in Network Security Config / ATS.")
    if not tls_ok:
        blockers.append("Enforce TLS 1.2+ for all mobile network connections.")
    if pin and not bak_pin:
        warnings.append("Configure at least one backup pin plus rotation plan to avoid bricking older clients.")
    elif not pin:
        warnings.append("Consider certificate/SPKI pinning for high-value endpoints (L2 defense).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "blockers": blockers, "warnings": warnings}


def _audit_deeplinks_webview(args: dict[str, Any]) -> dict[str, Any]:
    verified = bool(args.get("verified_app_links", False))
    allowlist = bool(args.get("uri_allowlist_enforced", False))
    no_file = bool(args.get("webview_file_access_disabled", False))
    js_ok = bool(args.get("webview_js_bridge_restricted", False))
    wv_dbg_off = bool(args.get("webview_debug_disabled", True))

    blockers: list[str] = []
    warnings: list[str] = []

    if not allowlist:
        blockers.append("Validate deep-link schemes, hosts, and paths against a strict allowlist before routing.")
    if not no_file:
        blockers.append("Disable WebView file/content URL access unless strictly scoped and justified.")
    if not js_ok:
        blockers.append("Restrict WebView JS bridges to trusted HTTPS origins only.")
    if not wv_dbg_off:
        blockers.append("Disable WebView remote debugging in production builds.")
    if not verified:
        warnings.append("Migrate custom URI schemes to verified Android App Links / iOS Universal Links.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "blockers": blockers, "warnings": warnings}


def _audit_release_hardening(args: dict[str, Any]) -> dict[str, Any]:
    dbg_off = bool(args.get("debuggable_disabled", False))
    no_tok = bool(args.get("no_hardcoded_tokens", False))
    obf = bool(args.get("obfuscation_enabled", False))
    no_bak = bool(args.get("sensitive_backup_excluded", False))
    scr_guard = bool(args.get("screen_capture_guarded", True))

    blockers: list[str] = []
    warnings: list[str] = []

    if not dbg_off:
        blockers.append("Production release builds must set debuggable=false and strip dev menus.")
    if not no_tok:
        blockers.append("Remove hardcoded API credentials from mobile binaries and resources.")
    if not no_bak:
        warnings.append("Exclude sensitive local databases/tokens from OS cloud backups.")
    if not obf:
        warnings.append("Enable R8/ProGuard obfuscation and strip debug symbols in release artifacts.")
    if not scr_guard:
        warnings.append("Mask or block screenshots on sensitive auth/payment screens where appropriate.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "blockers": blockers, "warnings": warnings}


def _build_masvs_checklist(args: dict[str, Any]) -> dict[str, Any]:
    level = str(args.get("level", "L1")).strip().upper()
    if level not in {"L1", "L2"}:
        raise ValueError("level must be 'L1' or 'L2'")
    items = [
        {"id": "MS1", "level": "L1", "item": "Tokens stored in OS Keystore/Keychain and excluded from backups."},
        {"id": "MS2", "level": "L1", "item": "Cleartext HTTP disabled; TLS 1.2+ enforced."},
        {"id": "MS3", "level": "L1", "item": "Deep-link routes validated via strict allowlist and verified domain links."},
        {"id": "MS4", "level": "L1", "item": "WebView file access disabled and JS bridges origin-restricted."},
        {"id": "MS5", "level": "L1", "item": "Release builds non-debuggable with zero embedded credentials."},
    ]
    if level == "L2":
        items.append({"id": "MS6", "level": "L2", "item": "SPKI/TLS pinning enabled with backup pin rotation plan."})
        items.append({"id": "MS7", "level": "L2", "item": "Biometric step-up auth bound to hardware-backed keystore keys."})
    return {"level": level, "total_items": len(items), "items": items}


def _render_mobile_sec_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("app_name", "")).strip()
    if not name:
        raise ValueError("app_name is required")

    sections: list[str] = [f"# Mobile App Security Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("storage_tls"), dict):
        r = _audit_mobile_storage_tls(args["storage_tls"])
        statuses.append(r["status"])
        sections.extend(["## 1. Secure Storage & TLS", f"- Status: **{r['status']}**", ""])
    if isinstance(args.get("links_webview"), dict):
        r = _audit_deeplinks_webview(args["links_webview"])
        statuses.append(r["status"])
        sections.extend(["## 2. Deep Links & WebView Isolation", f"- Status: **{r['status']}**", ""])
    if isinstance(args.get("hardening"), dict):
        r = _audit_release_hardening(args["hardening"])
        statuses.append(r["status"])
        sections.extend(["## 3. Release Hardening", f"- Status: **{r['status']}**", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "app_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_mobile_storage_tls": _audit_mobile_storage_tls,
    "audit_deeplinks_webview": _audit_deeplinks_webview,
    "audit_release_hardening": _audit_release_hardening,
    "build_masvs_checklist": _build_masvs_checklist,
    "render_mobile_sec_review": _render_mobile_sec_review,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="mobile-sec-skill")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
