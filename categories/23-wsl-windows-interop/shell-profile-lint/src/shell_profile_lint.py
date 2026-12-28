#!/usr/bin/env python3
"""Cross-Shell RC & Startup Profiler Linter (pure Python 3.12 stdlib).

Offline linter for .bashrc, .zshrc, and POSIX profile scripts focusing on
CRLF detection, startup latency hooks, duplicate PATH/exports, and hygiene.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-shell-profile-lint"

VALID_SHELLS = frozenset({"bash", "zsh", "sh", "auto"})

EXPORT_RE = re.compile(r"^\s*export\s+([A-Za-z_][A-Za-z0-9_]*)=(.*)$")
ALIAS_RE = re.compile(r"^\s*alias\s+([A-Za-z_][A-Za-z0-9_-]*)=(.*)$")
PATH_EXPORT_RE = re.compile(r"^\s*export\s+PATH=(.+)$")
SOURCE_RE = re.compile(r"^\s*(?:source|\.)\s+(.+)$")
UNQUOTED_VAR_RE = re.compile(r"^\s*export\s+[A-Za-z_][A-Za-z0-9_]*=\$[A-Za-z_{]")
MNT_REF_RE = re.compile(r"/mnt/[A-Za-z](?:/|\b)")

SLOW_HOOK_RULES: tuple[dict[str, Any], ...] = (
    {
        "id": "nvm_eager_load",
        "pattern": re.compile(r"nvm\.sh"),
        "est_ms": 220,
        "advice": "Lazy-load nvm on first node/npm invocation instead of sourcing at shell start.",
    },
    {
        "id": "conda_eager_init",
        "pattern": re.compile(r"conda(?:\.sh| initialize)"),
        "est_ms": 260,
        "advice": "Wrap conda initialization in a helper function triggered on demand.",
    },
    {
        "id": "pyenv_eager_init",
        "pattern": re.compile(r"pyenv\s+init"),
        "est_ms": 140,
        "advice": "Prefer --path mode or defer pyenv shims until needed.",
    },
    {
        "id": "rbenv_eager_init",
        "pattern": re.compile(r"rbenv\s+init"),
        "est_ms": 120,
        "advice": "Add shims dir directly to PATH and initialize rbenv lazily.",
    },
    {
        "id": "rvm_eager_load",
        "pattern": re.compile(r"\.rvm/scripts/rvm"),
        "est_ms": 200,
        "advice": "Avoid sourcing rvm unconditionally on non-Ruby shells.",
    },
    {
        "id": "asdf_eager_load",
        "pattern": re.compile(r"asdf\.sh"),
        "est_ms": 110,
        "advice": "Cache asdf shim paths or migrate heavy shims to direct tool bins.",
    },
    {
        "id": "zsh_compinit_full",
        "pattern": re.compile(r"\bcompinit\b(?!.*-C)"),
        "est_ms": 95,
        "advice": "Use compinit -C when .zcompdump is younger than 24 hours.",
    },
    {
        "id": "brew_shellenv",
        "pattern": re.compile(r"brew\s+shellenv"),
        "est_ms": 85,
        "advice": "Hardcode resolved brew environment exports instead of spawning brew each login.",
    },
    {
        "id": "oh_my_zsh_load",
        "pattern": re.compile(r"oh-my-zsh\.sh"),
        "est_ms": 180,
        "advice": "Trim unused plugins and defer heavy git-prompt themes.",
    },
    {
        "id": "sdkman_init",
        "pattern": re.compile(r"sdkman-init\.sh"),
        "est_ms": 160,
        "advice": "Lazy-load sdkman when invoking jvm build tools.",
    },
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_shell_profile",
        "description": (
            "Statically audit .bashrc, .zshrc, or POSIX profile content for CRLF "
            "endings, duplicate PATH appends, unquoted expansions, /mnt sourcing, "
            "and command-substitution hotspots."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "shell_type": {
                    "type": "string",
                    "enum": ["auto", "bash", "zsh", "sh"],
                    "default": "auto",
                },
            },
            "required": ["content"],
        },
    },
    {
        "name": "estimate_startup_cost",
        "description": (
            "Estimate shell startup latency in milliseconds by scanning for eager "
            "version managers, compinit scans, prompt frameworks, and /mnt access."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "base_ms": {"type": "integer", "default": 25},
            },
            "required": ["content"],
        },
    },
    {
        "name": "detect_duplicate_exports",
        "description": (
            "Detect repeated export variables, duplicate aliases, and duplicate "
            "PATH append segments across one or more RC files."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "content": {"type": "string"},
                        },
                        "required": ["name", "content"],
                    },
                },
            },
            "required": ["files"],
        },
    },
    {
        "name": "normalize_profile_text",
        "description": (
            "Normalize RC script content to LF line endings, remove exact duplicate "
            "PATH export lines, and collapse consecutive blank lines."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "max_blank_lines": {"type": "integer", "default": 1},
            },
            "required": ["content"],
        },
    },
]


def _detect_shell(content: str, requested: str) -> str:
    if requested in ("bash", "zsh", "sh"):
        return requested
    if "compinit" in content or "setopt" in content or "oh-my-zsh" in content:
        return "zsh"
    if "shopt" in content or "BASH_" in content or "complete -F" in content:
        return "bash"
    return "sh"


def _strip_comments(line: str) -> str:
    stripped = line.lstrip()
    if stripped.startswith("#"):
        return ""
    return line


def _extract_path_segments(rhs: str) -> list[str]:
    cleaned = rhs.strip().strip('"').strip("'")
    segments: list[str] = []
    for part in cleaned.split(":"):
        token = part.strip()
        if not token or token in ("$PATH", "${PATH}"):
            continue
        segments.append(token)
    return segments


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_shell_profile(content: str, shell_type: str = "auto") -> dict[str, Any]:
    """Audit shell RC text for hygiene, CRLF, quoting, and cross-FS issues."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    if shell_type not in VALID_SHELLS:
        raise ValueError(f"Unsupported shell_type: {shell_type}")

    detected = _detect_shell(content, shell_type)
    findings: list[dict[str, Any]] = []
    crlf_count = content.count("\r\n")
    bare_cr_count = content.count("\r") - crlf_count

    if crlf_count > 0:
        findings.append({
            "code": "CRLF_LINE_ENDINGS",
            "severity": "error",
            "line": 0,
            "message": f"Detected {crlf_count} CRLF line endings; POSIX shells require LF.",
        })
    if bare_cr_count > 0:
        findings.append({
            "code": "BARE_CR_CHARS",
            "severity": "error",
            "line": 0,
            "message": f"Detected {bare_cr_count} bare CR characters.",
        })

    seen_path_segs: dict[str, int] = {}
    seen_aliases: dict[str, int] = {}
    lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    for line_no, raw in enumerate(lines, start=1):
        code = _strip_comments(raw)
        if not code.strip():
            continue

        if UNQUOTED_VAR_RE.match(code):
            findings.append({
                "code": "UNQUOTED_EXPORT_EXPANSION",
                "severity": "warning",
                "line": line_no,
                "message": "Unquoted variable expansion in export may split on spaces.",
            })

        if "$(" in code or "`" in code:
            findings.append({
                "code": "COMMAND_SUBSTITUTION_AT_STARTUP",
                "severity": "info",
                "line": line_no,
                "message": "Command substitution runs on every shell launch; cache when possible.",
            })

        if MNT_REF_RE.search(code):
            is_source = bool(SOURCE_RE.match(code))
            findings.append({
                "code": "MNT_SOURCE_IN_PROFILE" if is_source else "MNT_PATH_IN_PROFILE",
                "severity": "warning",
                "line": line_no,
                "message": "Referencing /mnt cross-FS paths in startup files adds DrvFs latency.",
            })

        if "umask 000" in code or "umask 0000" in code:
            findings.append({
                "code": "OVERLY_PERMISSIVE_UMASK",
                "severity": "error",
                "line": line_no,
                "message": "umask 000 creates world-writable files by default.",
            })

        pm = PATH_EXPORT_RE.match(code)
        if pm:
            for seg in _extract_path_segments(pm.group(1)):
                if seg in seen_path_segs:
                    findings.append({
                        "code": "DUPLICATE_PATH_APPEND",
                        "severity": "warning",
                        "line": line_no,
                        "message": f"PATH segment {seg!r} already appended at line {seen_path_segs[seg]}.",
                    })
                else:
                    seen_path_segs[seg] = line_no

        am = ALIAS_RE.match(code)
        if am:
            alias_name = am.group(1)
            if alias_name in seen_aliases:
                findings.append({
                    "code": "DUPLICATE_ALIAS",
                    "severity": "warning",
                    "line": line_no,
                    "message": f"Alias {alias_name!r} redefines alias from line {seen_aliases[alias_name]}.",
                })
            else:
                seen_aliases[alias_name] = line_no

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "shell_type": detected,
        "line_count": len(lines),
        "crlf_count": crlf_count,
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "hygiene_score": _score(findings),
    }


