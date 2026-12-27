#!/usr/bin/env python3
"""Cross-OS Env & PATH Hygiene Doctor (pure Python 3.12 stdlib).

Offline analyzer for Windows/POSIX PATH entries, WSLENV translation flags
(/p, /l, /u, /w), binary shadowing chains, and clean normalized exports.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-env-path-bridge"

BS = chr(92)
COLON = chr(58)
SEMICOLON = chr(59)
QUOTE = chr(34)

VALID_WSLENV_FLAGS = frozenset({"p", "l", "u", "w"})
FLAG_DESCRIPTIONS = {
    "p": "Translate a single path between Windows and WSL formats.",
    "l": "Translate a delimited list of paths between Windows and WSL formats.",
    "u": "Include only when invoking WSL from Windows.",
    "w": "Include only when invoking Windows from WSL.",
}
SENSITIVE_ENV_NAMES = frozenset({
    "PATH",
    "IFS",
    "LD_PRELOAD",
    "LD_LIBRARY_PATH",
    "PYTHONPATH",
    "PATHEXT",
    "COMSPEC",
})
WSLENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
WIN_DRIVE_RE = re.compile(r"^([A-Za-z]):(/.*)?$")
MNT_DRIVE_RE = re.compile(r"^/mnt/([A-Za-z])(/.*)?$")

WIN_PATH_WARN_LEN = 2048
WIN_PATH_ERR_LEN = 4096
POSIX_PATH_WARN_LEN = 4096
POSIX_PATH_ERR_LEN = 8192

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_path",
        "description": (
            "Parse and audit a Windows or POSIX PATH for duplicates, empty or relative "
            "entries, quotes, trailing slashes, cross-OS /mnt entries, and length limits."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path_value": {
                    "oneOf": [
                        {"type": "string"},
                        {"type": "array", "items": {"type": "string"}},
                    ],
                    "description": "PATH string or ordered list of directory entries.",
                },
                "os_style": {
                    "type": "string",
                    "enum": ["auto", "posix", "windows"],
                    "default": "auto",
                },
                "allow_mnt_interop": {
                    "type": "boolean",
                    "default": False,
                },
            },
            "required": ["path_value"],
        },
    },
    {
        "name": "parse_wslenv",
        "description": (
            "Parse and validate a WSLENV specification (/p, /l, /u, /w flags), "
            "detecting duplicate variables, invalid/conflicting flags, and risky names."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "wslenv_value": {
                    "type": "string",
                    "description": "Colon-separated WSLENV string.",
                },
            },
            "required": ["wslenv_value"],
        },
    },
    {
        "name": "detect_shadowed_binaries",
        "description": (
            "Identify winning executable paths and shadowing chains across ordered "
            "PATH directories, highlighting cross-OS /mnt shadows."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path_value": {
                    "oneOf": [
                        {"type": "string"},
                        {"type": "array", "items": {"type": "string"}},
                    ],
                },
                "inventory": {
                    "type": "object",
                    "description": "Mapping of directory path to list of executable names.",
                    "additionalProperties": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "os_style": {
                    "type": "string",
                    "enum": ["auto", "posix", "windows"],
                    "default": "auto",
                },
                "case_insensitive": {
                    "type": "boolean",
                    "default": False,
                },
            },
            "required": ["path_value", "inventory"],
        },
    },
    {
        "name": "generate_normalized_exports",
        "description": (
            "Generate deduplicated, filtered, normalized exports for POSIX PATH, "
            "Windows PATH, and WSLENV in posix_sh, wslenv_spec, kv_manifest, or json format."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "posix_path": {"type": "string", "default": ""},
                "windows_path": {"type": "string", "default": ""},
                "wslenv_value": {"type": "string", "default": ""},
                "drop_mnt_interop": {"type": "boolean", "default": False},
                "convert_windows_to_mnt": {"type": "boolean", "default": False},
                "target_format": {
                    "type": "string",
                    "enum": ["posix_sh", "wslenv_spec", "kv_manifest", "json"],
                    "default": "posix_sh",
                },
                "use_backslashes_for_windows": {"type": "boolean", "default": False},
            },
        },
    },
]


def _has_win_drive(value: str) -> bool:
    normalized = value.replace(BS, "/")
    return bool(WIN_DRIVE_RE.match(normalized.strip()))


def _detect_os_style(raw: str | list[str], requested: str) -> str:
    if requested in ("posix", "windows"):
        return requested
    if isinstance(raw, list):
        sample = raw
        if any(_has_win_drive(item) or BS in item for item in sample):
            return "windows"
        return "posix"
    if SEMICOLON in raw:
        return "windows"
    if BS in raw or re.search(r"(?:^|[\s;])[A-Za-z]:/", raw):
        return "windows"
    return "posix"


def _split_path_entries(path_value: str | list[str], os_style: str) -> list[str]:
    if isinstance(path_value, list):
        return [str(item) for item in path_value]
    if not isinstance(path_value, str):
        raise ValueError("path_value must be a string or list of strings")
    if path_value == "":
        return []
    sep = SEMICOLON if os_style == "windows" else COLON
    return path_value.split(sep)


def _normalize_slashes(entry: str) -> str:
    return entry.replace(BS, "/")


def _to_mnt_path(entry: str) -> str | None:
    slash = _normalize_slashes(entry.strip().strip(QUOTE))
    match = WIN_DRIVE_RE.match(slash)
    if not match:
        return None
    drive = match.group(1).lower()
    rest = match.group(2) or ""
    rest = re.sub(r"/+", "/", rest)
    if len(rest) > 1 and rest.endswith("/"):
        rest = rest.rstrip("/")
    return f"/mnt/{drive}{rest}"


def _to_windows_path(entry: str, use_backslashes: bool = False) -> str | None:
    slash = _normalize_slashes(entry.strip().strip(QUOTE))
    match = MNT_DRIVE_RE.match(slash)
    if not match:
        return None
    drive = match.group(1).upper()
    rest = match.group(2) or "/"
    rest = re.sub(r"/+", "/", rest)
    if len(rest) > 1 and rest.endswith("/"):
        rest = rest.rstrip("/")
    converted = f"{drive}{COLON}{rest}"
    if use_backslashes:
        converted = converted.replace("/", BS)
    return converted


def _canonical_key(entry: str, os_style: str) -> str:
    cleaned = _normalize_slashes(entry.strip().strip(QUOTE))
    cleaned = re.sub(r"/+", "/", cleaned)
    if len(cleaned) > 1 and cleaned.endswith("/") and not re.fullmatch(r"[A-Za-z]:/", cleaned):
        cleaned = cleaned.rstrip("/")
    if WIN_DRIVE_RE.fullmatch(cleaned):
        cleaned = cleaned[0].lower() + cleaned[1:]
    if os_style == "windows":
        return cleaned.lower()
    return cleaned


def _format_clean_entry(entry: str, os_style: str, use_backslashes: bool = False) -> str:
    cleaned = _normalize_slashes(entry.strip().strip(QUOTE))
    cleaned = re.sub(r"/+", "/", cleaned)
    if len(cleaned) > 1 and cleaned.endswith("/") and not re.fullmatch(r"[A-Za-z]:/", cleaned):
        cleaned = cleaned.rstrip("/")
    if os_style == "windows" and use_backslashes:
        return cleaned.replace("/", BS)
    return cleaned


def _is_relative_entry(entry: str, os_style: str) -> bool:
    stripped = _normalize_slashes(entry.strip().strip(QUOTE))
    if not stripped:
        return False
    if stripped in (".", "..") or stripped.startswith("./") or stripped.startswith("../"):
        return True
    if os_style == "windows":
        return not bool(WIN_DRIVE_RE.match(stripped)) and not stripped.startswith("//")
    return not stripped.startswith("/")


def _is_mnt_interop_entry(entry: str) -> bool:
    stripped = _normalize_slashes(entry.strip().strip(QUOTE))
    return bool(MNT_DRIVE_RE.match(stripped))


def _deduct_score(findings: list[dict[str, Any]]) -> int:
    score = 100
    penalties = {"error": 18, "warning": 7, "info": 2}
    for item in findings:
        score -= penalties.get(item["severity"], 0)
    return max(0, score)


def _shell_single_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def audit_path(
    path_value: str | list[str],
    os_style: str = "auto",
    allow_mnt_interop: bool = False,
) -> dict[str, Any]:
    """Analyze a PATH string or list for hygiene, ordering, and interop issues."""
    style = _detect_os_style(path_value, os_style)
    raw_entries = _split_path_entries(path_value, style)
    findings: list[dict[str, Any]] = []
    seen: dict[str, int] = {}
    clean_entries: list[str] = []
    mnt_entries: list[str] = []
    duplicates: list[dict[str, Any]] = []

    for index, raw in enumerate(raw_entries):
        if raw == "" or raw.strip() == "":
            findings.append({
                "code": "EMPTY_ENTRY",
                "severity": "warning",
                "index": index,
                "entry": raw,
                "message": "Empty PATH segment can cause current-directory resolution.",
            })
            continue

        if raw != raw.strip():
            findings.append({
                "code": "SURROUNDING_WHITESPACE",
                "severity": "warning",
                "index": index,
                "entry": raw,
                "message": "Entry has leading or trailing whitespace.",
            })

        if QUOTE in raw:
            findings.append({
                "code": "QUOTED_ENTRY",
                "severity": "warning",
                "index": index,
                "entry": raw,
                "message": "Quoted PATH segments break naive parsers and subshells.",
            })

        norm_slash = _normalize_slashes(raw.strip().strip(QUOTE))
        if len(norm_slash) > 1 and norm_slash.endswith("/") and not re.fullmatch(r"[A-Za-z]:/", norm_slash):
            findings.append({
                "code": "TRAILING_SLASH",
                "severity": "info",
                "index": index,
                "entry": raw,
                "message": "Entry ends with a trailing separator.",
            })

        if _is_relative_entry(raw, style):
            findings.append({
                "code": "RELATIVE_ENTRY",
                "severity": "error",
                "index": index,
                "entry": raw,
                "message": "Relative PATH entry introduces directory-dependent shadowing.",
            })

        if style == "posix" and _is_mnt_interop_entry(raw):
            mnt_entries.append(norm_slash)
            if not allow_mnt_interop:
                findings.append({
                    "code": "MNT_INTEROP_ENTRY",
                    "severity": "warning",
                    "index": index,
                    "entry": raw,
                    "message": "Cross-OS /mnt entry in POSIX PATH slows lookup and risks shadowing.",
                })

        if style == "windows" and raw.strip().startswith("/"):
            findings.append({
                "code": "POSIX_ENTRY_IN_WINDOWS_PATH",
                "severity": "error",
                "index": index,
                "entry": raw,
                "message": "POSIX-rooted entry appears inside a Windows PATH.",
            })

        key = _canonical_key(raw, style)
        if key in seen:
            duplicates.append({
                "entry": norm_slash,
                "first_index": seen[key],
                "duplicate_index": index,
            })
            findings.append({
                "code": "DUPLICATE_ENTRY",
                "severity": "warning",
                "index": index,
                "entry": raw,
                "message": f"Duplicate of entry at index {seen[key]}.",
            })
            continue

        seen[key] = index
        clean_entries.append(_format_clean_entry(raw, style))

    sep = SEMICOLON if style == "windows" else COLON
    total_len = len(sep.join(raw_entries))
    warn_limit = WIN_PATH_WARN_LEN if style == "windows" else POSIX_PATH_WARN_LEN
    err_limit = WIN_PATH_ERR_LEN if style == "windows" else POSIX_PATH_ERR_LEN
    if total_len > err_limit:
        findings.append({
            "code": "PATH_TOO_LONG",
            "severity": "error",
            "index": -1,
            "entry": f"len={total_len}",
            "message": f"PATH length {total_len} exceeds error threshold {err_limit}.",
        })
    elif total_len > warn_limit:
        findings.append({
            "code": "PATH_LENGTH_WARNING",
            "severity": "warning",
            "index": -1,
            "entry": f"len={total_len}",
            "message": f"PATH length {total_len} exceeds warning threshold {warn_limit}.",
        })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "os_style": style,
        "total_entries": len(raw_entries),
        "unique_entries": len(clean_entries),
        "total_length": total_len,
        "duplicates": duplicates,
        "mnt_interop_entries": mnt_entries,
        "findings": findings,
        "severity_counts": severity_counts,
        "hygiene_score": _deduct_score(findings),
        "clean_entries": clean_entries,
        "clean_path": sep.join(clean_entries),
    }


def parse_wslenv(wslenv_value: str) -> dict[str, Any]:
    """Parse and validate a WSLENV string using /p, /l, /u, and /w flags."""
    if not isinstance(wslenv_value, str):
        raise ValueError("wslenv_value must be a string")

    raw_tokens = wslenv_value.split(COLON) if wslenv_value != "" else []
    parsed_entries: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    seen_names: dict[str, int] = {}
    normalized_parts: list[str] = []

    for index, token in enumerate(raw_tokens):
        if not token.strip():
            findings.append({
                "code": "EMPTY_WSLENV_TOKEN",
                "severity": "warning",
                "index": index,
                "token": token,
                "message": "Empty token inside WSLENV specification.",
            })
            continue

        parts = token.strip().split("/")
        var_name = parts[0]
        raw_flags = [flag for flag in parts[1:] if flag != ""]
        empty_flag_slots = sum(1 for flag in parts[1:] if flag == "")

        if not WSLENV_NAME_RE.match(var_name):
            findings.append({
                "code": "INVALID_VAR_NAME",
                "severity": "error",
                "index": index,
                "token": token,
                "message": f"Invalid environment variable name: {var_name!r}.",
            })
            continue

        if empty_flag_slots > 0:
            findings.append({
                "code": "EMPTY_FLAG_SLOT",
                "severity": "info",
                "index": index,
                "token": token,
                "message": f"Redundant slash in WSLENV entry for {var_name}.",
            })

        dedup_flags: list[str] = []
        invalid_flags: list[str] = []
        duplicate_flags: list[str] = []
        for flag in raw_flags:
            lower = flag.lower()
            if lower not in VALID_WSLENV_FLAGS:
                invalid_flags.append(flag)
                findings.append({
                    "code": "INVALID_FLAG",
                    "severity": "error",
                    "index": index,
                    "token": token,
                    "message": f"Unsupported WSLENV flag '/{flag}' on {var_name}.",
                })
                continue
            if lower in dedup_flags:
                duplicate_flags.append(lower)
                findings.append({
                    "code": "DUPLICATE_FLAG",
                    "severity": "info",
                    "index": index,
                    "token": token,
                    "message": f"Duplicate flag '/{lower}' on {var_name}.",
                })
                continue
            dedup_flags.append(lower)

        flag_set = set(dedup_flags)
        if {"p", "l"}.issubset(flag_set):
            findings.append({
                "code": "CONFLICTING_PATH_FLAGS",
                "severity": "error",
                "index": index,
                "token": token,
                "message": f"{var_name} combines '/p' (single path) and '/l' (path list).",
            })
        if {"u", "w"}.issubset(flag_set):
            findings.append({
                "code": "CONFLICTING_DIRECTION_FLAGS",
                "severity": "error",
                "index": index,
                "token": token,
                "message": f"{var_name} combines '/u' (Win->WSL) and '/w' (WSL->Win).",
            })

        if var_name.upper() in SENSITIVE_ENV_NAMES:
            findings.append({
                "code": "SENSITIVE_VARIABLE",
                "severity": "warning",
                "index": index,
                "token": token,
                "message": f"Sharing {var_name} via WSLENV can alter runtime loading behavior.",
            })

        direction = "bidirectional"
        if "u" in flag_set and "w" not in flag_set:
            direction = "win_to_wsl"
        elif "w" in flag_set and "u" not in flag_set:
            direction = "wsl_to_win"

        translation = "raw"
        if "p" in flag_set and "l" not in flag_set:
            translation = "single_path"
        elif "l" in flag_set and "p" not in flag_set:
            translation = "path_list"
        elif {"p", "l"}.issubset(flag_set):
            translation = "conflict"

        canonical_flags = [f for f in ("p", "l", "u", "w") if f in flag_set]
        norm_entry = var_name if not canonical_flags else f"{var_name}/" + "/".join(canonical_flags)

        if var_name in seen_names:
            findings.append({
                "code": "DUPLICATE_VARIABLE",
                "severity": "warning",
                "index": index,
                "token": token,
                "message": f"Variable {var_name} already declared at index {seen_names[var_name]}.",
            })
        else:
            seen_names[var_name] = index
            normalized_parts.append(norm_entry)

        parsed_entries.append({
            "name": var_name,
            "flags": canonical_flags,
            "invalid_flags": invalid_flags,
            "duplicate_flags": duplicate_flags,
            "direction": direction,
            "translation": translation,
            "flag_notes": [FLAG_DESCRIPTIONS[f] for f in canonical_flags],
            "normalized": norm_entry,
        })

    has_errors = any(item["severity"] == "error" for item in findings)
    return {
        "valid": not has_errors,
        "entry_count": len(parsed_entries),
        "entries": parsed_entries,
        "findings": findings,
        "normalized_wslenv": COLON.join(normalized_parts),
        "hygiene_score": _deduct_score(findings),
    }


def detect_shadowed_binaries(
    path_value: str | list[str],
    inventory: dict[str, list[str]],
    os_style: str = "auto",
    case_insensitive: bool = False,
) -> dict[str, Any]:
    """Detect executables resolved earlier in PATH that shadow later ones."""
    if not isinstance(inventory, dict):
        raise ValueError("inventory must be a mapping of directory to binary names")

    style = _detect_os_style(path_value, os_style)
    ci_mode = case_insensitive or style == "windows"
    raw_entries = _split_path_entries(path_value, style)

    norm_inventory: dict[str, list[str]] = {}
    for folder, binaries in inventory.items():
        if not isinstance(binaries, list):
            raise ValueError(f"inventory[{folder!r}] must be a list of binary names")
        key = _canonical_key(folder, style)
        norm_inventory[key] = [str(name) for name in binaries]

    seen_dirs: set[str] = set()
    hits_by_bin: dict[str, list[dict[str, Any]]] = {}

    for index, raw in enumerate(raw_entries):
        if not raw.strip():
            continue
        dir_key = _canonical_key(raw, style)
        if dir_key in seen_dirs:
            continue
        seen_dirs.add(dir_key)
        clean_dir = _format_clean_entry(raw, style)
        is_mnt = _is_mnt_interop_entry(clean_dir)
        for binary in norm_inventory.get(dir_key, []):
            bin_key = binary.lower() if ci_mode else binary
            hits_by_bin.setdefault(bin_key, []).append({
                "binary": binary,
                "directory": clean_dir,
                "path_index": index,
                "is_mnt_interop": is_mnt,
            })

    shadowed: list[dict[str, Any]] = []
    cross_os_shadows: list[dict[str, Any]] = []
    for bin_key in sorted(hits_by_bin):
        chain = hits_by_bin[bin_key]
        if len(chain) < 2:
            continue
        winner = chain[0]
        losers = chain[1:]
        is_cross_os = len({item["is_mnt_interop"] for item in chain}) > 1
        record = {
            "binary": winner["binary"],
            "winner": winner,
            "shadowed": losers,
            "cross_os": is_cross_os,
            "advice": (
                f"Reorder PATH or drop {winner['directory']} so the intended "
                f"{winner['binary']} resolves first."
                if is_cross_os
                else f"Remove redundant {winner['binary']} locations or pin full path."
            ),
        }
        shadowed.append(record)
        if is_cross_os:
            cross_os_shadows.append(record)

    return {
        "os_style": style,
        "case_insensitive": ci_mode,
        "tracked_binaries": len(hits_by_bin),
        "shadowed_count": len(shadowed),
        "cross_os_shadow_count": len(cross_os_shadows),
        "shadowed": shadowed,
    }


def generate_normalized_exports(
    posix_path: str = "",
    windows_path: str = "",
    wslenv_value: str = "",
    drop_mnt_interop: bool = False,
    convert_windows_to_mnt: bool = False,
    target_format: str = "posix_sh",
    use_backslashes_for_windows: bool = False,
) -> dict[str, Any]:
    """Generate clean, deduplicated PATH and WSLENV exports."""
    if target_format not in ("posix_sh", "wslenv_spec", "kv_manifest", "json"):
        raise ValueError(f"Unsupported target_format: {target_format}")

    posix_entries: list[str] = []
    seen_posix: set[str] = set()
    dropped_entries: list[dict[str, str]] = []

    for raw in _split_path_entries(posix_path, "posix"):
        if not raw.strip():
            continue
        if _is_relative_entry(raw, "posix"):
            dropped_entries.append({"entry": raw, "reason": "relative_entry"})
            continue
        if drop_mnt_interop and _is_mnt_interop_entry(raw):
            dropped_entries.append({"entry": raw, "reason": "mnt_interop_dropped"})
            continue
        clean = _format_clean_entry(raw, "posix")
        key = _canonical_key(clean, "posix")
        if key in seen_posix:
            dropped_entries.append({"entry": clean, "reason": "duplicate"})
            continue
        seen_posix.add(key)
        posix_entries.append(clean)

    win_entries: list[str] = []
    seen_win: set[str] = set()
    for raw in _split_path_entries(windows_path, "windows"):
        if not raw.strip():
            continue
        if _is_relative_entry(raw, "windows"):
            dropped_entries.append({"entry": raw, "reason": "relative_windows_entry"})
            continue
        if convert_windows_to_mnt:
            mnt = _to_mnt_path(raw)
            if mnt and not drop_mnt_interop:
                mkey = _canonical_key(mnt, "posix")
                if mkey not in seen_posix:
                    seen_posix.add(mkey)
                    posix_entries.append(mnt)
        clean_win = _format_clean_entry(raw, "windows", use_backslashes=use_backslashes_for_windows)
        wkey = _canonical_key(clean_win, "windows")
        if wkey in seen_win:
            dropped_entries.append({"entry": clean_win, "reason": "duplicate_windows"})
            continue
        seen_win.add(wkey)
        win_entries.append(clean_win)

    wslenv_result = parse_wslenv(wslenv_value)
    clean_wslenv = wslenv_result["normalized_wslenv"]
    clean_posix = COLON.join(posix_entries)
    clean_windows = SEMICOLON.join(win_entries)

    if target_format == "posix_sh":
        lines = []
        if clean_posix:
            lines.append(f"export PATH={_shell_single_quote(clean_posix)}")
        if clean_wslenv:
            lines.append(f"export WSLENV={_shell_single_quote(clean_wslenv)}")
        rendered = "\n".join(lines)
    elif target_format == "wslenv_spec":
        rendered = clean_wslenv
    elif target_format == "kv_manifest":
        lines = []
        if clean_posix:
            lines.append(f"PATH={clean_posix}")
        if clean_windows:
            lines.append(f"WINDOWS_PATH={clean_windows}")
        if clean_wslenv:
            lines.append(f"WSLENV={clean_wslenv}")
        rendered = "\n".join(lines)
    else:
        rendered = json.dumps(
            {
                "posix_path": posix_entries,
                "windows_path": win_entries,
                "wslenv": clean_wslenv,
            },
            indent=2,
            ensure_ascii=False,
        )

    return {
        "target_format": target_format,
        "posix_path": clean_posix,
        "windows_path": clean_windows,
        "wslenv": clean_wslenv,
        "wslenv_valid": wslenv_result["valid"],
        "dropped_entries": dropped_entries,
        "rendered": rendered,
        "converted_sample": _to_windows_path(posix_entries[0], use_backslashes_for_windows)
        if posix_entries
        else None,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation to the corresponding analyzer."""
    args = arguments or {}
    if name == "audit_path":
        return audit_path(
            path_value=args["path_value"],
            os_style=args.get("os_style", "auto"),
            allow_mnt_interop=bool(args.get("allow_mnt_interop", False)),
        )
    if name == "parse_wslenv":
        return parse_wslenv(wslenv_value=args["wslenv_value"])
    if name == "detect_shadowed_binaries":
        return detect_shadowed_binaries(
            path_value=args["path_value"],
            inventory=args["inventory"],
            os_style=args.get("os_style", "auto"),
            case_insensitive=bool(args.get("case_insensitive", False)),
        )
    if name == "generate_normalized_exports":
        return generate_normalized_exports(
            posix_path=args.get("posix_path", ""),
            windows_path=args.get("windows_path", ""),
            wslenv_value=args.get("wslenv_value", ""),
            drop_mnt_interop=bool(args.get("drop_mnt_interop", False)),
            convert_windows_to_mnt=bool(args.get("convert_windows_to_mnt", False)),
            target_format=args.get("target_format", "posix_sh"),
            use_backslashes_for_windows=bool(args.get("use_backslashes_for_windows", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Env & PATH Hygiene Doctor")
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
