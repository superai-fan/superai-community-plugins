#!/usr/bin/env python3
"""DevContainer JSON & Cross-OS Mount Auditor (pure Python 3.12 stdlib).

Offline auditor for devcontainer.json (including JSONC comments) checking
image pinning, slow cross-OS mounts, port collisions, user/security flags, and features.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-dev-container-qa"

BS = chr(92)
MNT_RE = re.compile(r"^/mnt/[A-Za-z](?:/|$)")
WIN_DRIVE_RE = re.compile(r"^[A-Za-z][:]")
RISKY_RUN_ARGS = ("--privileged", "--net=host", "--network=host", "--pid=host", "--cap-add=ALL")
MIN_PORT = 1
MAX_PORT = 65535
PRIVILEGED_MAX = 1023

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_devcontainer",
        "description": (
            "Audit a devcontainer.json string (JSON/JSONC) or object for unpinned "
            "images, slow cross-OS mounts, forwardPorts issues, security flags, "
            "remoteUser hygiene, and feature pinning."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "config": {
                    "oneOf": [{"type": "string"}, {"type": "object"}],
                },
            },
            "required": ["config"],
        },
    },
    {
        "name": "audit_mounts",
        "description": (
            "Audit devcontainer mounts for slow /mnt or drive bind mounts, "
            "missing target paths, and duplicate targets."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mounts": {
                    "type": "array",
                    "items": {"oneOf": [{"type": "string"}, {"type": "object"}]},
                },
            },
            "required": ["mounts"],
        },
    },
    {
        "name": "audit_forward_ports",
        "description": (
            "Validate forwardPorts and portsAttributes for duplicates, invalid "
            "port ranges, and privileged ports (<1024)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "forward_ports": {
                    "type": "array",
                    "items": {"oneOf": [{"type": "integer"}, {"type": "string"}]},
                },
                "ports_attributes": {
                    "type": "object",
                    "default": {},
                },
            },
            "required": ["forward_ports"],
        },
    },
    {
        "name": "audit_features",
        "description": (
            "Audit devcontainer features for unpinned tags (latest/missing), "
            "duplicate short feature names, and non-object options."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "features": {
                    "type": "object",
                    "additionalProperties": {"type": "object"},
                },
            },
            "required": ["features"],
        },
    },
]


def _strip_jsonc(raw: str) -> str:
    out: list[str] = []
    i = 0
    n = len(raw)
    in_str = False
    while i < n:
        ch = raw[i]
        if in_str:
            out.append(ch)
            if ch == BS and i + 1 < n:
                out.append(raw[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and raw[i + 1] == "/":
            while i < n and raw[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and raw[i + 1] == "*":
            i += 2
            while i + 1 < n and not (raw[i] == "*" and raw[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    cleaned = "".join(out)
    return re.sub(r",[ \t\r\n]*([}\]])", r"\1", cleaned)


def _load_config(config: str | dict[str, Any]) -> dict[str, Any]:
    if isinstance(config, dict):
        return config
    if isinstance(config, str):
        parsed = json.loads(_strip_jsonc(config))
        if not isinstance(parsed, dict):
            raise ValueError("devcontainer config must be a JSON object")
        return parsed
    raise ValueError("config must be a JSON/JSONC string or object")


def _parse_mount_spec(item: Any) -> dict[str, str]:
    if isinstance(item, dict):
        return {str(k).lower(): str(v).replace(BS, "/") for k, v in item.items()}
    if not isinstance(item, str):
        raise ValueError("Mount entry must be a string or object")
    spec: dict[str, str] = {}
    for part in item.split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            spec[k.strip().lower()] = v.strip().replace(BS, "/")
    return spec


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_mounts(mounts: list[Any]) -> dict[str, Any]:
    """Audit devcontainer mount definitions for cross-OS performance and collisions."""
    if not isinstance(mounts, list):
        raise ValueError("mounts must be a list")

    findings: list[dict[str, Any]] = []
    seen_targets: dict[str, int] = {}
    slow_count = 0

    for idx, raw in enumerate(mounts):
        spec = _parse_mount_spec(raw)
        src = spec.get("source") or spec.get("src") or ""
        tgt = spec.get("target") or spec.get("dst") or spec.get("destination") or ""
        mtype = spec.get("type", "volume").lower()

        if not tgt:
            findings.append({
                "code": "MISSING_MOUNT_TARGET",
                "severity": "error",
                "index": idx,
                "message": "Mount specification lacks a target/destination path.",
            })
        elif tgt in seen_targets:
            findings.append({
                "code": "DUPLICATE_MOUNT_TARGET",
                "severity": "error",
                "index": idx,
                "message": f"Duplicate mount target {tgt!r} (first at index {seen_targets[tgt]}).",
            })
        else:
            seen_targets[tgt] = idx

        if mtype == "bind" and (MNT_RE.match(src) or WIN_DRIVE_RE.match(src)):
            slow_count += 1
            findings.append({
                "code": "SLOW_CROSS_OS_BIND_MOUNT",
                "severity": "warning",
                "index": idx,
                "message": (
                    f"Bind mount source {src!r} crosses Windows/WSL filesystem boundary; "
                    "prefer a named volume or native ext4 path."
                ),
            })

    return {
        "mount_count": len(mounts),
        "slow_cross_os_mounts": slow_count,
        "valid": not any(f["severity"] == "error" for f in findings),
        "findings": findings,
    }


def audit_forward_ports(
    forward_ports: list[Any],
    ports_attributes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate forwardPorts for collisions, invalid ranges, and privileged ports."""
    if not isinstance(forward_ports, list):
        raise ValueError("forward_ports must be a list")

    findings: list[dict[str, Any]] = []
    seen_ports: set[int] = set()
    attrs = ports_attributes or {}

    for raw in forward_ports:
        port: int | None = None
        if isinstance(raw, int) and not isinstance(raw, bool):
            port = raw
        elif isinstance(raw, str):
            tail = raw.split(":")[-1].strip()
            if tail.isdigit():
                port = int(tail)

        if port is None or not (MIN_PORT <= port <= MAX_PORT):
            findings.append({
                "code": "INVALID_FORWARD_PORT",
                "severity": "error",
                "port": raw,
                "message": f"Invalid forwardPort entry: {raw!r}.",
            })
            continue

        if port in seen_ports:
            findings.append({
                "code": "DUPLICATE_FORWARD_PORT",
                "severity": "error",
                "port": port,
                "message": f"Port {port} is declared multiple times in forwardPorts.",
            })
        else:
            seen_ports.add(port)

        if port <= PRIVILEGED_MAX:
            findings.append({
                "code": "PRIVILEGED_FORWARD_PORT",
                "severity": "warning",
                "port": port,
                "message": f"Port {port} is privileged (<1024); prefer >=1024.",
            })

        if str(port) not in attrs:
            findings.append({
                "code": "MISSING_PORT_LABEL",
                "severity": "info",
                "port": port,
                "message": f"Consider documenting port {port} in portsAttributes.",
            })

    return {
        "port_count": len(forward_ports),
        "unique_ports": len(seen_ports),
        "valid": not any(f["severity"] == "error" for f in findings),
        "findings": findings,
    }


