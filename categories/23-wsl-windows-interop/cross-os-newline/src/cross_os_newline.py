#!/usr/bin/env python3
"""Repo Binary vs Text & EOL Policy Auditor (pure Python 3.12 stdlib).

Offline auditor for mixed LF/CRLF endings, missing final newlines, UTF-8 BOM
traps, binary-vs-text policy mismatches, and EOL normalization.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import sys
from typing import Any

PLUGIN_ID = "superai-cross-os-newline"

UTF8_BOM = "\ufeff"
CRLF_EXTS = frozenset({".bat", ".cmd", ".ps1"})
BINARY_EXTS = frozenset({
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".woff",
    ".woff2",
    ".wasm",
    ".sqlite",
    ".db",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_eol_samples",
        "description": (
            "Audit repo file samples for mixed LF/CRLF endings, bare CR, missing "
            "final newline, UTF-8 BOM, and policy mismatch against expected EOL."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "require_final_newline": {"type": "boolean", "default": True},
            },
            "required": ["files"],
        },
    },
    {
        "name": "detect_binary_policy_mismatch",
        "description": (
            "Flag binary extensions declared as text or text files containing "
            "embedded NUL bytes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["files"],
        },
    },
    {
        "name": "normalize_eol_content",
        "description": (
            "Normalize text content to LF or CRLF, optionally strip UTF-8 BOM, "
            "and ensure a single trailing final newline."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "target_eol": {
                    "type": "string",
                    "enum": ["lf", "crlf"],
                    "default": "lf",
                },
                "strip_bom": {"type": "boolean", "default": True},
                "ensure_final_newline": {"type": "boolean", "default": True},
            },
            "required": ["content"],
        },
    },
    {
        "name": "summarize_repo_eol_health",
        "description": (
            "Aggregate EOL compliance statistics and finding counts by file extension."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["files"],
        },
    },
]


def _ext_of(path: str) -> str:
    _, ext = posixpath.splitext(path.lower())
    return ext


def _expected_eol(path: str, explicit: str | None) -> str:
    if explicit and explicit.lower() in ("lf", "crlf"):
        return explicit.lower()
    if _ext_of(path) in CRLF_EXTS:
        return "crlf"
    return "lf"


def _analyze_eol_counts(text: str) -> dict[str, int]:
    crlf = text.count("\r\n")
    without_crlf = text.replace("\r\n", "")
    lf = without_crlf.count("\n")
    cr = without_crlf.count("\r")
    return {"crlf": crlf, "lf": lf, "cr": cr}


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_eol_samples(
    files: list[dict[str, Any]],
    require_final_newline: bool = True,
) -> dict[str, Any]:
    """Audit file content samples for EOL consistency, BOM, and final newlines."""
    if not isinstance(files, list):
        raise ValueError("files must be a list of objects")

    findings: list[dict[str, Any]] = []
    for idx, entry in enumerate(files):
        if not isinstance(entry, dict):
            raise ValueError(f"File entry at index {idx} must be an object")
        path = str(entry.get("path", f"file-{idx}")).strip()
        content = str(entry.get("content", ""))
        expected = _expected_eol(path, entry.get("expected_eol"))

        if _ext_of(path) in BINARY_EXTS:
            continue

        has_bom = content.startswith(UTF8_BOM)
        if has_bom:
            findings.append({
                "code": "UTF8_BOM_PRESENT",
                "severity": "error" if expected == "lf" else "warning",
                "path": path,
                "message": f"File {path!r} begins with UTF-8 BOM.",
            })

        body = content.lstrip(UTF8_BOM)
        counts = _analyze_eol_counts(body)
        has_crlf = counts["crlf"] > 0
        has_lf = counts["lf"] > 0
        has_cr = counts["cr"] > 0

        if has_crlf and has_lf:
            findings.append({
                "code": "MIXED_LINE_ENDINGS",
                "severity": "error",
                "path": path,
                "message": f"Mixed EOLs in {path!r} (crlf={counts['crlf']}, lf={counts['lf']}).",
            })
        elif expected == "lf" and has_crlf:
            findings.append({
                "code": "UNEXPECTED_CRLF",
                "severity": "error",
                "path": path,
                "message": f"Expected LF in {path!r}, found {counts['crlf']} CRLF endings.",
            })
        elif expected == "crlf" and has_lf:
            findings.append({
                "code": "UNEXPECTED_LF",
                "severity": "warning",
                "path": path,
                "message": f"Expected CRLF in {path!r}, found {counts['lf']} LF endings.",
            })

        if has_cr:
            findings.append({
                "code": "BARE_CR_FOUND",
                "severity": "error",
                "path": path,
                "message": f"File {path!r} contains {counts['cr']} bare CR characters.",
            })

        if "\x00" in body:
            findings.append({
                "code": "NUL_BYTE_IN_TEXT",
                "severity": "error",
                "path": path,
                "message": f"File {path!r} contains NUL bytes; classify as binary.",
            })

        if require_final_newline and body and not (body.endswith("\n") or body.endswith("\r\n")):
            findings.append({
                "code": "MISSING_FINAL_NEWLINE",
                "severity": "info",
                "path": path,
                "message": f"File {path!r} lacks a trailing newline.",
            })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "file_count": len(files),
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "hygiene_score": _score(findings),
    }


def detect_binary_policy_mismatch(files: list[dict[str, Any]]) -> dict[str, Any]:
    """Identify binary/text classification mismatches across file entries."""
    if not isinstance(files, list):
        raise ValueError("files must be a list of objects")

    mismatches: list[dict[str, str]] = []
    for entry in files:
        if not isinstance(entry, dict):
            continue
        path = str(entry.get("path", "")).strip()
        ext = _ext_of(path)
        declared = str(entry.get("declared_kind", "")).strip().lower()
        content = str(entry.get("content", ""))

        if ext in BINARY_EXTS and declared == "text":
            mismatches.append({
                "path": path,
                "code": "BINARY_EXT_DECLARED_TEXT",
                "message": f"Extension {ext} should be marked binary, not text.",
            })
        if ext not in BINARY_EXTS and "\x00" in content:
            mismatches.append({
                "path": path,
                "code": "NUL_BYTES_IN_DECLARED_TEXT",
                "message": f"File {path!r} contains NUL bytes; treat as binary.",
            })

    return {
        "checked_count": len(files),
        "mismatch_count": len(mismatches),
        "clean": len(mismatches) == 0,
        "mismatches": mismatches,
    }


def normalize_eol_content(
    content: str,
    target_eol: str = "lf",
    strip_bom: bool = True,
    ensure_final_newline: bool = True,
) -> dict[str, Any]:
    """Normalize text content line endings, BOM, and trailing newline."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    if target_eol not in ("lf", "crlf"):
        raise ValueError(f"Unsupported target_eol: {target_eol}")

    bom_removed = False
    text = content
    if strip_bom and text.startswith(UTF8_BOM):
        text = text[1:]
        bom_removed = True

    before = _analyze_eol_counts(text)
    lf_text = text.replace("\r\n", "\n").replace("\r", "\n")
    if ensure_final_newline and lf_text and not lf_text.endswith("\n"):
        lf_text += "\n"

    eol_seq = "\n" if target_eol == "lf" else "\r\n"
    out = lf_text.replace("\n", eol_seq)
    return {
        "target_eol": target_eol,
        "bom_removed": bom_removed,
        "before_counts": before,
        "changed": out != content,
        "normalized_content": out,
    }


