"""Cross-OS File Mode & DrvFs Metadata Auditor plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-win-wsl-perm-qa"

OCTAL_RE = re.compile(r"^0?[0-7]{1,4}$")
SCRIPT_EXTS = (".sh", ".bash", ".zsh")
SENSITIVE_HINTS = ("key", "secret", "token", "cert", "pem", "cred")
CASE_MODES = ("off", "dir", "force")
SEVERITY_PENALTY = {"error": 22, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_effective_modes",
        "description": "Calculate effective octal and symbolic rwx permissions for files and directories from umask, fmask, and dmask.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "umask": {
                    "type": "string",
                    "description": "Octal umask string (default 022).",
                },
                "fmask": {
                    "type": "string",
                    "description": "Octal fmask string applied to files (default 133).",
                },
                "dmask": {
                    "type": "string",
                    "description": "Octal dmask string applied to directories (default 022).",
                },
            },
            "required": [],
        },
    },
    {
        "name": "audit_automount_options",
        "description": "Audit a WSL automount options string for missing metadata flag, permissive masks, duplicates, and case settings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "options": {
                    "type": "string",
                    "description": "Comma-separated WSL automount options (e.g. 'metadata,umask=22,fmask=133').",
                },
            },
            "required": ["options"],
        },
    },
    {
        "name": "audit_mode_manifest",
        "description": "Audit file and directory octal permission records for 0777, world-writable bits, sensitive configs, and missing exec bits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of records with path, mode (octal string/int), and optional type ('file'/'dir').",
                },
            },
            "required": ["entries"],
        },
    },
    {
        "name": "recommend_automount_snippet",
        "description": "Generate a hardened [automount] INI snippet enabling metadata and safe umask/fmask/dmask defaults.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "case_mode": {
                    "type": "string",
                    "enum": ["off", "dir", "force"],
                    "description": "DrvFs case-sensitivity mode (default dir).",
                },
                "umask": {
                    "type": "string",
                    "description": "Octal umask value (default 022).",
                },
                "fmask": {
                    "type": "string",
                    "description": "Octal fmask value (default 133).",
                },
                "dmask": {
                    "type": "string",
                    "description": "Octal dmask value (default 022).",
                },
            },
            "required": [],
        },
    },
]


def _parse_octal(raw: Any, label: str = "mode") -> int:
    if isinstance(raw, bool):
        raise ValueError(f"{label} must be an octal string or integer")
    if isinstance(raw, int):
        if raw < 0 or raw > 0o777:
            raise ValueError(f"{label} integer out of range: {raw}")
        return raw
    if isinstance(raw, str):
        text = raw.strip().lower()
        if text.startswith("0o"):
            text = text[2:]
        if not OCTAL_RE.match(text):
            raise ValueError(f"invalid octal {label}: {raw}")
        return int(text, 8) & 0o777
    raise ValueError(f"{label} must be an octal string or integer")


def _to_symbolic(mode: int) -> str:
    chars = []
    for shift in (6, 3, 0):
        triplet = (mode >> shift) & 0o7
        chars.append("r" if triplet & 4 else "-")
        chars.append("w" if triplet & 2 else "-")
        chars.append("x" if triplet & 1 else "-")
    return "".join(chars)


def compute_effective_modes(
    umask: str | int = "022",
    fmask: str | int = "133",
    dmask: str | int = "022",
) -> dict[str, Any]:
    """Compute effective file and directory modes given octal masks."""
    um = _parse_octal(umask, "umask")
    fm = _parse_octal(fmask, "fmask")
    dm = _parse_octal(dmask, "dmask")

    file_mode = 0o777 & ~(um | fm)
    dir_mode = 0o777 & ~(um | dm)
    return {
        "umask": f"{um:04o}",
        "fmask": f"{fm:04o}",
        "dmask": f"{dm:04o}",
        "effective_file_mode": f"{file_mode:04o}",
        "effective_file_symbolic": _to_symbolic(file_mode),
        "effective_dir_mode": f"{dir_mode:04o}",
        "effective_dir_symbolic": _to_symbolic(dir_mode),
        "file_world_writable": bool(file_mode & 0o002),
        "dir_world_writable": bool(dir_mode & 0o002),
    }


def audit_automount_options(options: str) -> dict[str, Any]:
    """Audit comma-separated WSL automount options string."""
    if not isinstance(options, str):
        raise ValueError("options must be a string")

    parsed: dict[str, str | bool] = {}
    findings: list[dict[str, str]] = []
    seen: set[str] = set()

    for raw_tok in options.split(","):
        tok = raw_tok.strip()
        if not tok:
            continue
        if "=" in tok:
            k, v = tok.split("=", 1)
            key, val = k.strip().lower(), v.strip().lower()
        else:
            key, val = tok.lower(), "true"
        if key in seen:
            findings.append(
                {
                    "code": "DUPLICATE_MOUNT_OPTION",
                    "severity": "warning",
                    "target": key,
                    "message": f"Option '{key}' appears multiple times in automount options.",
                }
            )
        seen.add(key)
        parsed[key] = True if val == "true" else val

    if not parsed.get("metadata"):
        findings.append(
            {
                "code": "METADATA_FLAG_MISSING",
                "severity": "warning",
                "target": "metadata",
                "message": "Enable 'metadata' so chmod/chown persist on DrvFs mounts.",
            }
        )
    modes = compute_effective_modes(
        umask=str(parsed.get("umask", "022")),
        fmask=str(parsed.get("fmask", "133")),
        dmask=str(parsed.get("dmask", "022")),
    )
    if modes["file_world_writable"]:
        findings.append(
            {
                "code": "WORLD_WRITABLE_FILE_MASK",
                "severity": "error",
                "target": "fmask",
                "message": f"Effective file mode {modes['effective_file_mode']} is world-writable.",
            }
        )
    if modes["dir_world_writable"]:
        findings.append(
            {
                "code": "WORLD_WRITABLE_DIR_MASK",
                "severity": "error",
                "target": "dmask",
                "message": f"Effective dir mode {modes['effective_dir_mode']} is world-writable.",
            }
        )
    if parsed.get("case") == "force":
        findings.append(
            {
                "code": "CASE_FORCE_CAUTION",
                "severity": "info",
                "target": "case",
                "message": "case=force requires Windows folder metadata support; 'dir' is safer for mixed repos.",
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
        "options": parsed,
        "effective_modes": modes,
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def audit_mode_manifest(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit file and directory octal mode records for security and interoperability."""
    if not isinstance(entries, list) or not entries:
        raise ValueError("entries must be a non-empty list of objects")

    findings: list[dict[str, str]] = []
    for idx, raw in enumerate(entries):
        if not isinstance(raw, dict):
            raise ValueError(f"entry at index {idx} must be an object")
        path = str(raw.get("path", "")).strip()
        if not path:
            raise ValueError(f"entry at index {idx} missing non-empty path")
        kind = str(raw.get("type", "dir" if path.endswith("/") else "file")).lower()
        mode = _parse_octal(raw.get("mode", "0644"), f"entry[{path}].mode")
        low = path.lower()

        if mode == 0o777:
            findings.append(
                {
                    "code": "MODE_0777",
                    "severity": "error",
                    "target": path,
                    "message": f"'{path}' has overly permissive mode 0777.",
                }
            )
        elif mode & 0o002:
            findings.append(
                {
                    "code": "WORLD_WRITABLE_MODE",
                    "severity": "warning",
                    "target": path,
                    "message": f"'{path}' is world-writable ({mode:04o}).",
                }
            )
        if kind == "file" and any(h in low for h in SENSITIVE_HINTS) and (mode & 0o077):
            findings.append(
                {
                    "code": "SENSITIVE_FILE_OPEN_MODE",
                    "severity": "error",
                    "target": path,
                    "message": f"Sensitive file '{path}' ({mode:04o}) exposes group/other permissions; use 0600.",
                }
            )
        if kind == "file" and low.endswith(SCRIPT_EXTS) and not (mode & 0o100):
            findings.append(
                {
                    "code": "SCRIPT_MISSING_EXEC_BIT",
                    "severity": "warning",
                    "target": path,
                    "message": f"Shell script '{path}' ({mode:04o}) is missing owner execute bit.",
                }
            )
        if kind == "dir" and not (mode & 0o100):
            findings.append(
                {
                    "code": "DIR_NOT_TRAVERSABLE",
                    "severity": "error",
                    "target": path,
                    "message": f"Directory '{path}' ({mode:04o}) is missing owner execute/traverse bit.",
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
        "entry_count": len(entries),
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def recommend_automount_snippet(
    case_mode: str = "dir",
    umask: str = "022",
    fmask: str = "133",
    dmask: str = "022",
) -> dict[str, Any]:
    """Generate a hardened [automount] INI snippet with metadata enabled."""
    cm = case_mode.strip().lower() if isinstance(case_mode, str) else ""
    if cm not in CASE_MODES:
        raise ValueError(f"case_mode must be one of {CASE_MODES}")
    modes = compute_effective_modes(umask=umask, fmask=fmask, dmask=dmask)
    opts = f"metadata,umask={int(modes['umask'], 8):03o},fmask={int(modes['fmask'], 8):03o},dmask={int(modes['dmask'], 8):03o},case={cm}"
    snippet = f"[automount]\nenabled = true\noptions = \"{opts}\"\n"
    audit = audit_automount_options(opts)
    return {
        "options": opts,
        "effective_modes": modes,
        "audit_status": audit["status"],
        "audit_score": audit["score"],
        "snippet": snippet,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "compute_effective_modes":
        return compute_effective_modes(
            umask=args.get("umask", "022"),
            fmask=args.get("fmask", "133"),
            dmask=args.get("dmask", "022"),
        )
    if name == "audit_automount_options":
        return audit_automount_options(options=args["options"])
    if name == "audit_mode_manifest":
        return audit_mode_manifest(entries=args["entries"])
    if name == "recommend_automount_snippet":
        return recommend_automount_snippet(
            case_mode=args.get("case_mode", "dir"),
            umask=args.get("umask", "022"),
            fmask=args.get("fmask", "133"),
            dmask=args.get("dmask", "022"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS File Mode & DrvFs Metadata Auditor CLI")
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
