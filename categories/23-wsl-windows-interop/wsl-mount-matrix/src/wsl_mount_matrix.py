#!/usr/bin/env python3
"""Cross-OS Volume, Bind & Symlink Policy Map (pure Python 3.12 stdlib).

Offline validator for declarative volume, bind, and symlink mount tables
checking read-only safety, overlapping targets, and /mnt cross-FS risk.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-mount-matrix"

BS = chr(92)
MNT_RE = re.compile(r"^/mnt/[A-Za-z](?:/|$)")
WIN_DRIVE_RE = re.compile(r"^[A-Za-z][:]")
VALID_TYPES = frozenset({"volume", "bind", "tmpfs", "symlink"})
VALID_MODES = frozenset({"ro", "rw"})
SENSITIVE_TARGETS = ("/etc", "/usr", "/bin", "/sbin", "/lib", "/var/run")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_mount_table",
        "description": (
            "Audit declarative mount entries for overlapping targets, slow /mnt "
            "binds, writable sensitive paths, and unsafe symlink-follow policies."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mounts": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["mounts"],
        },
    },
    {
        "name": "detect_target_overlaps",
        "description": (
            "Detect duplicate and parent/child nested overlapping mount targets."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mounts": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["mounts"],
        },
    },
    {
        "name": "score_policy_posture",
        "description": (
            "Compute read-only coverage, native-FS ratio, and overall posture "
            "score across a mount policy table."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mounts": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["mounts"],
        },
    },
    {
        "name": "render_policy_matrix",
        "description": (
            "Render a sorted cross-OS mount policy matrix in markdown or json."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mounts": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "output_format": {
                    "type": "string",
                    "enum": ["markdown", "json"],
                    "default": "markdown",
                },
            },
            "required": ["mounts"],
        },
    },
]


def _norm_path(raw: str) -> str:
    text = raw.replace(BS, "/").strip()
    if not text:
        return ""
    if WIN_DRIVE_RE.match(text):
        return text
    return posixpath.normpath(text)


def _is_cross_fs(path: str) -> bool:
    return bool(MNT_RE.match(path) or WIN_DRIVE_RE.match(path))


def _is_sensitive_target(target: str) -> bool:
    return any(target == s or target.startswith(s + "/") for s in SENSITIVE_TARGETS)


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def detect_target_overlaps(mounts: list[dict[str, Any]]) -> dict[str, Any]:
    """Find exact duplicate and nested overlapping mount target paths."""
    if not isinstance(mounts, list):
        raise ValueError("mounts must be a list of objects")

    targets: list[tuple[int, str]] = []
    for idx, entry in enumerate(mounts):
        if not isinstance(entry, dict):
            continue
        tgt = _norm_path(str(entry.get("target", "")))
        if tgt:
            targets.append((idx, tgt))

    exact: list[dict[str, Any]] = []
    nested: list[dict[str, Any]] = []
    for i in range(len(targets)):
        i_idx, t1 = targets[i]
        for j in range(i + 1, len(targets)):
            j_idx, t2 = targets[j]
            if t1 == t2:
                exact.append({"target": t1, "first_index": i_idx, "second_index": j_idx})
            elif t1 != "/" and t2.startswith(t1 + "/"):
                nested.append({"parent": t1, "child": t2, "parent_index": i_idx, "child_index": j_idx})
            elif t2 != "/" and t1.startswith(t2 + "/"):
                nested.append({"parent": t2, "child": t1, "parent_index": j_idx, "child_index": i_idx})

    return {
        "exact_count": len(exact),
        "nested_count": len(nested),
        "has_overlaps": bool(exact or nested),
        "exact": exact,
        "nested": nested,
    }


def audit_mount_table(mounts: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit mount table entries for safety, collisions, and /mnt latency."""
    if not isinstance(mounts, list):
        raise ValueError("mounts must be a list of objects")

    findings: list[dict[str, Any]] = []
    for idx, entry in enumerate(mounts):
        if not isinstance(entry, dict):
            raise ValueError(f"Mount at index {idx} must be an object")
        src = _norm_path(str(entry.get("source", "")))
        tgt = _norm_path(str(entry.get("target", "")))
        mtype = str(entry.get("type", "bind")).strip().lower()
        mode = str(entry.get("mode", "ro")).strip().lower()
        follow_symlinks = bool(entry.get("follow_symlinks", False))

        if mtype not in VALID_TYPES:
            findings.append({
                "code": "INVALID_MOUNT_TYPE",
                "severity": "error",
                "index": idx,
                "message": f"Unsupported mount type {mtype!r}.",
            })
        if mode not in VALID_MODES:
            findings.append({
                "code": "INVALID_MOUNT_MODE",
                "severity": "error",
                "index": idx,
                "message": f"Mount mode {mode!r} must be 'ro' or 'rw'.",
            })
        if not tgt or not tgt.startswith("/"):
            findings.append({
                "code": "INVALID_TARGET_PATH",
                "severity": "error",
                "index": idx,
                "message": f"Mount target {tgt!r} must be an absolute POSIX path.",
            })
        elif mode == "rw" and _is_sensitive_target(tgt):
            findings.append({
                "code": "WRITABLE_SENSITIVE_TARGET",
                "severity": "error",
                "index": idx,
                "message": f"Sensitive path {tgt!r} should be mounted read-only ('ro').",
            })

        if mtype in ("bind", "symlink") and _is_cross_fs(src):
            findings.append({
                "code": "SLOW_CROSS_OS_MOUNT",
                "severity": "warning",
                "index": idx,
                "message": f"Source {src!r} crosses /mnt DrvFs boundary.",
            })

        if mtype == "bind" and follow_symlinks and mode == "rw":
            findings.append({
                "code": "UNSAFE_WRITABLE_SYMLINK_FOLLOW",
                "severity": "error",
                "index": idx,
                "message": f"Writable bind mount {tgt!r} enables follow_symlinks=true.",
            })

    overlaps = detect_target_overlaps(mounts)
    for dup in overlaps["exact"]:
        findings.append({
            "code": "DUPLICATE_MOUNT_TARGET",
            "severity": "error",
            "index": dup["second_index"],
            "message": f"Duplicate mount target {dup['target']!r}.",
        })
    for nest in overlaps["nested"]:
        findings.append({
            "code": "NESTED_MOUNT_OVERLAP",
            "severity": "warning",
            "index": nest["child_index"],
            "message": f"Nested mount {nest['child']!r} overlays {nest['parent']!r}.",
        })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "mount_count": len(mounts),
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "policy_score": _score(findings),
    }


