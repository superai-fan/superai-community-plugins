#!/usr/bin/env python3
"""Cross-OS File Extension & MIME Handler Auditor (pure Python 3.12 stdlib).

Offline auditor for extension-to-MIME-to-handler mappings across Windows and
WSL, detecting ambiguity, MIME drift, risky script bindings, and unsafe templates.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-file-assoc-auditor"

VALID_SCOPES = frozenset({"windows", "wsl", "both"})
EXT_RE = re.compile(r"^\.[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")
MIME_RE = re.compile(r"^[a-z0-9][a-z0-9.+-]*/[a-z0-9][a-z0-9.+-]*$")

CANONICAL_MIME_MAP: dict[str, str] = {
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".json": "application/json",
    ".yaml": "application/yaml",
    ".yml": "application/yaml",
    ".toml": "application/toml",
    ".xml": "application/xml",
    ".csv": "text/csv",
    ".html": "text/html",
    ".css": "text/css",
    ".js": "text/javascript",
    ".ts": "text/typescript",
    ".py": "text/x-python",
    ".sh": "application/x-sh",
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".zip": "application/zip",
    ".tar": "application/x-tar",
    ".gz": "application/gzip",
    ".wasm": "application/wasm",
}

RISKY_SCRIPT_EXTENSIONS = frozenset({
    ".bat",
    ".cmd",
    ".ps1",
    ".vbs",
    ".hta",
    ".scr",
    ".msi",
    ".dll",
    ".exe",
    ".reg",
    ".sh",
    ".js",
})

UNSAFE_TEMPLATE_TOKENS = ("| sh", "| bash", "&& rm", "; rm", "$(")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_associations",
        "description": (
            "Audit extension-to-MIME-to-handler mappings across Windows and WSL "
            "for invalid syntax, ambiguous primary handlers, cross-OS drift, and risky types."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mappings": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["mappings"],
        },
    },
    {
        "name": "detect_mime_conflicts",
        "description": (
            "Compare observed extension-to-MIME mappings against canonical MIME "
            "definitions and flag mismatches, generic fallbacks, and case duplicates."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mappings": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "custom_canonical": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                },
            },
            "required": ["mappings"],
        },
    },
    {
        "name": "lint_handler_security",
        "description": (
            "Lint handler command templates for unquoted or missing file placeholders, "
            "wildcard scopes, risky auto-execute extensions, and unsafe shell tokens."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "handlers": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["handlers"],
        },
    },
    {
        "name": "build_mapping_matrix",
        "description": (
            "Reconcile Windows and WSL mappings into a normalized declarative JSON "
            "association matrix with risk ratings and resolution notes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mappings": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["mappings"],
        },
    },
]


def _normalize_ext(raw_ext: str) -> str:
    text = raw_ext.strip()
    if text and not text.startswith("."):
        text = "." + text
    return text


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def _placeholder_is_quoted(template: str) -> tuple[bool, bool]:
    has_placeholder = any(tok in template for tok in ("{file}", "%s", "%1"))
    if not has_placeholder:
        return False, False
    quoted_patterns = (
        '"{file}"',
        "'{file}'",
        '"%s"',
        "'%s'",
        '"%1"',
        "'%1'",
    )
    return True, any(pat in template for pat in quoted_patterns)


def audit_associations(mappings: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit extension, MIME, and handler mappings across OS scopes."""
    if not isinstance(mappings, list):
        raise ValueError("mappings must be a list of objects")

    findings: list[dict[str, Any]] = []
    primary_by_scope: dict[tuple[str, str], list[str]] = {}
    mimes_by_ext: dict[str, set[str]] = {}
    handlers_by_ext: dict[str, dict[str, set[str]]] = {}

    for idx, entry in enumerate(mappings):
        if not isinstance(entry, dict):
            raise ValueError(f"Mapping at index {idx} must be an object")

        raw_ext = _normalize_ext(str(entry.get("extension", "")))
        ext = raw_ext.lower()
        mime = str(entry.get("mime_type", "")).strip().lower()
        handler = str(entry.get("handler", "")).strip()
        os_scope = str(entry.get("os_scope", "both")).strip().lower()
        is_primary = bool(entry.get("primary", True))
        auto_run = bool(entry.get("auto_run", False))

        if not EXT_RE.match(raw_ext):
            findings.append({
                "code": "INVALID_EXTENSION",
                "severity": "error",
                "extension": raw_ext,
                "message": f"Invalid file extension syntax: {raw_ext!r}.",
            })
            continue

        if mime and not MIME_RE.match(mime):
            findings.append({
                "code": "INVALID_MIME_TYPE",
                "severity": "error",
                "extension": ext,
                "message": f"Invalid MIME type syntax: {mime!r}.",
            })

        if os_scope not in VALID_SCOPES:
            findings.append({
                "code": "INVALID_OS_SCOPE",
                "severity": "error",
                "extension": ext,
                "message": f"os_scope {os_scope!r} must be one of {sorted(VALID_SCOPES)}.",
            })
            continue

        if not handler:
            findings.append({
                "code": "MISSING_HANDLER",
                "severity": "error",
                "extension": ext,
                "message": f"Extension {ext} is missing a handler identifier.",
            })
            continue

        if ext in RISKY_SCRIPT_EXTENSIONS:
            findings.append({
                "code": "RISKY_SCRIPT_AUTO_RUN" if auto_run else "RISKY_SCRIPT_ASSOCIATION",
                "severity": "error" if auto_run else "warning",
                "extension": ext,
                "message": (
                    f"Extension {ext} is executable/script-capable; review handler {handler!r}."
                ),
            })

        scopes_to_check = ("windows", "wsl") if os_scope == "both" else (os_scope,)
        for sc in scopes_to_check:
            if is_primary:
                primary_by_scope.setdefault((ext, sc), []).append(handler)
            handlers_by_ext.setdefault(ext, {}).setdefault(sc, set()).add(handler)
        if mime:
            mimes_by_ext.setdefault(ext, set()).add(mime)

    for (ext, sc), h_list in sorted(primary_by_scope.items()):
        if len(set(h_list)) > 1:
            findings.append({
                "code": "AMBIGUOUS_PRIMARY_HANDLER",
                "severity": "error",
                "extension": ext,
                "message": f"Multiple primary handlers for {ext} on {sc}: {sorted(set(h_list))}.",
            })

    for ext, mimes in sorted(mimes_by_ext.items()):
        if len(mimes) > 1:
            findings.append({
                "code": "CROSS_OS_MIME_DRIFT",
                "severity": "warning",
                "extension": ext,
                "message": f"Extension {ext} maps to conflicting MIME types: {sorted(mimes)}.",
            })

    for ext, scope_map in sorted(handlers_by_ext.items()):
        if "windows" in scope_map and "wsl" in scope_map:
            win_h = scope_map["windows"]
            wsl_h = scope_map["wsl"]
            if win_h != wsl_h:
                findings.append({
                    "code": "CROSS_OS_HANDLER_MISMATCH",
                    "severity": "info",
                    "extension": ext,
                    "message": (
                        f"Extension {ext} uses different handlers (windows={sorted(win_h)}, "
                        f"wsl={sorted(wsl_h)})."
                    ),
                })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "total_mappings": len(mappings),
        "unique_extensions": len(handlers_by_ext),
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "hygiene_score": _score(findings),
    }