def audit_features(features: dict[str, Any]) -> dict[str, Any]:
    """Audit devcontainer features for version pinning and duplicate names."""
    if not isinstance(features, dict):
        raise ValueError("features must be an object mapping ref to options")

    findings: list[dict[str, Any]] = []
    short_names: dict[str, str] = {}

    for ref, opts in sorted(features.items()):
        ref_str = str(ref).strip()
        if not isinstance(opts, dict):
            findings.append({
                "code": "INVALID_FEATURE_OPTIONS",
                "severity": "error",
                "feature": ref_str,
                "message": "Feature options must be a JSON object.",
            })

        base_part, sep, tag = ref_str.rpartition(":")
        has_tag = bool(sep) and "/" not in tag
        if not has_tag:
            findings.append({
                "code": "UNPINNED_FEATURE_TAG",
                "severity": "warning",
                "feature": ref_str,
                "message": f"Feature {ref_str!r} lacks an explicit version tag.",
            })
        elif tag.lower() == "latest":
            findings.append({
                "code": "LATEST_FEATURE_TAG",
                "severity": "warning",
                "feature": ref_str,
                "message": f"Feature {ref_str!r} pins floating ':latest' tag.",
            })

        path_only = base_part if has_tag else ref_str
        short = path_only.rsplit("/", 1)[-1].lower()
        if short in short_names:
            findings.append({
                "code": "DUPLICATE_FEATURE_NAME",
                "severity": "error",
                "feature": ref_str,
                "message": f"Feature {short!r} conflicts with {short_names[short]!r}.",
            })
        else:
            short_names[short] = ref_str

    return {
        "feature_count": len(features),
        "valid": not any(f["severity"] == "error" for f in findings),
        "findings": findings,
    }


