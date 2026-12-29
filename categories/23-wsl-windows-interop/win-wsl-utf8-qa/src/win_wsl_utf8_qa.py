"""Cross-OS Encoding, UTF-8 & Locale Auditor plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-win-wsl-utf8-qa"

UTF8_LOCALE_RE = re.compile(r"utf[-_]?8", re.IGNORECASE)
NON_HEX_RE = re.compile(r"[\s:_-]+")
BOM_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\x00\x00\xfe\xff", "utf-32-be"),
    (b"\xff\xfe\x00\x00", "utf-32-le"),
    (b"\xef\xbb\xbf", "utf-8-bom"),
    (b"\xfe\xff", "utf-16-be"),
    (b"\xff\xfe", "utf-16-le"),
)
LEGACY_ENCODINGS = frozenset({"cp1252", "cp936", "gbk", "gb2312", "big5", "latin-1", "latin1", "iso-8859-1", "shift_jis", "ansi"})
POSIX_SCRIPT_EXTS = (".sh", ".bash", ".zsh", ".py", ".yaml", ".yml", ".json", ".toml", ".md")
RUNTIMES = ("wsl", "windows")
SEVERITY_PENALTY = {"error": 22, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_locale_env",
        "description": "Audit LANG, LC_ALL, LC_CTYPE, PYTHONUTF8, and PYTHONIOENCODING for UTF-8 parity across Windows and WSL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "env": {
                    "type": "object",
                    "description": "Mapping of locale/encoding env variable names to values.",
                },
                "runtime_os": {
                    "type": "string",
                    "enum": ["wsl", "windows"],
                    "description": "Runtime platform (default wsl).",
                },
            },
            "required": ["env"],
        },
    },
    {
        "name": "inspect_byte_sample",
        "description": "Inspect a hex-encoded byte sample for BOM headers, NUL bytes, and UTF-8 validity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hex_bytes": {
                    "type": "string",
                    "description": "Hexadecimal byte string (spaces/colons allowed).",
                },
                "filename": {
                    "type": "string",
                    "description": "Optional filename context for BOM severity checks.",
                },
            },
            "required": ["hex_bytes"],
        },
    },
    {
        "name": "audit_encoding_manifest",
        "description": "Audit a multi-file encoding manifest for legacy encodings, BOM hazards, and invalid UTF-8 byte samples.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "object",
                    "description": "Mapping of filename to object with optional encoding, bom boolean, and hex_bytes.",
                },
            },
            "required": ["files"],
        },
    },
    {
        "name": "recommend_utf8_env",
        "description": "Emit recommended UTF-8 locale and Python encoding exports for wsl or windows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "runtime_os": {
                    "type": "string",
                    "enum": ["wsl", "windows"],
                    "description": "Target runtime platform (default wsl).",
                },
            },
            "required": [],
        },
    },
]


def _detect_bom(data: bytes) -> str | None:
    for sig, label in BOM_SIGNATURES:
        if data.startswith(sig):
            return label
    return None


def inspect_byte_sample(
    hex_bytes: str,
    filename: str | None = None,
) -> dict[str, Any]:
    """Decode hex_bytes and inspect BOM headers, NUL bytes, and UTF-8 validity."""
    if not isinstance(hex_bytes, str):
        raise ValueError("hex_bytes must be a string")
    cleaned = NON_HEX_RE.sub("", hex_bytes.strip())
    if not cleaned:
        return {
            "byte_count": 0,
            "bom": None,
            "valid_utf8": True,
            "ascii_only": True,
            "has_nul": False,
            "status": "pass",
            "findings": [],
        }
    if len(cleaned) % 2 != 0:
        raise ValueError("hex_bytes must contain an even number of hex digits")
    try:
        data = bytes.fromhex(cleaned)
    except ValueError as err:
        raise ValueError(f"invalid hexadecimal byte sample: {err}") from err

    bom = _detect_bom(data)
    has_nul = b"\x00" in data
    ascii_only = all(b < 128 for b in data)
    utf8_error: str | None = None
    try:
        data.decode("utf-8")
        valid_utf8 = True
    except UnicodeDecodeError as err:
        valid_utf8 = False
        utf8_error = str(err.reason)

    findings: list[dict[str, str]] = []
    if bom in {"utf-16-le", "utf-16-be", "utf-32-le", "utf-32-be"}:
        findings.append(
            {
                "code": "WIDE_UNICODE_BOM",
                "severity": "error",
                "message": f"Detected {bom} BOM; cross-OS source/config files should be UTF-8 without BOM.",
            }
        )
    elif bom == "utf-8-bom":
        is_ps1 = bool(filename and filename.lower().endswith(".ps1"))
        is_posix_src = bool(filename and filename.lower().endswith(POSIX_SCRIPT_EXTS))
        if is_posix_src:
            findings.append(
                {
                    "code": "UTF8_BOM_ON_CROSS_OS_FILE",
                    "severity": "warning",
                    "message": f"UTF-8 BOM detected on '{filename}'; strip BOM for POSIX/WSL compatibility.",
                }
            )
        elif not is_ps1:
            findings.append(
                {
                    "code": "UTF8_BOM_PRESENT",
                    "severity": "info",
                    "message": "Leading UTF-8 BOM marker detected.",
                }
            )
    if not valid_utf8:
        findings.append(
            {
                "code": "INVALID_UTF8_SEQUENCE",
                "severity": "error",
                "message": f"Byte sample is not valid UTF-8 ({utf8_error}).",
            }
        )
    if has_nul and bom not in {"utf-16-le", "utf-16-be", "utf-32-le", "utf-32-be"}:
        findings.append(
            {
                "code": "NUL_BYTE_IN_TEXT",
                "severity": "warning",
                "message": "Embedded NUL byte found; file may be binary or misencoded.",
            }
        )

    errors = sum(1 for f in findings if f["severity"] == "error")
    return {
        "filename": filename,
        "byte_count": len(data),
        "bom": bom,
        "valid_utf8": valid_utf8,
        "ascii_only": ascii_only,
        "has_nul": has_nul,
        "status": "pass" if errors == 0 else "fail",
        "findings": findings,
    }


def audit_locale_env(
    env: dict[str, str],
    runtime_os: str = "wsl",
) -> dict[str, Any]:
    """Audit locale and Python encoding environment variables for UTF-8 parity."""
    if not isinstance(env, dict):
        raise ValueError("env must be a JSON object")
    rt = runtime_os.strip().lower() if isinstance(runtime_os, str) else ""
    if rt not in RUNTIMES:
        raise ValueError(f"runtime_os must be one of {RUNTIMES}")

    norm_env = {str(k).upper(): str(v).strip() for k, v in env.items()}
    findings: list[dict[str, str]] = []

    if rt == "wsl":
        lang = norm_env.get("LANG", "")
        lc_all = norm_env.get("LC_ALL", "")
        lc_ctype = norm_env.get("LC_CTYPE", "")
        effective = lc_all or lc_ctype or lang
        if not effective:
            findings.append(
                {
                    "code": "MISSING_UTF8_LOCALE",
                    "severity": "warning",
                    "key": "LANG",
                    "message": "Neither LANG, LC_CTYPE, nor LC_ALL is set; default may fall back to ASCII/C.",
                }
            )
        elif not UTF8_LOCALE_RE.search(effective):
            findings.append(
                {
                    "code": "NON_UTF8_LOCALE",
                    "severity": "error",
                    "key": "LC_ALL" if lc_all else ("LC_CTYPE" if lc_ctype else "LANG"),
                    "message": f"Effective locale '{effective}' is not UTF-8 (prefer C.UTF-8 or en_US.UTF-8).",
                }
            )
        if lc_all and lang and lc_all != lang:
            findings.append(
                {
                    "code": "LOCALE_OVERRIDE_DRIFT",
                    "severity": "info",
                    "key": "LC_ALL",
                    "message": f"LC_ALL='{lc_all}' overrides LANG='{lang}'.",
                }
            )
    else:
        py_utf8 = norm_env.get("PYTHONUTF8", "")
        if py_utf8 != "1":
            findings.append(
                {
                    "code": "PYTHONUTF8_NOT_ENABLED",
                    "severity": "warning",
                    "key": "PYTHONUTF8",
                    "message": "Set PYTHONUTF8=1 on Windows so text I/O defaults to UTF-8 like WSL.",
                }
            )

    py_io = norm_env.get("PYTHONIOENCODING", "")
    if py_io and not UTF8_LOCALE_RE.search(py_io):
        findings.append(
            {
                "code": "NON_UTF8_PYTHONIOENCODING",
                "severity": "error",
                "key": "PYTHONIOENCODING",
                "message": f"PYTHONIOENCODING='{py_io}' is not UTF-8.",
            }
        )
    if norm_env.get("PYTHONUTF8") == "0":
        findings.append(
            {
                "code": "PYTHONUTF8_DISABLED",
                "severity": "warning",
                "key": "PYTHONUTF8",
                "message": "PYTHONUTF8=0 explicitly disables UTF-8 mode.",
            }
        )

    counts = {"error": 0, "warning": 0, "info": 0}
    score = 100
    for item in findings:
        sev = item["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        score -= SEVERITY_PENALTY.get(sev, 0)
    score = max(0, score)

    return {
        "runtime_os": rt,
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def audit_encoding_manifest(files: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Audit a mapping of filename to declared encoding/BOM/byte sample metadata."""
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object")

    findings: list[dict[str, str]] = []
    for fname in sorted(files):
        meta = files[fname]
        if not isinstance(meta, dict):
            raise ValueError(f"metadata for '{fname}' must be an object")
        enc = str(meta.get("encoding", "")).strip().lower()
        bom_flag = meta.get("bom")
        if enc in LEGACY_ENCODINGS:
            findings.append(
                {
                    "code": "LEGACY_ENCODING",
                    "severity": "warning",
                    "file": fname,
                    "message": f"File '{fname}' uses legacy encoding '{enc}'; convert to UTF-8.",
                }
            )
        elif enc in {"utf-8-sig", "utf8-bom"} or bom_flag is True:
            if not fname.lower().endswith(".ps1"):
                findings.append(
                    {
                        "code": "UTF8_BOM_DECLARED",
                        "severity": "warning",
                        "file": fname,
                        "message": f"File '{fname}' declares a UTF-8 BOM; prefer UTF-8 without BOM.",
                    }
                )
        elif enc in {"utf-16", "utf-16-le", "utf-16-be", "utf-32"}:
            findings.append(
                {
                    "code": "WIDE_ENCODING_DECLARED",
                    "severity": "error",
                    "file": fname,
                    "message": f"File '{fname}' uses wide encoding '{enc}' incompatible with POSIX tools.",
                }
            )
        if isinstance(meta.get("hex_bytes"), str):
            sample = inspect_byte_sample(meta["hex_bytes"], filename=fname)
            for item in sample["findings"]:
                findings.append(
                    {
                        "code": item["code"],
                        "severity": item["severity"],
                        "file": fname,
                        "message": item["message"],
                    }
                )

    errors = sum(1 for f in findings if f["severity"] == "error")
    return {
        "file_count": len(files),
        "error_count": errors,
        "status": "pass" if errors == 0 else "fail",
        "findings": findings,
    }


