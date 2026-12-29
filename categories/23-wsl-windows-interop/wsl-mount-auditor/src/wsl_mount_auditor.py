#!/usr/bin/env python3
"""Cross-OS Mount & DrvFs Policy Auditor (pure Python 3.12 stdlib).

Offline auditor for WSL DrvFs mount options, fstab entries, effective POSIX
permission masks, and clean wsl.conf / fstab template generation.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-mount-auditor"

BS = chr(92)
OCTAL_MASK_RE = re.compile(r"^[0-7]{3,4}$")
VALID_CASE_MODES = frozenset({"off", "dir", "force"})
KNOWN_DRVFS_KEYS = frozenset({
    "metadata",
    "uid",
    "gid",
    "umask",
    "fmask",
    "dmask",
    "case",
    "noatime",
    "relatime",
    "atime",
    "ro",
    "rw",
    "noexec",
    "exec",
    "nosuid",
    "nodev",
    "noauto",
    "defaults",
    "nofail",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_mount_options",
        "description": (
            "Audit DrvFs mount options (metadata, umask, fmask, dmask, uid/gid, "
            "case=off|dir|force, noatime) for permission and performance issues."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "options": {
                    "oneOf": [{"type": "string"}, {"type": "object"}],
                },
            },
            "required": ["options"],
        },
    },
    {
        "name": "parse_fstab_text",
        "description": (
            "Parse multi-line fstab content, checking field syntax, duplicate "
            "mount points, fstypes, and embedded DrvFs option hygiene."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "simulate_effective_perms",
        "description": (
            "Compute resulting POSIX file and directory permissions after applying "
            "umask, fmask, and dmask octal masks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "umask": {"type": "string", "default": "022"},
                "fmask": {"type": "string"},
                "dmask": {"type": "string"},
            },
        },
    },
    {
        "name": "render_mount_templates",
        "description": (
            "Render clean [automount] wsl.conf and fstab templates using "
            "forward-slash Windows drive specs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mounts": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "root_prefix": {"type": "string", "default": "/mnt/"},
                "default_options": {"type": "string", "default": "metadata,umask=022,fmask=133,noatime"},
            },
            "required": ["mounts"],
        },
    },
]


def _parse_option_map(options: str | dict[str, Any]) -> tuple[dict[str, str | bool], list[str]]:
    parsed: dict[str, str | bool] = {}
    duplicates: list[str] = []
    if isinstance(options, dict):
        for k, v in options.items():
            key = str(k).strip().lower()
            if isinstance(v, bool):
                parsed[key] = v
            else:
                parsed[key] = str(v).strip()
        return parsed, duplicates
    if not isinstance(options, str):
        raise ValueError("options must be a string or dict")
    for raw in options.split(","):
        token = raw.strip()
        if not token:
            continue
        if "=" in token:
            key, val = token.split("=", 1)
            k = key.strip().lower()
            if k in parsed:
                duplicates.append(k)
            parsed[k] = val.strip()
        else:
            k = token.lower()
            if k in parsed:
                duplicates.append(k)
            parsed[k] = True
    return parsed, duplicates


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_mount_options(options: str | dict[str, Any]) -> dict[str, Any]:
    """Validate DrvFs mount options for permissions, casing, and latency flags."""
    opt_map, duplicates = _parse_option_map(options)
    findings: list[dict[str, Any]] = []

    for dup in duplicates:
        findings.append({
            "code": "DUPLICATE_OPTION",
            "severity": "warning",
            "option": dup,
            "message": f"Option {dup!r} is specified multiple times.",
        })

    for key in sorted(opt_map):
        if key not in KNOWN_DRVFS_KEYS:
            findings.append({
                "code": "UNKNOWN_MOUNT_OPTION",
                "severity": "warning",
                "option": key,
                "message": f"Unrecognized DrvFs/mount option: {key!r}.",
            })

    if not opt_map.get("metadata"):
        findings.append({
            "code": "METADATA_DISABLED",
            "severity": "warning",
            "option": "metadata",
            "message": "Enable 'metadata' to persist POSIX permissions and symlinks on DrvFs.",
        })

    for mask_key in ("umask", "fmask", "dmask"):
        if mask_key not in opt_map:
            continue
        raw_val = str(opt_map[mask_key])
        if not OCTAL_MASK_RE.match(raw_val):
            findings.append({
                "code": "INVALID_OCTAL_MASK",
                "severity": "error",
                "option": mask_key,
                "message": f"{mask_key}={raw_val!r} is not a valid 3-4 digit octal mask.",
            })
            continue
        mode_mask = int(raw_val, 8)
        if mode_mask & 0o002 == 0:
            findings.append({
                "code": "WORLD_WRITABLE_MASK",
                "severity": "error",
                "option": mask_key,
                "message": f"{mask_key}={raw_val} allows world-writable entries.",
            })
        if mask_key == "umask" and mode_mask == 0:
            findings.append({
                "code": "ZERO_UMASK",
                "severity": "error",
                "option": mask_key,
                "message": "umask=000 removes all permission protection.",
            })

    if "case" in opt_map:
        case_val = str(opt_map["case"]).lower()
        if case_val not in VALID_CASE_MODES:
            findings.append({
                "code": "INVALID_CASE_MODE",
                "severity": "error",
                "option": "case",
                "message": f"case={case_val!r} must be one of {sorted(VALID_CASE_MODES)}.",
            })
        elif case_val == "force":
            findings.append({
                "code": "CASE_FORCE_WARNING",
                "severity": "info",
                "option": "case",
                "message": "case=force may conflict with Windows tools expecting case-insensitive paths.",
            })

    if "noatime" not in opt_map and "relatime" not in opt_map:
        findings.append({
            "code": "MISSING_NOATIME",
            "severity": "info",
            "option": "noatime",
            "message": "Consider adding 'noatime' to reduce DrvFs metadata writes.",
        })

    if "uid" in opt_map and not str(opt_map["uid"]).isdigit():
        findings.append({
            "code": "INVALID_UID",
            "severity": "error",
            "option": "uid",
            "message": f"uid={opt_map['uid']!r} must be numeric.",
        })
    if "gid" in opt_map and not str(opt_map["gid"]).isdigit():
        findings.append({
            "code": "INVALID_GID",
            "severity": "error",
            "option": "gid",
            "message": f"gid={opt_map['gid']!r} must be numeric.",
        })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "options": opt_map,
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "policy_score": _score(findings),
    }


def parse_fstab_text(content: str) -> dict[str, Any]:
    """Parse fstab lines and audit mount points and DrvFs option strings."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    entries: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    seen_targets: dict[str, int] = {}

    for line_no, raw in enumerate(content.replace("\r\n", "\n").split("\n"), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        cols = stripped.split()
        if len(cols) < 4:
            findings.append({
                "code": "MALFORMED_FSTAB_LINE",
                "severity": "error",
                "line": line_no,
                "message": f"Expected at least 4 columns, got {len(cols)}.",
            })
            continue

        source = cols[0].replace(BS, "/")
        target = cols[1].replace(BS, "/")
        fstype = cols[2].lower()
        opts = cols[3]
        dump_val = cols[4] if len(cols) >= 5 else "0"
        pass_val = cols[5] if len(cols) >= 6 else "0"

        if not target.startswith("/"):
            findings.append({
                "code": "RELATIVE_MOUNT_POINT",
                "severity": "error",
                "line": line_no,
                "message": f"Mount point {target!r} must be an absolute POSIX path.",
            })

        if target in seen_targets:
            findings.append({
                "code": "DUPLICATE_MOUNT_POINT",
                "severity": "error",
                "line": line_no,
                "message": f"Duplicate mount point {target} (already on line {seen_targets[target]}).",
            })
        else:
            seen_targets[target] = line_no

        opt_audit = None
        if fstype == "drvfs":
            opt_audit = audit_mount_options(opts)
            for item in opt_audit["findings"]:
                findings.append({
                    "code": item["code"],
                    "severity": item["severity"],
                    "line": line_no,
                    "message": item["message"],
                })

        entries.append({
            "line": line_no,
            "source": source,
            "target": target,
            "fstype": fstype,
            "options": opts,
            "dump": dump_val,
            "pass": pass_val,
            "drvfs_valid": opt_audit["valid"] if opt_audit else None,
        })

    return {
        "entry_count": len(entries),
        "valid": not any(f["severity"] == "error" for f in findings),
        "entries": entries,
        "findings": findings,
        "policy_score": _score(findings),
    }


def simulate_effective_perms(
    umask: str = "022",
    fmask: str | None = None,
    dmask: str | None = None,
) -> dict[str, Any]:
    """Calculate effective POSIX mode bits for files and directories."""
    for label, val in (("umask", umask), ("fmask", fmask), ("dmask", dmask)):
        if val is not None and not OCTAL_MASK_RE.match(val.strip()):
            raise ValueError(f"Invalid octal {label}: {val!r}")

    u_bits = int(umask.strip(), 8)
    f_bits = int(fmask.strip(), 8) if fmask is not None else u_bits
    d_bits = int(dmask.strip(), 8) if dmask is not None else u_bits

    file_mode = 0o777 & ~f_bits
    dir_mode = 0o777 & ~d_bits
    return {
        "umask": f"{u_bits:03o}",
        "fmask": f"{f_bits:03o}",
        "dmask": f"{d_bits:03o}",
        "effective_file_mode": f"{file_mode:03o}",
        "effective_dir_mode": f"{dir_mode:03o}",
        "file_world_writable": bool(file_mode & 0o002),
        "file_world_executable": bool(file_mode & 0o001),
        "dir_world_writable": bool(dir_mode & 0o002),
    }


def render_mount_templates(
    mounts: list[dict[str, Any]],
    root_prefix: str = "/mnt/",
    default_options: str = "metadata,umask=022,fmask=133,noatime",
) -> dict[str, Any]:
    """Render clean wsl.conf [automount] and fstab templates."""
    if not isinstance(mounts, list):
        raise ValueError("mounts must be a list of objects")
    root = root_prefix.replace(BS, "/").strip()
    if not root.startswith("/"):
        raise ValueError("root_prefix must start with '/'")
    if not root.endswith("/"):
        root += "/"

    wsl_conf = "\n".join([
        "[automount]",
        "enabled = true",
        f"root = {root}",
        f'options = "{default_options}"',
        "mountFsTab = true",
        "",
    ])

    fstab_lines = ["# Generated by superai-wsl-mount-auditor"]
    for item in mounts:
        drive = str(item.get("drive", "")).strip().lower().rstrip(":/")
        if not re.fullmatch(r"[a-z]", drive):
            raise ValueError(f"Invalid drive letter: {item.get('drive')!r}")
        mp = str(item.get("mount_point") or f"{root}{drive}").replace(BS, "/").strip()
        opt_parts: list[str] = []
        if item.get("metadata", True):
            opt_parts.append("metadata")
        if item.get("umask"):
            opt_parts.append(f"umask={item['umask']}")
        if item.get("fmask"):
            opt_parts.append(f"fmask={item['fmask']}")
        if item.get("dmask"):
            opt_parts.append(f"dmask={item['dmask']}")
        if item.get("case"):
            opt_parts.append(f"case={item['case']}")
        if item.get("noatime", True):
            opt_parts.append("noatime")
        opt_text = ",".join(opt_parts) if opt_parts else default_options
        fstab_lines.append(f"{drive}:/ {mp} drvfs {opt_text} 0 0")

    return {
        "mount_count": len(mounts),
        "wsl_conf": wsl_conf,
        "fstab": "\n".join(fstab_lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the mount auditor."""
    args = arguments or {}
    if name == "audit_mount_options":
        return audit_mount_options(options=args["options"])
    if name == "parse_fstab_text":
        return parse_fstab_text(content=args["content"])
    if name == "simulate_effective_perms":
        return simulate_effective_perms(
            umask=args.get("umask", "022"),
            fmask=args.get("fmask"),
            dmask=args.get("dmask"),
        )
    if name == "render_mount_templates":
        return render_mount_templates(
            mounts=args["mounts"],
            root_prefix=args.get("root_prefix", "/mnt/"),
            default_options=args.get("default_options", "metadata,umask=022,fmask=133,noatime"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Mount & DrvFs Policy Auditor")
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
