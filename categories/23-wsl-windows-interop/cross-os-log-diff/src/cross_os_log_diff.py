"""Cross-OS Build/Test Log Normalizer & Diff plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cross-os-log-diff"

BS = chr(92)
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
ISO_TS_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b")
CLOCK_TS_RE = re.compile(r"(?<!\d)\d{2}:\d{2}:\d{2}(?:\.\d+)?(?!\d)")
DURATION_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:ms|sec|secs|s)\b")
HEX_ADDR_RE = re.compile(r"\b0x[0-9a-fA-F]{6,}\b")
DRIVE_SLASH_RE = re.compile(r"\b([A-Za-z]):/")
WSL_MNT_RE = re.compile(r"/mnt/([a-zA-Z])/")
SEVERITY_LINE_RE = re.compile(r"\b(ERROR|FAILED|FAIL|EXCEPTION|TRACEBACK|WARNING|WARN)\b", re.IGNORECASE)


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "normalize_build_log",
        "description": "Strip ANSI escapes, CRLF, timestamps, durations, hex addresses, and fold OS path prefixes for cross-OS log parity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {
                    "type": "string",
                    "description": "Raw build or test log text.",
                },
                "strip_timestamps": {
                    "type": "boolean",
                    "description": "Mask ISO and HH:MM:SS timestamps (default true).",
                },
                "strip_durations": {
                    "type": "boolean",
                    "description": "Mask millisecond/second durations (default true).",
                },
                "strip_hex_addrs": {
                    "type": "boolean",
                    "description": "Mask memory addresses like 0x7fff1234 (default true).",
                },
                "fold_paths": {
                    "type": "boolean",
                    "description": "Convert backslashes to '/' and fold drive/mnt prefixes (default true).",
                },
                "trim_lines": {
                    "type": "boolean",
                    "description": "Strip trailing whitespace per line (default true).",
                },
            },
            "required": ["log_text"],
        },
    },
    {
        "name": "diff_cross_os_logs",
        "description": "Normalize two logs (e.g. Windows vs WSL) and produce a unified diff and equivalence summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_a": {
                    "type": "string",
                    "description": "Baseline log text (e.g. Windows).",
                },
                "log_b": {
                    "type": "string",
                    "description": "Target log text (e.g. Linux/WSL).",
                },
                "label_a": {
                    "type": "string",
                    "description": "Display label for log_a (default windows).",
                },
                "label_b": {
                    "type": "string",
                    "description": "Display label for log_b (default wsl).",
                },
                "ignore_blank_lines": {
                    "type": "boolean",
                    "description": "Drop empty lines before diffing (default false).",
                },
            },
            "required": ["log_a", "log_b"],
        },
    },
    {
        "name": "extract_log_errors",
        "description": "Normalize a log and extract error, failure, traceback, and warning lines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {
                    "type": "string",
                    "description": "Raw log text.",
                },
                "include_warnings": {
                    "type": "boolean",
                    "description": "Include WARN/WARNING lines in output (default true).",
                },
            },
            "required": ["log_text"],
        },
    },
    {
        "name": "summarize_log_noise",
        "description": "Count ANSI sequences, CRLF endings, timestamps, durations, hex addresses, and backslash separators in a log.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {
                    "type": "string",
                    "description": "Raw log text.",
                },
            },
            "required": ["log_text"],
        },
    },
]


def summarize_log_noise(log_text: str) -> dict[str, Any]:
    """Count platform-dependent noise tokens present in a raw log."""
    if not isinstance(log_text, str):
        raise ValueError("log_text must be a string")

    no_ansi = ANSI_RE.sub("", log_text)
    iso_hits = len(ISO_TS_RE.findall(no_ansi))
    no_iso = ISO_TS_RE.sub("", no_ansi)
    return {
        "ansi_escapes": len(ANSI_RE.findall(log_text)),
        "crlf_count": log_text.count("\r\n"),
        "cr_count": log_text.replace("\r\n", "").count("\r"),
        "iso_timestamps": iso_hits,
        "clock_timestamps": len(CLOCK_TS_RE.findall(no_iso)),
        "durations": len(DURATION_RE.findall(no_ansi)),
        "hex_addresses": len(HEX_ADDR_RE.findall(no_ansi)),
        "backslashes": no_ansi.count(BS),
        "wsl_mnt_prefixes": len(WSL_MNT_RE.findall(no_ansi)),
        "drive_prefixes": len(DRIVE_SLASH_RE.findall(no_ansi.replace(BS, "/"))),
    }


def normalize_build_log(
    log_text: str,
    strip_timestamps: bool = True,
    strip_durations: bool = True,
    strip_hex_addrs: bool = True,
    fold_paths: bool = True,
    trim_lines: bool = True,
) -> dict[str, Any]:
    """Normalize build/test log text to eliminate Windows vs Linux/WSL noise."""
    if not isinstance(log_text, str):
        raise ValueError("log_text must be a string")

    noise = summarize_log_noise(log_text)
    text = ANSI_RE.sub("", log_text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    if strip_timestamps:
        text = ISO_TS_RE.sub("<TS>", text)
        text = CLOCK_TS_RE.sub("<TIME>", text)
    if strip_durations:
        text = DURATION_RE.sub("<DUR>", text)
    if strip_hex_addrs:
        text = HEX_ADDR_RE.sub("<ADDR>", text)
    if fold_paths:
        text = text.replace(BS, "/")
        text = WSL_MNT_RE.sub(lambda m: f"<DRIVE:{m.group(1).lower()}>/", text)
        text = DRIVE_SLASH_RE.sub(lambda m: f"<DRIVE:{m.group(1).lower()}>/", text)

    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    if trim_lines:
        lines = [ln.rstrip(" \t") for ln in lines]

    return {
        "line_count": len(lines),
        "noise_removed": noise,
        "lines": lines,
        "normalized_text": "\n".join(lines) + ("\n" if lines else ""),
    }


def diff_cross_os_logs(
    log_a: str,
    log_b: str,
    label_a: str = "windows",
    label_b: str = "wsl",
    ignore_blank_lines: bool = False,
) -> dict[str, Any]:
    """Normalize two logs and compute unified diff plus semantic equivalence."""
    norm_a = normalize_build_log(log_a)
    norm_b = normalize_build_log(log_b)
    lines_a = [ln for ln in norm_a["lines"] if ln.strip()] if ignore_blank_lines else norm_a["lines"]
    lines_b = [ln for ln in norm_b["lines"] if ln.strip()] if ignore_blank_lines else norm_b["lines"]

    diff_lines = list(
        difflib.unified_diff(
            lines_a,
            lines_b,
            fromfile=label_a,
            tofile=label_b,
            lineterm="",
        )
    )
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    ratio = difflib.SequenceMatcher(None, lines_a, lines_b).ratio()

    return {
        "equivalent": not diff_lines,
        "similarity": round(ratio, 4),
        "added_lines": added,
        "removed_lines": removed,
        "diff_lines": diff_lines,
        "unified_diff": "\n".join(diff_lines),
        "noise_a": norm_a["noise_removed"],
        "noise_b": norm_b["noise_removed"],
    }


def extract_log_errors(
    log_text: str,
    include_warnings: bool = True,
) -> dict[str, Any]:
    """Extract normalized error/failure/warning lines from a build/test log."""
    norm = normalize_build_log(log_text)
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    for lineno, line in enumerate(norm["lines"], start=1):
        m = SEVERITY_LINE_RE.search(line)
        if not m:
            continue
        token = m.group(1).upper()
        if token in {"WARN", "WARNING"}:
            if include_warnings:
                warnings.append({"line": lineno, "tag": token, "text": line})
        else:
            errors.append({"line": lineno, "tag": token, "text": line})

    return {
        "line_count": norm["line_count"],
        "error_count": len(errors),
        "warning_count": len(warnings),
        "status": "pass" if not errors else "fail",
        "errors": errors,
        "warnings": warnings,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "normalize_build_log":
        return normalize_build_log(
            log_text=args["log_text"],
            strip_timestamps=bool(args.get("strip_timestamps", True)),
            strip_durations=bool(args.get("strip_durations", True)),
            strip_hex_addrs=bool(args.get("strip_hex_addrs", True)),
            fold_paths=bool(args.get("fold_paths", True)),
            trim_lines=bool(args.get("trim_lines", True)),
        )
    if name == "diff_cross_os_logs":
        return diff_cross_os_logs(
            log_a=args["log_a"],
            log_b=args["log_b"],
            label_a=args.get("label_a", "windows"),
            label_b=args.get("label_b", "wsl"),
            ignore_blank_lines=bool(args.get("ignore_blank_lines", False)),
        )
    if name == "extract_log_errors":
        return extract_log_errors(
            log_text=args["log_text"],
            include_warnings=bool(args.get("include_warnings", True)),
        )
    if name == "summarize_log_noise":
        return summarize_log_noise(log_text=args["log_text"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Build/Test Log Normalizer & Diff CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to execute")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        parsed = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