def recommend_utf8_env(runtime_os: str = "wsl") -> dict[str, Any]:
    """Return recommended UTF-8 locale/encoding exports for the target runtime."""
    rt = runtime_os.strip().lower() if isinstance(runtime_os, str) else ""
    if rt not in RUNTIMES:
        raise ValueError(f"runtime_os must be one of {RUNTIMES}")
    if rt == "wsl":
        vars_map = {
            "LANG": "C.UTF-8",
            "LC_CTYPE": "C.UTF-8",
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
        }
        snippet = "\n".join(f"export {k}='{v}'" for k, v in vars_map.items()) + "\n"
    else:
        vars_map = {
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
        }
        snippet = json.dumps(vars_map, indent=2) + "\n"
    return {"runtime_os": rt, "vars": vars_map, "snippet": snippet}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_locale_env":
        return audit_locale_env(env=args["env"], runtime_os=args.get("runtime_os", "wsl"))
    if name == "inspect_byte_sample":
        return inspect_byte_sample(hex_bytes=args["hex_bytes"], filename=args.get("filename"))
    if name == "audit_encoding_manifest":
        return audit_encoding_manifest(files=args["files"])
    if name == "recommend_utf8_env":
        return recommend_utf8_env(runtime_os=args.get("runtime_os", "wsl"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Encoding, UTF-8 & Locale Auditor CLI")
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
