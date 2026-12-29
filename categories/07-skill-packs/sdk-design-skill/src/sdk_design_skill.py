"""Offline public SDK and client-library ergonomics review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-sdk-design-skill"

_SAFE_RETRY_CODES = {408, 429, 500, 502, 503, 504}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_sdk_surface",
        "description": "Audit naming consistency, typed error hierarchy, request IDs, and param counts.",
        "input_schema": {
            "type": "object",
            "properties": {
                "consistent_naming": {"type": "boolean"},
                "typed_error_hierarchy": {"type": "boolean"},
                "surfaces_request_id": {"type": "boolean"},
                "max_positional_params": {"type": "integer"},
                "leaks_raw_transport_errors": {"type": "boolean"},
                "strict_types_shipped": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_sdk_resilience",
        "description": "Audit default timeouts, backoff/jitter, retries, idempotency, and cancellation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "default_timeout_sec": {"type": "number"},
                "exponential_backoff_jitter": {"type": "boolean"},
                "supports_cancellation": {"type": "boolean"},
                "supports_idempotency_key": {"type": "boolean"},
                "max_retries": {"type": "integer"},
                "retryable_statuses": {"type": "array", "items": {"type": "integer"}},
            },
            "required": [],
        },
    },
    {
        "name": "audit_pagination_and_semver",
        "description": "Audit pagination iterators, opaque cursors, SemVer stability, and deprecations.",
        "input_schema": {
            "type": "object",
            "properties": {
                "auto_paginator": {"type": "boolean"},
                "opaque_cursors": {"type": "boolean"},
                "semver_committed": {"type": "boolean"},
                "deprecation_warnings": {"type": "boolean"},
                "changelog_maintained": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_sdk_dx_quickstart",
        "description": "Evaluate 5-minute quickstart, runnable examples, reference docs, and troubleshooting.",
        "input_schema": {
            "type": "object",
            "properties": {
                "quickstart_under_5min": {"type": "boolean"},
                "runnable_examples": {"type": "boolean"},
                "api_reference_complete": {"type": "boolean"},
                "troubleshooting_guide": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "render_sdk_review",
        "description": "Render a Markdown public SDK ergonomics review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sdk_name": {"type": "string"},
                "surface": {"type": "object"},
                "resilience": {"type": "object"},
                "pagination_semver": {"type": "object"},
                "dx": {"type": "object"},
            },
            "required": ["sdk_name"],
        },
    },
]


def _audit_sdk_surface(args: dict[str, Any]) -> dict[str, Any]:
    naming = bool(args.get("consistent_naming", False))
    typed_err = bool(args.get("typed_error_hierarchy", False))
    req_id = bool(args.get("surfaces_request_id", False))
    max_pos = int(args.get("max_positional_params", 3))
    leaks_raw = bool(args.get("leaks_raw_transport_errors", False))
    strict_types = bool(args.get("strict_types_shipped", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if not typed_err:
        blockers.append("Provide a typed SDK error hierarchy (AuthError, RateLimitError, NotFoundError, etc.).")
    if leaks_raw:
        blockers.append("Wrap raw transport/HTTP exceptions into SDK-native typed errors.")
    if not naming:
        warnings.append("Standardize verb/noun naming conventions across all SDK methods.")
    if not req_id:
        warnings.append("Expose server request_id on responses and errors for support triage.")
    if max_pos > 4:
        warnings.append(f"max_positional_params ({max_pos}) > 4; group options into a typed config object.")
    if not strict_types:
        warnings.append("Ship complete type definitions (py.typed / .d.ts) with the package.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "max_positional_params": max_pos, "blockers": blockers, "warnings": warnings}


def _audit_sdk_resilience(args: dict[str, Any]) -> dict[str, Any]:
    timeout = float(args.get("default_timeout_sec", 0.0))
    backoff = bool(args.get("exponential_backoff_jitter", False))
    cancel = bool(args.get("supports_cancellation", False))
    idemp = bool(args.get("supports_idempotency_key", False))
    max_retries = int(args.get("max_retries", 2))
    raw_codes = args.get("retryable_statuses", [429, 502, 503, 504])
    codes = {int(c) for c in raw_codes} if isinstance(raw_codes, list) else set()

    blockers: list[str] = []
    warnings: list[str] = []

    if timeout <= 0:
        blockers.append("SDK must set a positive finite default_timeout_sec (never infinite).")
    elif timeout > 120:
        warnings.append(f"Default timeout ({timeout}s) > 120s risks hung caller workers.")
    if not backoff and max_retries > 0:
        blockers.append("Retries must use exponential backoff with random jitter.")
    if max_retries > 5:
        warnings.append(f"max_retries ({max_retries}) > 5 risks retry amplification.")
    unsafe_codes = sorted(codes - _SAFE_RETRY_CODES)
    if unsafe_codes:
        blockers.append(f"Unsafe HTTP status codes marked retryable: {unsafe_codes}.")
    if not cancel:
        warnings.append("Accept cancellation signals/contexts on blocking SDK calls.")
    if not idemp:
        warnings.append("Support idempotency-key option on state-changing POST/PATCH helpers.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "default_timeout_sec": timeout, "max_retries": max_retries, "blockers": blockers, "warnings": warnings}


def _audit_pagination_and_semver(args: dict[str, Any]) -> dict[str, Any]:
    auto_pg = bool(args.get("auto_paginator", False))
    opaque = bool(args.get("opaque_cursors", False))
    semver = bool(args.get("semver_committed", False))
    dep_warn = bool(args.get("deprecation_warnings", False))
    changelog = bool(args.get("changelog_maintained", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if not semver:
        blockers.append("Commit to explicit SemVer stability guarantees before public GA.")
    if not auto_pg:
        warnings.append("Expose lazy auto-pagination iterators/async iterators for list endpoints.")
    if not opaque:
        warnings.append("Prefer opaque cursor tokens over raw numeric offset pagination.")
    if not dep_warn:
        warnings.append("Emit runtime/doc deprecation notices at least one minor release before removal.")
    if not changelog:
        warnings.append("Maintain a structured CHANGELOG noting breaking changes and migration steps.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "blockers": blockers, "warnings": warnings}


def _audit_sdk_dx_quickstart(args: dict[str, Any]) -> dict[str, Any]:
    qs = bool(args.get("quickstart_under_5min", False))
    runnable = bool(args.get("runnable_examples", False))
    ref_ok = bool(args.get("api_reference_complete", False))
    trouble = bool(args.get("troubleshooting_guide", False))

    checks = {"quickstart_under_5min": qs, "runnable_examples": runnable, "api_reference_complete": ref_ok, "troubleshooting_guide": trouble}
    score = sum(25 for ok in checks.values() if ok)
    warnings = [f"Missing DX artifact: '{k}'." for k, ok in checks.items() if not ok]
    status = "READY" if score == 100 else ("CONDITIONAL" if score >= 50 else "BLOCKED")
    return {"status": status, "dx_score": score, "warnings": warnings}


def _render_sdk_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("sdk_name", "")).strip()
    if not name:
        raise ValueError("sdk_name is required")

    sections: list[str] = [f"# Public SDK Ergonomics Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("surface"), dict):
        r = _audit_sdk_surface(args["surface"])
        statuses.append(r["status"])
        sections.extend(["## 1. API Surface & Errors", f"- Status: **{r['status']}**", ""])
    if isinstance(args.get("resilience"), dict):
        r = _audit_sdk_resilience(args["resilience"])
        statuses.append(r["status"])
        sections.extend(["## 2. Retries, Timeouts & Cancellation", f"- Status: **{r['status']}** (timeout `{r['default_timeout_sec']}s`, retries `{r['max_retries']}`)", ""])
    if isinstance(args.get("pagination_semver"), dict):
        r = _audit_pagination_and_semver(args["pagination_semver"])
        statuses.append(r["status"])
        sections.extend(["## 3. Pagination & SemVer", f"- Status: **{r['status']}**", ""])
    if isinstance(args.get("dx"), dict):
        r = _audit_sdk_dx_quickstart(args["dx"])
        statuses.append(r["status"])
        sections.extend(["## 4. DX & Quickstart", f"- Status: **{r['status']}** (DX score `{r['dx_score']}/100`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "sdk_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_sdk_surface": _audit_sdk_surface,
    "audit_sdk_resilience": _audit_sdk_resilience,
    "audit_pagination_and_semver": _audit_pagination_and_semver,
    "audit_sdk_dx_quickstart": _audit_sdk_dx_quickstart,
    "render_sdk_review": _render_sdk_review,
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
    parser = argparse.ArgumentParser(prog="sdk-design-skill")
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