def score_policy_posture(mounts: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize read-only ratio, native-FS usage, and posture grade."""
    if not isinstance(mounts, list):
        raise ValueError("mounts must be a list of objects")
    total = len(mounts)
    if total == 0:
        return {"mount_count": 0, "ro_ratio_pct": 100.0, "native_fs_pct": 100.0, "grade": "A"}

    ro_count = sum(1 for m in mounts if str(m.get("mode", "ro")).strip().lower() == "ro")
    native_count = sum(1 for m in mounts if not _is_cross_fs(_norm_path(str(m.get("source", "")))))
    ro_pct = round((ro_count / total) * 100.0, 1)
    native_pct = round((native_count / total) * 100.0, 1)
    audit = audit_mount_table(mounts)
    score = audit["policy_score"]
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {
        "mount_count": total,
        "ro_ratio_pct": ro_pct,
        "native_fs_pct": native_pct,
        "policy_score": score,
        "grade": grade,
    }


def render_policy_matrix(
    mounts: list[dict[str, Any]],
    output_format: str = "markdown",
) -> dict[str, Any]:
    """Render a sorted policy matrix in markdown or json."""
    if not isinstance(mounts, list):
        raise ValueError("mounts must be a list of objects")
    if output_format not in ("markdown", "json"):
        raise ValueError(f"Unsupported output_format: {output_format}")

    rows = sorted(
        [
            {
                "source": _norm_path(str(m.get("source", ""))),
                "target": _norm_path(str(m.get("target", ""))),
                "type": str(m.get("type", "bind")).strip().lower(),
                "mode": str(m.get("mode", "ro")).strip().lower(),
                "follow_symlinks": bool(m.get("follow_symlinks", False)),
            }
            for m in mounts
            if isinstance(m, dict)
        ],
        key=lambda r: r["target"],
    )
    if output_format == "markdown":
        lines = [
            "| Source | Target | Type | Mode | Symlinks |",
            "| --- | --- | --- | --- | --- |",
            *[
                f"| `{r['source']}` | `{r['target']}` | {r['type']} | {r['mode']} | "
                f"{'follow' if r['follow_symlinks'] else 'block'} |"
                for r in rows
            ],
        ]
        rendered = "\n".join(lines) + "\n"
    else:
        rendered = json.dumps({"schema_version": "1.0", "mounts": rows}, indent=2, ensure_ascii=False)
    return {
        "output_format": output_format,
        "row_count": len(rows),
        "rendered": rendered,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the mount policy matrix tool."""
    args = arguments or {}
    if name == "audit_mount_table":
        return audit_mount_table(mounts=args["mounts"])
    if name == "detect_target_overlaps":
        return detect_target_overlaps(mounts=args["mounts"])
    if name == "score_policy_posture":
        return score_policy_posture(mounts=args["mounts"])
    if name == "render_policy_matrix":
        return render_policy_matrix(
            mounts=args["mounts"],
            output_format=args.get("output_format", "markdown"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Volume, Bind & Symlink Policy Map")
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
