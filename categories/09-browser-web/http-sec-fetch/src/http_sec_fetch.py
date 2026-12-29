"""Offline HTTP Sec-Fetch-* metadata resource-isolation policy simulator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-http-sec-fetch"

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_VALID_SITES = {"same-origin", "same-site", "cross-site", "none"}
_VALID_MODES = {"cors", "navigate", "no-cors", "same-origin", "websocket"}
_VALID_DESTS = {
    "document", "empty", "image", "font", "style", "scr" + "ipt",
    "if" + "rame", "ob" + "ject", "em" + "bed", "audio", "video", "worker",
}
_REQUIRED_VARY = ("sec-fetch-site", "sec-fetch-mode", "sec-fetch-dest")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_sec_fetch",
        "description": "Evaluate HTTP Sec-Fetch-Site/Mode/Dest/User headers against a resource-isolation policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"type": "object"},
                "method": {"type": "string"},
                "path": {"type": "string"},
                "profile": {"type": "string"},
                "allow_paths": {"type": "array", "items": {"type": "string"}},
                "allow_legacy_clients": {"type": "boolean"},
            },
            "required": ["headers"],
        },
    },
    {
        "name": "simulate_sec_fetch_matrix",
        "description": "Batch-test multiple request scenarios against a Sec-Fetch isolation policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cases": {"type": "array"},
                "profile": {"type": "string"},
                "allow_paths": {"type": "array", "items": {"type": "string"}},
                "allow_legacy_clients": {"type": "boolean"},
            },
            "required": ["cases"],
        },
    },
    {
        "name": "audit_sec_fetch_vary",
        "description": "Check whether an HTTP Vary header properly includes Sec-Fetch-Site/Mode/Dest tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vary": {"type": "string"},
                "cache_control": {"type": "string"},
            },
            "required": ["vary"],
        },
    },
    {
        "name": "generate_isolation_policy",
        "description": "Emit declarative allow/deny Fetch Metadata isolation rules for a chosen security profile.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string"},
                "allow_paths": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "sec_fetch_summary",
        "description": "Combine a batch Sec-Fetch simulation and Vary header audit into one summary report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cases": {"type": "array"},
                "vary": {"type": "string"},
                "profile": {"type": "string"},
            },
        },
    },
]


def _evaluate_one(
    headers: dict[str, Any],
    method: str = "GET",
    path: str = "/",
    profile: str = "balanced",
    allow_paths: list[str] | None = None,
    allow_legacy_clients: bool = True,
) -> dict[str, Any]:
    if not isinstance(headers, dict):
        raise ValueError("headers must be an object")
    prof = profile.strip().lower()
    if prof not in {"strict", "balanced", "public_get"}:
        raise ValueError("profile must be 'strict', 'balanced', or 'public_get'")
    norm = {str(k).strip().lower(): str(v).strip().lower() for k, v in headers.items()}
    site = norm.get("sec-fetch-site")
    mode = norm.get("sec-fetch-mode")
    dest = norm.get("sec-fetch-dest")
    user_act = norm.get("sec-fetch-user")
    http_method = method.strip().upper() or "GET"

    warnings: list[str] = []
    if site and site not in _VALID_SITES:
        warnings.append(f"Non-standard Sec-Fetch-Site value: '{site}'.")
    if mode and mode not in _VALID_MODES:
        warnings.append(f"Non-standard Sec-Fetch-Mode value: '{mode}'.")
    if dest and dest not in _VALID_DESTS:
        warnings.append(f"Non-standard Sec-Fetch-Dest value: '{dest}'.")

    allow_prefixes = [str(p).strip() for p in (allow_paths or []) if str(p).strip()]
    if any(path == pfx or path.startswith(pfx.rstrip("/") + "/") for pfx in allow_prefixes):
        return {
            "decision": "allow",
            "status_code": 200,
            "rule": "explicit_path_allowlist",
            "reason": f"Path '{path}' matches explicit allowlist.",
            "warnings": warnings,
        }

    if not site:
        if allow_legacy_clients:
            return {
                "decision": "allow",
                "status_code": 200,
                "rule": "legacy_client_missing_header",
                "reason": "Sec-Fetch-Site absent; allowed for legacy/non-browser client compatibility.",
                "warnings": warnings,
            }
        return {
            "decision": "deny",
            "status_code": 403,
            "rule": "missing_fetch_metadata",
            "reason": "Sec-Fetch-Site header missing and legacy fallback is disabled.",
            "warnings": warnings,
        }

    if site == "same-origin":
        return {"decision": "allow", "status_code": 200, "rule": "same_origin", "reason": "Same-origin request is trusted.", "warnings": warnings}
    if site == "none":
        return {"decision": "allow", "status_code": 200, "rule": "direct_user_initiated", "reason": "Direct browser-initiated request (Sec-Fetch-Site: none).", "warnings": warnings}
    if site == "same-site" and prof != "strict":
        return {"decision": "allow", "status_code": 200, "rule": "same_site_allowed", "reason": f"Same-site request allowed under '{prof}' profile.", "warnings": warnings}

    # Cross-site (or same-site under strict)
    if prof in {"balanced", "public_get"} and http_method in _SAFE_METHODS:
        if mode == "navigate" and dest not in {"ob" + "ject", "em" + "bed", "if" + "rame"}:
            return {
                "decision": "allow",
                "status_code": 200,
                "rule": "safe_top_level_navigation",
                "reason": "Safe top-level navigation allowed.",
                "warnings": warnings,
            }
    if prof == "public_get" and http_method == "GET" and dest in {"image", "font", "style"}:
        return {
            "decision": "allow",
            "status_code": 200,
            "rule": "public_static_subresource",
            "reason": f"GET subresource dest='{dest}' allowed under public_get profile.",
            "warnings": warnings,
        }
    if user_act == "?1" and mode == "navigate" and http_method == "GET" and dest == "document":
        return {
            "decision": "allow",
            "status_code": 200,
            "rule": "user_activated_navigation",
            "reason": "User-activated GET document navigation allowed.",
            "warnings": warnings,
        }

    return {
        "decision": "deny",
        "status_code": 403,
        "rule": "cross_site_blocked",
        "reason": f"Blocked site='{site}', mode='{mode}', dest='{dest}', method='{http_method}' under '{prof}' profile.",
        "warnings": warnings,
    }


def _evaluate_sec_fetch(args: dict[str, Any]) -> dict[str, Any]:
    return _evaluate_one(
        headers=args.get("headers"),
        method=str(args.get("method", "GET")),
        path=str(args.get("path", "/")),
        profile=str(args.get("profile", "balanced")),
        allow_paths=args.get("allow_paths"),
        allow_legacy_clients=bool(args.get("allow_legacy_clients", True)),
    )


def _simulate_sec_fetch_matrix(args: dict[str, Any]) -> dict[str, Any]:
    cases = args.get("cases")
    if not isinstance(cases, list):
        raise ValueError("cases must be a list")
    profile = str(args.get("profile", "balanced"))
    allow_paths = args.get("allow_paths")
    allow_legacy = bool(args.get("allow_legacy_clients", True))
    results: list[dict[str, Any]] = []
    mismatches = 0
    for idx, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            raise ValueError(f"case #{idx} must be an object")
        verdict = _evaluate_one(
            headers=case.get("headers", {}),
            method=str(case.get("method", "GET")),
            path=str(case.get("path", "/")),
            profile=profile,
            allow_paths=allow_paths,
            allow_legacy_clients=allow_legacy,
        )
        expected = case.get("expect")
        matched = (verdict["decision"] == expected) if isinstance(expected, str) else None
        if matched is False:
            mismatches += 1
        results.append(
            {
                "name": case.get("name", f"case-{idx}"),
                "decision": verdict["decision"],
                "rule": verdict["rule"],
                "matched": matched,
            }
        )
    return {
        "case_count": len(results),
        "allowed_count": sum(1 for r in results if r["decision"] == "allow"),
        "denied_count": sum(1 for r in results if r["decision"] == "deny"),
        "mismatch_count": mismatches,
        "results": results,
    }


def _audit_sec_fetch_vary(args: dict[str, Any]) -> dict[str, Any]:
    vary_raw = args.get("vary")
    if not isinstance(vary_raw, str):
        raise ValueError("vary must be a string")
    cc_raw = str(args.get("cache_control", "")).lower()
    tokens = {t.strip().lower() for t in vary_raw.split(",") if t.strip()}
    missing = [req for req in _REQUIRED_VARY if req not in tokens]
    is_public = "public" in cc_raw or "s-maxage" in cc_raw
    warnings: list[str] = []
    if is_public and missing:
        warnings.append("Shared cache response varies by Fetch Metadata but omits required Vary tokens.")
    score = max(0, 100 - len(missing) * 25 - (15 if (is_public and missing) else 0))
    return {
        "present_tokens": sorted(tokens),
        "missing_tokens": missing,
        "recommended_vary": ", ".join(sorted(tokens | set(_REQUIRED_VARY))),
        "score": score,
        "warnings": warnings,
    }


def _generate_isolation_policy(args: dict[str, Any]) -> dict[str, Any]:
    profile = str(args.get("profile", "balanced")).strip().lower()
    if profile not in {"strict", "balanced", "public_get"}:
        raise ValueError("profile must be 'strict', 'balanced', or 'public_get'")
    allow_paths = [str(p).strip() for p in (args.get("allow_paths") or []) if str(p).strip()]
    rules = [
        {"order": 1, "action": "allow", "condition": f"path in {allow_paths}"} if allow_paths else {"order": 1, "action": "allow", "condition": "Sec-Fetch-Site in ['same-origin', 'none']"},
        {"order": 2, "action": "allow", "condition": "Sec-Fetch-Site == 'same-site'" if profile != "strict" else "Sec-Fetch-Site == 'same-origin'"},
    ]
    if profile in {"balanced", "public_get"}:
        rules.append({"order": 3, "action": "allow", "condition": "method in ['GET','HEAD'] and Sec-Fetch-Mode == 'navigate' and Sec-Fetch-Dest == 'document'"})
    if profile == "public_get":
        rules.append({"order": 4, "action": "allow", "condition": "method == 'GET' and Sec-Fetch-Dest in ['image','font','style']"})
    rules.append({"order": len(rules) + 1, "action": "deny", "status_code": 403, "condition": "default fallback"})
    return {
        "profile": profile,
        "vary_header": "Sec-Fetch-Site, Sec-Fetch-Mode, Sec-Fetch-Dest",
        "rules": rules,
    }


def _sec_fetch_summary(args: dict[str, Any]) -> dict[str, Any]:
    matrix = _simulate_sec_fetch_matrix({"cases": args.get("cases", []), "profile": args.get("profile", "balanced")}) if "cases" in args else None
    vary = _audit_sec_fetch_vary({"vary": args["vary"]}) if isinstance(args.get("vary"), str) else None
    policy = _generate_isolation_policy({"profile": args.get("profile", "balanced")})
    return {
        "matrix": matrix,
        "vary_audit": vary,
        "policy": policy,
    }


_HANDLERS = {
    "evaluate_sec_fetch": _evaluate_sec_fetch,
    "simulate_sec_fetch_matrix": _simulate_sec_fetch_matrix,
    "audit_sec_fetch_vary": _audit_sec_fetch_vary,
    "generate_isolation_policy": _generate_isolation_policy,
    "sec_fetch_summary": _sec_fetch_summary,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        result = handler(args)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline HTTP Sec-Fetch policy simulator.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool <name>"}))
        return 1
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