def estimate_startup_cost(content: str, base_ms: int = 25) -> dict[str, Any]:
    """Estimate startup latency from known slow hooks and /mnt references."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    if base_ms < 0:
        raise ValueError("base_ms must be >= 0")

    lines = content.replace("\r\n", "\n").split("\n")
    hits: list[dict[str, Any]] = []
    seen_rules: set[str] = set()
    total_ms = base_ms

    for line_no, raw in enumerate(lines, start=1):
        code = _strip_comments(raw)
        if not code.strip():
            continue
        for rule in SLOW_HOOK_RULES:
            if rule["id"] in seen_rules:
                continue
            if rule["pattern"].search(code):
                seen_rules.add(rule["id"])
                total_ms += rule["est_ms"]
                hits.append({
                    "rule_id": rule["id"],
                    "line": line_no,
                    "est_ms": rule["est_ms"],
                    "advice": rule["advice"],
                })
        if SOURCE_RE.match(code) and MNT_REF_RE.search(code):
            total_ms += 45
            hits.append({
                "rule_id": "mnt_source_io",
                "line": line_no,
                "est_ms": 45,
                "advice": "Mirror sourced scripts onto native Linux ext4.",
            })

    if total_ms >= 400:
        rating = "slow"
    elif total_ms >= 150:
        rating = "moderate"
    else:
        rating = "fast"

    return {
        "base_ms": base_ms,
        "estimated_total_ms": total_ms,
        "rating": rating,
        "hook_count": len(hits),
        "hooks": hits,
    }


def detect_duplicate_exports(files: list[dict[str, str]]) -> dict[str, Any]:
    """Find duplicate exports, aliases, and PATH appends across RC files."""
    if not isinstance(files, list):
        raise ValueError("files must be a list of {name, content} objects")

    export_locs: dict[str, list[dict[str, Any]]] = {}
    alias_locs: dict[str, list[dict[str, Any]]] = {}
    path_locs: dict[str, list[dict[str, Any]]] = {}

    for item in files:
        if not isinstance(item, dict) or "name" not in item or "content" not in item:
            raise ValueError("Each file entry requires 'name' and 'content'")
        fname = str(item["name"])
        text = str(item["content"]).replace("\r\n", "\n")
        for line_no, raw in enumerate(text.split("\n"), start=1):
            code = _strip_comments(raw)
            if not code.strip():
                continue
            em = EXPORT_RE.match(code)
            if em:
                var = em.group(1)
                if var != "PATH":
                    export_locs.setdefault(var, []).append({"file": fname, "line": line_no})
            am = ALIAS_RE.match(code)
            if am:
                alias_locs.setdefault(am.group(1), []).append({"file": fname, "line": line_no})
            pm = PATH_EXPORT_RE.match(code)
            if pm:
                for seg in _extract_path_segments(pm.group(1)):
                    path_locs.setdefault(seg, []).append({"file": fname, "line": line_no})

    dup_exports = {k: v for k, v in sorted(export_locs.items()) if len(v) > 1}
    dup_aliases = {k: v for k, v in sorted(alias_locs.items()) if len(v) > 1}
    dup_paths = {k: v for k, v in sorted(path_locs.items()) if len(v) > 1}

    return {
        "file_count": len(files),
        "duplicate_export_count": len(dup_exports),
        "duplicate_alias_count": len(dup_aliases),
        "duplicate_path_count": len(dup_paths),
        "duplicate_exports": dup_exports,
        "duplicate_aliases": dup_aliases,
        "duplicate_paths": dup_paths,
    }


def normalize_profile_text(content: str, max_blank_lines: int = 1) -> dict[str, Any]:
    """Convert CRLF to LF, drop exact duplicate PATH lines, and tidy blanks."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    if max_blank_lines < 0:
        raise ValueError("max_blank_lines must be >= 0")

    crlf_fixed = content.count("\r\n")
    raw_lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out_lines: list[str] = []
    seen_path_lines: set[str] = set()
    removed_duplicates: list[str] = []
    blank_run = 0

    for line in raw_lines:
        clean_line = line.rstrip()
        if not clean_line:
            blank_run += 1
            if blank_run <= max_blank_lines:
                out_lines.append("")
            continue
        blank_run = 0
        if PATH_EXPORT_RE.match(clean_line):
            norm_key = re.sub(r"\s+", " ", clean_line.strip())
            if norm_key in seen_path_lines:
                removed_duplicates.append(clean_line.strip())
                continue
            seen_path_lines.add(norm_key)
        out_lines.append(clean_line)

    normalized = "\n".join(out_lines).rstrip("\n")
    if normalized:
        normalized += "\n"

    return {
        "crlf_converted": crlf_fixed,
        "removed_duplicate_path_lines": len(removed_duplicates),
        "removed_lines": removed_duplicates,
        "original_line_count": len(raw_lines),
        "normalized_line_count": len(normalized.splitlines()),
        "normalized_content": normalized,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the shell profile linter."""
    args = arguments or {}
    if name == "audit_shell_profile":
        return audit_shell_profile(
            content=args["content"],
            shell_type=args.get("shell_type", "auto"),
        )
    if name == "estimate_startup_cost":
        return estimate_startup_cost(
            content=args["content"],
            base_ms=int(args.get("base_ms", 25)),
        )
    if name == "detect_duplicate_exports":
        return detect_duplicate_exports(files=args["files"])
    if name == "normalize_profile_text":
        return normalize_profile_text(
            content=args["content"],
            max_blank_lines=int(args.get("max_blank_lines", 1)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-Shell RC & Startup Profiler Linter")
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
