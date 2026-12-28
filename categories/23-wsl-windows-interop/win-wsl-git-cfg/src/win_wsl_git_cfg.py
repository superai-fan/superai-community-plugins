"""Cross-OS Git Config Portability Auditor plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-win-wsl-git-cfg"

SECTION_RE = re.compile(r"^\s*\[\s*([A-Za-z0-9_.-]+)(?:\s+\"([^\"]+)\")?\s*\]\s*$")
KV_RE = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*=\s*(.*?)\s*$")
PROFILES = ("windows", "wsl_ext4", "wsl_drvfs")
SEVERITY_PENALTY = {"error": 20, "warning": 8, "info": 2}
CONFLICT_KEYS = (
    "core.autocrlf",
    "core.eol",
    "core.safecrlf",
    "core.filemode",
    "core.symlinks",
    "core.ignorecase",
    "core.quotepath",
)


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_gitconfig_snapshot",
        "description": "Audit a declarative INI gitconfig snapshot for Windows, wsl_ext4, or wsl_drvfs portability and performance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ini_text": {
                    "type": "string",
                    "description": "Raw INI gitconfig snapshot text.",
                },
                "profile": {
                    "type": "string",
                    "enum": ["windows", "wsl_ext4", "wsl_drvfs"],
                    "description": "Runtime filesystem profile (default wsl_ext4).",
                },
            },
            "required": ["ini_text"],
        },
    },
    {
        "name": "compare_win_wsl_gitconfigs",
        "description": "Compare paired Windows and WSL gitconfig snapshots for cross-OS conflicts in line endings, filemode, symlinks, and casing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "win_ini": {
                    "type": "string",
                    "description": "Windows gitconfig INI snapshot.",
                },
                "wsl_ini": {
                    "type": "string",
                    "description": "WSL gitconfig INI snapshot.",
                },
            },
            "required": ["win_ini", "wsl_ini"],
        },
    },
    {
        "name": "generate_recommended_gitconfig",
        "description": "Emit a minimal recommended INI gitconfig snippet for windows, wsl_ext4, or wsl_drvfs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {
                    "type": "string",
                    "enum": ["windows", "wsl_ext4", "wsl_drvfs"],
                    "description": "Target runtime profile (default wsl_ext4).",
                },
                "enable_unicode_paths": {
                    "type": "boolean",
                    "description": "Disable core.quotepath for readable UTF-8 filenames (default true).",
                },
            },
            "required": [],
        },
    },
    {
        "name": "parse_gitconfig_ini",
        "description": "Parse raw INI gitconfig text into normalized lowercase section.key pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ini_text": {
                    "type": "string",
                    "description": "Raw INI gitconfig text.",
                },
            },
            "required": ["ini_text"],
        },
    },
]


def _strip_inline_comment(value: str) -> str:
    in_quote = False
    out: list[str] = []
    for ch in value:
        if ch == '"':
            in_quote = not in_quote
            out.append(ch)
        elif ch in {"#", ";"} and not in_quote:
            break
        else:
            out.append(ch)
    return "".join(out).strip().strip('"')


def _norm_bool(val: str | None) -> bool | None:
    if val is None:
        return None
    low = val.strip().lower()
    if low in {"true", "yes", "on", "1"}:
        return True
    if low in {"false", "no", "off", "0"}:
        return False
    return None


def parse_gitconfig_ini(ini_text: str) -> dict[str, Any]:
    """Parse gitconfig INI text into normalized section.key mapping."""
    if not isinstance(ini_text, str):
        raise ValueError("ini_text must be a string")

    current_section = ""
    entries: dict[str, str] = {}
    duplicates: list[str] = []
    unknown_lines: list[int] = []

    for lineno, raw in enumerate(ini_text.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith(("#", ";")):
            continue
        sec_m = SECTION_RE.match(raw)
        if sec_m:
            base = sec_m.group(1).lower()
            sub = sec_m.group(2)
            current_section = f"{base}.{sub}" if sub else base
            continue
        kv_m = KV_RE.match(raw)
        if kv_m and current_section:
            full_key = f"{current_section}.{kv_m.group(1).lower()}"
            val = _strip_inline_comment(kv_m.group(2))
            if full_key in entries:
                duplicates.append(full_key)
            entries[full_key] = val
            continue
        unknown_lines.append(lineno)

    return {
        "entry_count": len(entries),
        "entries": entries,
        "duplicates": sorted(set(duplicates)),
        "unknown_lines": unknown_lines,
    }


def _add_finding(
    findings: list[dict[str, str]],
    code: str,
    severity: str,
    key: str,
    message: str,
) -> None:
    findings.append({"code": code, "severity": severity, "key": key, "message": message})


def audit_gitconfig_snapshot(ini_text: str, profile: str = "wsl_ext4") -> dict[str, Any]:
    """Audit a single gitconfig snapshot against profile-specific best practices."""
    prof = profile.strip().lower() if isinstance(profile, str) else ""
    if prof not in PROFILES:
        raise ValueError(f"profile must be one of {PROFILES}")

    parsed = parse_gitconfig_ini(ini_text)
    cfg = parsed["entries"]
    findings: list[dict[str, str]] = []

    for dup in parsed["duplicates"]:
        _add_finding(findings, "DUPLICATE_CONFIG_KEY", "info", dup, f"Key '{dup}' appears multiple times.")
    if parsed["unknown_lines"]:
        _add_finding(
            findings,
            "UNPARSED_INI_LINES",
            "warning",
            "ini",
            f"Unparsed lines at {parsed['unknown_lines']}.",
        )

    autocrlf = cfg.get("core.autocrlf", "").lower()
    if prof == "windows":
        if autocrlf == "true":
            _add_finding(
                findings,
                "AUTOCRLF_TRUE_ON_SHARED_REPO",
                "warning",
                "core.autocrlf",
                "core.autocrlf=true can corrupt LF shell scripts shared with WSL; prefer 'input' or 'false' with .gitattributes.",
            )
        if _norm_bool(cfg.get("core.longpaths")) is not True:
            _add_finding(
                findings,
                "LONGPATHS_DISABLED",
                "warning",
                "core.longpaths",
                "Enable core.longpaths=true on Windows to avoid 260-char path failures.",
            )
        if _norm_bool(cfg.get("core.fscache")) is not True:
            _add_finding(
                findings,
                "FSCACHE_DISABLED",
                "info",
                "core.fscache",
                "Consider core.fscache=true on Windows for faster status/diff scans.",
            )
    elif prof == "wsl_drvfs":
        if _norm_bool(cfg.get("core.filemode")) is not False:
            _add_finding(
                findings,
                "FILEMODE_TRUE_ON_DRVFS",
                "error",
                "core.filemode",
                "core.filemode should be false on /mnt DrvFs repos to prevent phantom 0777 diffs.",
            )
        if _norm_bool(cfg.get("core.untrackedcache")) is not True:
            _add_finding(
                findings,
                "UNTRACKED_CACHE_OFF",
                "warning",
                "core.untrackedcache",
                "Enable core.untrackedCache=true to speed up status checks on DrvFs.",
            )
        if _norm_bool(cfg.get("feature.manyfiles")) is not True:
            _add_finding(
                findings,
                "MANYFILES_HINT",
                "info",
                "feature.manyFiles",
                "Consider feature.manyFiles=true for large cross-OS repositories.",
            )
    else:
        if autocrlf == "true":
            _add_finding(
                findings,
                "AUTOCRLF_TRUE_ON_WSL",
                "error",
                "core.autocrlf",
                "core.autocrlf=true on WSL ext4 introduces CRLF into Linux checkouts; use 'input'.",
            )
        if _norm_bool(cfg.get("core.filemode")) is False:
            _add_finding(
                findings,
                "FILEMODE_FALSE_ON_EXT4",
                "info",
                "core.filemode",
                "core.filemode=false hides executable bit changes on native ext4 repos.",
            )

    if cfg.get("core.eol", "").lower() == "crlf":
        _add_finding(
            findings,
            "CORE_EOL_CRLF",
            "warning",
            "core.eol",
            "core.eol=crlf breaks shebang scripts executed in WSL.",
        )
    if _norm_bool(cfg.get("core.quotepath")) is not False:
        _add_finding(
            findings,
            "QUOTEPATH_ESCAPES_UNICODE",
            "info",
            "core.quotepath",
            "Set core.quotepath=false to display CJK/UTF-8 filenames cleanly.",
        )
    if _norm_bool(cfg.get("core.symlinks")) is False and prof != "windows":
        _add_finding(
            findings,
            "SYMLINKS_DISABLED_ON_LINUX",
            "warning",
            "core.symlinks",
            "core.symlinks=false on WSL checks out symlinks as plain text stubs.",
        )
    if _norm_bool(cfg.get("core.ignorecase")) is True and prof == "wsl_ext4":
        _add_finding(
            findings,
            "IGNORECASE_ON_EXT4",
            "warning",
            "core.ignorecase",
            "core.ignorecase=true on case-sensitive ext4 can mask duplicate-case renames.",
        )
    if cfg.get("core.fsmonitor", "").lower() == "true" and prof == "wsl_drvfs":
        _add_finding(
            findings,
            "FSMONITOR_ON_DRVFS",
            "warning",
            "core.fsmonitor",
            "core.fsmonitor=true may be unreliable across the WSL DrvFs boundary.",
        )

    counts = {"error": 0, "warning": 0, "info": 0}
    score = 100
    for item in findings:
        sev = item["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        score -= SEVERITY_PENALTY.get(sev, 0)
    score = max(0, score)

    return {
        "profile": prof,
        "entry_count": parsed["entry_count"],
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def compare_win_wsl_gitconfigs(win_ini: str, wsl_ini: str) -> dict[str, Any]:
    """Compare paired Windows and WSL gitconfig snapshots for harmony conflicts."""
    win_cfg = parse_gitconfig_ini(win_ini)["entries"]
    wsl_cfg = parse_gitconfig_ini(wsl_ini)["entries"]
    conflicts: list[dict[str, str]] = []
    aligned: list[str] = []

    for key in CONFLICT_KEYS:
        wv = win_cfg.get(key)
        lv = wsl_cfg.get(key)
        if wv is None and lv is None:
            continue
        if (wv or "").lower() == (lv or "").lower():
            aligned.append(key)
            continue
        sev = "error" if key in {"core.autocrlf", "core.eol", "core.symlinks"} else "warning"
        if key == "core.autocrlf" and (wv or "").lower() == "false" and (lv or "").lower() == "input":
            sev = "info"
        conflicts.append(
            {
                "key": key,
                "severity": sev,
                "windows_value": wv if wv is not None else "<unset>",
                "wsl_value": lv if lv is not None else "<unset>",
                "note": f"Windows '{wv}' vs WSL '{lv}' may cause dirty diffs or broken modes.",
            }
        )

    errors = sum(1 for c in conflicts if c["severity"] == "error")
    return {
        "aligned_keys": aligned,
        "conflict_count": len(conflicts),
        "error_count": errors,
        "status": "pass" if errors == 0 else "fail",
        "conflicts": conflicts,
    }


def generate_recommended_gitconfig(
    profile: str = "wsl_ext4",
    enable_unicode_paths: bool = True,
) -> dict[str, Any]:
    """Generate a minimal recommended INI gitconfig snippet for the given profile."""
    prof = profile.strip().lower() if isinstance(profile, str) else ""
    if prof not in PROFILES:
        raise ValueError(f"profile must be one of {PROFILES}")

    core_lines = ["[core]"]
    extra_sections: list[str] = []
    if prof == "windows":
        core_lines.extend(
            [
                "    autocrlf = input",
                "    eol = lf",
                "    longpaths = true",
                "    fscache = true",
                "    symlinks = true",
                "    filemode = false",
            ]
        )
    elif prof == "wsl_drvfs":
        core_lines.extend(
            [
                "    autocrlf = input",
                "    eol = lf",
                "    filemode = false",
                "    symlinks = true",
                "    untrackedCache = true",
            ]
        )
        extra_sections.extend(["", "[feature]", "    manyFiles = true"])
    else:
        core_lines.extend(
            [
                "    autocrlf = input",
                "    eol = lf",
                "    filemode = true",
                "    symlinks = true",
                "    ignorecase = false",
                "    untrackedCache = true",
            ]
        )
    if enable_unicode_paths:
        core_lines.append("    quotepath = false")

    ini_text = "\n".join(core_lines + extra_sections) + "\n"
    audit = audit_gitconfig_snapshot(ini_text, profile=prof)
    return {
        "profile": prof,
        "ini_text": ini_text,
        "audit_score": audit["score"],
        "audit_status": audit["status"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_gitconfig_snapshot":
        return audit_gitconfig_snapshot(
            ini_text=args["ini_text"],
            profile=args.get("profile", "wsl_ext4"),
        )
    if name == "compare_win_wsl_gitconfigs":
        return compare_win_wsl_gitconfigs(
            win_ini=args["win_ini"],
            wsl_ini=args["wsl_ini"],
        )
    if name == "generate_recommended_gitconfig":
        return generate_recommended_gitconfig(
            profile=args.get("profile", "wsl_ext4"),
            enable_unicode_paths=bool(args.get("enable_unicode_paths", True)),
        )
    if name == "parse_gitconfig_ini":
        return parse_gitconfig_ini(ini_text=args["ini_text"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Git Config Portability Auditor CLI")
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