def audit_devcontainer(config: str | dict[str, Any]) -> dict[str, Any]:
    """Run a comprehensive offline audit on a devcontainer.json specification."""
    cfg = _load_config(config)
    findings: list[dict[str, Any]] = []

    if not cfg.get("name"):
        findings.append({
            "code": "MISSING_NAME",
            "severity": "info",
            "message": "Add a descriptive 'name' field.",
        })

    image = str(cfg.get("image", "")).strip()
    has_build = "build" in cfg
    if not image and not has_build:
        findings.append({
            "code": "MISSING_IMAGE_OR_BUILD",
            "severity": "error",
            "message": "Config must specify either 'image' or 'build'.",
        })
    elif image:
        if "@sha256:" not in image:
            _, sep, tag = image.rpartition(":")
            has_tag = bool(sep) and "/" not in tag
            if not has_tag:
                findings.append({
                    "code": "UNTAGGED_IMAGE",
                    "severity": "warning",
                    "message": f"Image {image!r} has no explicit version tag.",
                })
            elif tag.lower() == "latest":
                findings.append({
                    "code": "LATEST_IMAGE_TAG",
                    "severity": "warning",
                    "message": f"Image {image!r} uses floating ':latest' tag.",
                })

    remote_user = str(cfg.get("remoteUser", "")).strip().lower()
    if not remote_user:
        findings.append({
            "code": "MISSING_REMOTE_USER",
            "severity": "info",
            "message": "Specify a non-root 'remoteUser' for safer file ownership.",
        })
    elif remote_user == "root":
        findings.append({
            "code": "ROOT_REMOTE_USER",
            "severity": "warning",
            "message": "Avoid running dev containers as 'remoteUser': 'root'.",
        })

    run_args = cfg.get("runArgs", [])
    if isinstance(run_args, list):
        for arg in run_args:
            arg_str = str(arg).strip()
            if arg_str in RISKY_RUN_ARGS:
                findings.append({
                    "code": "RISKY_RUN_ARG",
                    "severity": "error",
                    "message": f"Dangerous runArg detected: {arg_str!r}.",
                })

    if cfg.get("privileged") is True:
        findings.append({
            "code": "PRIVILEGED_CONTAINER",
            "severity": "error",
            "message": "Container sets privileged=true.",
        })

    mount_res = audit_mounts(cfg.get("mounts", [])) if isinstance(cfg.get("mounts"), list) else {"findings": []}
    port_res = (
        audit_forward_ports(cfg.get("forwardPorts", []), cfg.get("portsAttributes", {}))
        if isinstance(cfg.get("forwardPorts"), list)
        else {"findings": []}
    )
    feat_res = audit_features(cfg.get("features", {})) if isinstance(cfg.get("features"), dict) else {"findings": []}

    findings.extend(mount_res["findings"])
    findings.extend(port_res["findings"])
    findings.extend(feat_res["findings"])

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "name": cfg.get("name", ""),
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "quality_score": _score(findings),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the devcontainer auditor."""
    args = arguments or {}
    if name == "audit_devcontainer":
        return audit_devcontainer(config=args["config"])
    if name == "audit_mounts":
        return audit_mounts(mounts=args["mounts"])
    if name == "audit_forward_ports":
        return audit_forward_ports(
            forward_ports=args["forward_ports"],
            ports_attributes=args.get("ports_attributes"),
        )
    if name == "audit_features":
        return audit_features(features=args["features"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DevContainer JSON & Cross-OS Mount Auditor")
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