def summarize_repo_eol_health(files: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize EOL health and findings per file extension."""
    audit = audit_eol_samples(files)
    ext_stats: dict[str, dict[str, int]] = {}
    bad_paths = {f["path"] for f in audit["findings"] if f["severity"] in ("error", "warning")}

    for entry in files:
        if not isinstance(entry, dict):
            continue
        path = str(entry.get("path", "")).strip()
        ext = _ext_of(path) or "(none)"
        slot = ext_stats.setdefault(ext, {"total": 0, "clean": 0, "flagged": 0})
        slot["total"] += 1
        if path in bad_paths:
            slot["flagged"] += 1
        else:
            slot["clean"] += 1

    return {
        "file_count": len(files),
        "hygiene_score": audit["hygiene_score"],
        "valid": audit["valid"],
        "by_extension": dict(sorted(ext_stats.items())),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the cross-OS newline auditor."""
    args = arguments or {}
    if name == "audit_eol_samples":
        return audit_eol_samples(
            files=args["files"],
            require_final_newline=bool(args.get("require_final_newline", True)),
        )
    if name == "detect_binary_policy_mismatch":
        return detect_binary_policy_mismatch(files=args["files"])
    if name == "normalize_eol_content":
        return normalize_eol_content(
            content=args["content"],
            target_eol=args.get("target_eol", "lf"),
            strip_bom=bool(args.get("strip_bom", True)),
            ensure_final_newline=bool(args.get("ensure_final_newline", True)),
        )
    if name == "summarize_repo_eol_health":
        return summarize_repo_eol_health(files=args["files"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Repo Binary vs Text & EOL Policy Auditor")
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