def detect_mime_conflicts(
    mappings: list[dict[str, Any]],
    custom_canonical: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Check observed extension-to-MIME bindings against canonical MIME rules."""
    if not isinstance(mappings, list):
        raise ValueError("mappings must be a list of objects")

    canonical = dict(CANONICAL_MIME_MAP)
    if isinstance(custom_canonical, dict):
        for k, v in custom_canonical.items():
            canonical[_normalize_ext(str(k)).lower()] = str(v).strip().lower()

    findings: list[dict[str, Any]] = []
    variants_by_ext: dict[str, set[str]] = {}
    mimes_by_ext: dict[str, set[str]] = {}

    for entry in mappings:
        raw_ext = _normalize_ext(str(entry.get("extension", "")))
        ext = raw_ext.lower()
        mime = str(entry.get("mime_type", "")).strip().lower()
        if not ext:
            continue
        variants_by_ext.setdefault(ext, set()).add(raw_ext)
        if mime:
            mimes_by_ext.setdefault(ext, set()).add(mime)

        expected = canonical.get(ext)
        if expected and mime == "application/octet-stream":
            findings.append({
                "code": "GENERIC_OCTET_STREAM_FALLBACK",
                "severity": "warning",
                "extension": ext,
                "observed_mime": mime,
                "expected_mime": expected,
                "message": f"{ext} uses generic application/octet-stream instead of {expected}.",
            })
        elif expected and mime and mime != expected:
            findings.append({
                "code": "MIME_CANONICAL_MISMATCH",
                "severity": "error",
                "extension": ext,
                "observed_mime": mime,
                "expected_mime": expected,
                "message": f"{ext} mapped to {mime}, expected canonical {expected}.",
            })

    for ext, variants in sorted(variants_by_ext.items()):
        if len(variants) > 1:
            findings.append({
                "code": "EXTENSION_CASE_VARIANT",
                "severity": "warning",
                "extension": ext,
                "variants": sorted(variants),
                "message": f"Multiple casing variants declared for {ext}: {sorted(variants)}.",
            })

    for ext, mimes in sorted(mimes_by_ext.items()):
        if len(mimes) > 1:
            findings.append({
                "code": "MULTIPLE_MIMES_FOR_EXTENSION",
                "severity": "error",
                "extension": ext,
                "observed_mimes": sorted(mimes),
                "message": f"Extension {ext} binds multiple MIME types: {sorted(mimes)}.",
            })

    return {
        "checked_extensions": len(variants_by_ext),
        "conflict_count": len(findings),
        "findings": findings,
        "clean": len(findings) == 0,
    }


def lint_handler_security(handlers: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit handler command templates and execution policies for safety issues."""
    if not isinstance(handlers, list):
        raise ValueError("handlers must be a list of objects")

    findings: list[dict[str, Any]] = []
    for idx, item in enumerate(handlers):
        if not isinstance(item, dict):
            raise ValueError(f"Handler at index {idx} must be an object")

        hid = str(item.get("handler_id", f"handler-{idx}")).strip()
        template = str(item.get("command_template", "")).strip()
        extensions = [_normalize_ext(str(e)).lower() for e in item.get("extensions", [])]
        auto_execute = bool(item.get("auto_execute", False))
        allow_remote_url = bool(item.get("allow_remote_url", False))

        if not template:
            findings.append({
                "code": "EMPTY_COMMAND_TEMPLATE",
                "severity": "error",
                "handler_id": hid,
                "message": "Handler command_template is empty.",
            })
            continue

        has_ph, is_quoted = _placeholder_is_quoted(template)
        if not has_ph:
            findings.append({
                "code": "MISSING_FILE_PLACEHOLDER",
                "severity": "warning",
                "handler_id": hid,
                "message": "Template lacks a file placeholder ({file}, %s, or %1).",
            })
        elif not is_quoted:
            findings.append({
                "code": "UNQUOTED_PLACEHOLDER",
                "severity": "error",
                "handler_id": hid,
                "message": "File placeholder is unquoted; spaces or metacharacters may split args.",
            })

        for tok in UNSAFE_TEMPLATE_TOKENS:
            if tok in template:
                findings.append({
                    "code": "UNSAFE_SHELL_TOKEN",
                    "severity": "error",
                    "handler_id": hid,
                    "message": f"Template contains risky shell token {tok!r}.",
                })

        if ".*" in extensions or "*" in item.get("extensions", []):
            findings.append({
                "code": "WILDCARD_EXTENSION_SCOPE",
                "severity": "warning",
                "handler_id": hid,
                "message": "Handler claims wildcard extension scope.",
            })

        risky_exts = [e for e in extensions if e in RISKY_SCRIPT_EXTENSIONS]
        if auto_execute and risky_exts:
            findings.append({
                "code": "AUTO_EXECUTE_RISKY_EXTENSIONS",
                "severity": "error",
                "handler_id": hid,
                "message": f"Auto-execute enabled for risky extensions: {sorted(risky_exts)}.",
            })

        if allow_remote_url and auto_execute:
            findings.append({
                "code": "REMOTE_URL_AUTO_EXECUTE",
                "severity": "error",
                "handler_id": hid,
                "message": "Remote URL handling must not auto-execute.",
            })

    blocked = any(f["severity"] == "error" for f in findings)
    return {
        "total_handlers": len(handlers),
        "blocked": blocked,
        "finding_count": len(findings),
        "findings": findings,
        "security_score": _score(findings),
    }


def build_mapping_matrix(mappings: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a reconciled cross-OS extension mapping matrix JSON."""
    if not isinstance(mappings, list):
        raise ValueError("mappings must be a list of objects")

    grouped: dict[str, dict[str, Any]] = {}
    for entry in mappings:
        if not isinstance(entry, dict):
            continue
        ext = _normalize_ext(str(entry.get("extension", ""))).lower()
        if not EXT_RE.match(ext):
            continue
        mime = str(entry.get("mime_type", "")).strip().lower()
        handler = str(entry.get("handler", "")).strip()
        os_scope = str(entry.get("os_scope", "both")).strip().lower()

        slot = grouped.setdefault(ext, {
            "extension": ext,
            "canonical_mime": CANONICAL_MIME_MAP.get(ext),
            "observed_mimes": set(),
            "windows_handlers": set(),
            "wsl_handlers": set(),
            "risk_level": "high" if ext in RISKY_SCRIPT_EXTENSIONS else "low",
        })
        if mime:
            slot["observed_mimes"].add(mime)
        if handler:
            if os_scope in ("windows", "both"):
                slot["windows_handlers"].add(handler)
            if os_scope in ("wsl", "both"):
                slot["wsl_handlers"].add(handler)

    rows: list[dict[str, Any]] = []
    for ext in sorted(grouped):
        slot = grouped[ext]
        obs_mimes = sorted(slot["observed_mimes"])
        preferred_mime = slot["canonical_mime"] or (obs_mimes[0] if obs_mimes else "application/octet-stream")
        win_h = sorted(slot["windows_handlers"])
        wsl_h = sorted(slot["wsl_handlers"])
        notes: list[str] = []
        if len(obs_mimes) > 1:
            notes.append("Normalize conflicting MIME types to preferred_mime.")
        if len(win_h) > 1:
            notes.append("Select one primary Windows handler.")
        if len(wsl_h) > 1:
            notes.append("Select one primary WSL handler.")
        if slot["risk_level"] == "high":
            notes.append("Require explicit open/edit mode instead of auto-execution.")

        rows.append({
            "extension": ext,
            "preferred_mime": preferred_mime,
            "observed_mimes": obs_mimes,
            "windows_handlers": win_h,
            "wsl_handlers": wsl_h,
            "risk_level": slot["risk_level"],
            "notes": notes,
        })

    return {
        "schema_version": "1.0",
        "extension_count": len(rows),
        "high_risk_count": sum(1 for r in rows if r["risk_level"] == "high"),
        "matrix": rows,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the file-association auditor."""
    args = arguments or {}
    if name == "audit_associations":
        return audit_associations(mappings=args["mappings"])
    if name == "detect_mime_conflicts":
        return detect_mime_conflicts(
            mappings=args["mappings"],
            custom_canonical=args.get("custom_canonical"),
        )
    if name == "lint_handler_security":
        return lint_handler_security(handlers=args["handlers"])
    if name == "build_mapping_matrix":
        return build_mapping_matrix(mappings=args["mappings"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS File Extension & MIME Handler Auditor")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")

    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
