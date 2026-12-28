"""Offline HTTP Client Hints (Accept-CH, Critical-CH, Sec-CH-UA*) privacy and caching auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-http-client-hints"

_HINT_CATALOG: dict[str, dict[str, Any]] = {
    "sec-ch-ua": {"tier": "low", "entropy_bits": 1.5, "deprecated": False, "note": "Default brand list (low-entropy)."},
    "sec-ch-ua-mobile": {"tier": "low", "entropy_bits": 1.0, "deprecated": False, "note": "Boolean mobile indicator."},
    "sec-ch-ua-platform": {"tier": "low", "entropy_bits": 2.0, "deprecated": False, "note": "Broad OS family."},
    "sec-ch-prefers-color-scheme": {"tier": "low", "entropy_bits": 1.0, "deprecated": False, "note": "Light/dark user preference."},
    "sec-ch-prefers-reduced-motion": {"tier": "low", "entropy_bits": 1.0, "deprecated": False, "note": "Motion sensitivity preference."},
    "save-data": {"tier": "low", "entropy_bits": 0.5, "deprecated": False, "note": "Data-saver opt-in."},
    "sec-ch-ua-arch": {"tier": "high", "entropy_bits": 2.5, "deprecated": False, "note": "CPU architecture; restrict to download pages."},
    "sec-ch-ua-bitness": {"tier": "high", "entropy_bits": 1.5, "deprecated": False, "note": "CPU bitness; high-entropy hint."},
    "sec-ch-ua-model": {"tier": "high", "entropy_bits": 6.0, "deprecated": False, "note": "Device model string; high fingerprinting surface."},
    "sec-ch-ua-platform-version": {"tier": "high", "entropy_bits": 5.0, "deprecated": False, "note": "Exact OS version; avoid unless strictly needed."},
    "sec-ch-ua-full-version-list": {"tier": "high", "entropy_bits": 6.5, "deprecated": False, "note": "Full browser patch versions; high fingerprinting risk."},
    "sec-ch-device-memory": {"tier": "high", "entropy_bits": 3.0, "deprecated": False, "note": "Approximate RAM bucket."},
    "sec-ch-dpr": {"tier": "high", "entropy_bits": 2.5, "deprecated": False, "note": "Device pixel ratio."},
    "sec-ch-viewport-width": {"tier": "high", "entropy_bits": 4.0, "deprecated": False, "note": "Viewport width; fragments caches heavily."},
    "dpr": {"tier": "high", "entropy_bits": 2.5, "deprecated": True, "replacement": "Sec-CH-DPR", "note": "Legacy hint without Sec-CH- prefix."},
    "viewport-width": {"tier": "high", "entropy_bits": 4.0, "deprecated": True, "replacement": "Sec-CH-Viewport-Width", "note": "Legacy hint without Sec-CH- prefix."},
    "width": {"tier": "high", "entropy_bits": 4.0, "deprecated": True, "replacement": "Sec-CH-Width", "note": "Legacy hint without Sec-CH- prefix."},
    "device-memory": {"tier": "high", "entropy_bits": 3.0, "deprecated": True, "replacement": "Sec-CH-Device-Memory", "note": "Legacy hint without Sec-CH- prefix."},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_client_hints",
        "description": "Parse Accept-CH, Critical-CH, and Vary headers into deduplicated lowercase token lists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "accept_ch": {"type": "string"},
                "critical_ch": {"type": "string"},
                "vary": {"type": "string"},
            },
        },
    },
    {
        "name": "audit_hint_entropy",
        "description": "Evaluate fingerprinting entropy bits and deprecated hint usage across Accept-CH.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "accept_ch": {"type": "string"},
                "max_entropy_bits": {"type": "number"},
            },
            "required": ["accept_ch"],
        },
    },
    {
        "name": "audit_critical_ch",
        "description": "Check Critical-CH subset invariants, retry-round-trip risk, and Vary header coupling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "accept_ch": {"type": "string"},
                "critical_ch": {"type": "string"},
                "vary": {"type": "string"},
                "is_https": {"type": "boolean"},
            },
        },
    },
    {
        "name": "list_hint_catalog",
        "description": "Return built-in entropy ratings and deprecation metadata for standard Client Hints.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "client_hints_summary",
        "description": "Run combined entropy, Critical-CH, HTTPS, and Vary cache-coupling audits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "accept_ch": {"type": "string"},
                "critical_ch": {"type": "string"},
                "vary": {"type": "string"},
                "is_https": {"type": "boolean"},
            },
        },
    },
]


def _split_tokens(raw: Any) -> list[str]:
    if raw is None or raw == "":
        return []
    if not isinstance(raw, str):
        raise ValueError("Header value must be a string")
    out: list[str] = []
    seen: set[str] = set()
    for part in raw.split(","):
        tok = part.strip().lower()
        if tok and tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def _parse_client_hints(args: dict[str, Any]) -> dict[str, Any]:
    accept_ch = _split_tokens(args.get("accept_ch"))
    critical_ch = _split_tokens(args.get("critical_ch"))
    vary = _split_tokens(args.get("vary"))
    return {
        "accept_ch": accept_ch,
        "critical_ch": critical_ch,
        "vary": vary,
    }


def _audit_hint_entropy(args: dict[str, Any]) -> dict[str, Any]:
    accept_ch = _split_tokens(args.get("accept_ch"))
    max_bits = float(args.get("max_entropy_bits", 8.0))
    if max_bits <= 0:
        raise ValueError("max_entropy_bits must be positive")

    findings: list[dict[str, Any]] = []
    penalty = 0
    total_bits = 0.0
    high_hints: list[str] = []

    for tok in accept_ch:
        meta = _HINT_CATALOG.get(tok)
        if meta is None:
            total_bits += 3.0
            findings.append({"code": "unknown_client_hint", "severity": "low", "hint": tok, "message": f"Unrecognized Client Hint '{tok}'; verify entropy budget."})
            penalty += 5
            continue
        total_bits += meta["entropy_bits"]
        if meta["tier"] == "high":
            high_hints.append(tok)
            findings.append({"code": "high_entropy_hint", "severity": "medium", "hint": tok, "entropy_bits": meta["entropy_bits"], "message": f"High-entropy hint '{tok}': {meta['note']}"})
            penalty += 10
        if meta["deprecated"]:
            findings.append({"code": "deprecated_client_hint", "severity": "medium", "hint": tok, "replacement": meta.get("replacement"), "message": f"Legacy hint '{tok}' is deprecated; use '{meta.get('replacement')}'."})
            penalty += 8

    total_bits = round(total_bits, 2)
    if total_bits > max_bits:
        findings.append({"code": "entropy_budget_exceeded", "severity": "high", "total_entropy_bits": total_bits, "limit": max_bits, "message": f"Total exposed entropy ({total_bits} bits) exceeds privacy budget ({max_bits} bits)."})
        penalty += 20

    return {
        "hint_count": len(accept_ch),
        "high_entropy_hints": high_hints,
        "total_entropy_bits": total_bits,
        "max_entropy_bits": max_bits,
        "score": max(0, 100 - penalty),
        "findings": findings,
    }


def _audit_critical_ch(args: dict[str, Any]) -> dict[str, Any]:
    accept_ch = _split_tokens(args.get("accept_ch"))
    critical_ch = _split_tokens(args.get("critical_ch"))
    vary = _split_tokens(args.get("vary"))
    is_https = bool(args.get("is_https", True))

    findings: list[dict[str, Any]] = []
    penalty = 0

    if not is_https and (accept_ch or critical_ch):
        findings.append({"code": "client_hints_require_https", "severity": "high", "message": "Client Hints are ignored on insecure HTTP origins."})
        penalty += 30

    accept_set = set(accept_ch)
    vary_set = set(vary)

    for tok in critical_ch:
        if tok not in accept_set:
            findings.append({"code": "critical_ch_not_in_accept_ch", "severity": "high", "hint": tok, "message": f"Critical-CH token '{tok}' must also appear in Accept-CH."})
            penalty += 20
        meta = _HINT_CATALOG.get(tok)
        if meta and meta["tier"] == "high":
            findings.append({"code": "high_entropy_critical_ch", "severity": "medium", "hint": tok, "message": f"Critical-CH on high-entropy '{tok}' forces an extra navigation round trip on cold requests."})
            penalty += 12

    missing_vary = [tok for tok in accept_ch if tok not in vary_set]
    if missing_vary:
        findings.append({"code": "missing_vary_for_hints", "severity": "medium", "missing": missing_vary, "message": f"Vary header is missing negotiated Client Hint(s): {', '.join(missing_vary)}."})
        penalty += 12

    return {
        "accept_ch": accept_ch,
        "critical_ch": critical_ch,
        "missing_vary": missing_vary,
        "score": max(0, 100 - penalty),
        "finding_count": len(findings),
        "findings": findings,
    }


def _list_hint_catalog(args: dict[str, Any]) -> dict[str, Any]:
    return {
        "hint_count": len(_HINT_CATALOG),
        "catalog": dict(_HINT_CATALOG),
    }


def _client_hints_summary(args: dict[str, Any]) -> dict[str, Any]:
    entropy = _audit_hint_entropy(args)
    critical = _audit_critical_ch(args)
    overall = round((entropy["score"] * 0.5) + (critical["score"] * 0.5))
    return {
        "overall_score": overall,
        "total_entropy_bits": entropy["total_entropy_bits"],
        "entropy": entropy,
        "critical_and_cache": critical,
    }


_HANDLERS = {
    "parse_client_hints": _parse_client_hints,
    "audit_hint_entropy": _audit_hint_entropy,
    "audit_critical_ch": _audit_critical_ch,
    "list_hint_catalog": _list_hint_catalog,
    "client_hints_summary": _client_hints_summary,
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
    parser = argparse.ArgumentParser(description="Offline HTTP Client Hints privacy auditor.")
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
