#!/usr/bin/env python3
"""WSL2 Container Compose & Volume Perf Audit (pure Python 3.12 stdlib).

Offline auditor for declarative Compose specs on WSL2 checking slow /mnt
bind mounts, healthchecks, root/privileged flags, log rotation, and ports.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-docker-audit"

BS = chr(92)
MNT_RE = re.compile(r"^/mnt/[A-Za-z](?:/|$)")
WIN_DRIVE_RE = re.compile(r"^[A-Za-z][:]")
HOT_SUBDIRS = ("node_modules", ".git", "target", ".venv", "__pycache__", "vendor")
VALID_RESTART = frozenset({"no", "always", "on-failure", "unless-stopped"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_compose_spec",
        "description": (
            "Audit declarative Compose services for slow cross-OS /mnt mounts, "
            "missing healthchecks, root users, privileged flags, unbounded logs, "
            "unpinned images, and host-port collisions."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "services": {"type": "object"},
            },
            "required": ["services"],
        },
    },
    {
        "name": "audit_volume_mounts",
        "description": (
            "Classify volume mounts across Compose services into named volumes, "
            "native ext4 binds, and slow /mnt DrvFs binds."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "services": {"type": "object"},
            },
            "required": ["services"],
        },
    },
    {
        "name": "detect_port_clashes",
        "description": (
            "Detect host-port collisions, invalid port specs, and privileged "
            "host ports (<1024) across Compose services."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "services": {"type": "object"},
            },
            "required": ["services"],
        },
    },
    {
        "name": "suggest_volume_optimizations",
        "description": (
            "Recommend named-volume or native-ext4 migrations for slow cross-OS "
            "bind mounts across services."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "services": {"type": "object"},
            },
            "required": ["services"],
        },
    },
]


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def _parse_volume(entry: Any) -> tuple[str, str, str]:
    if isinstance(entry, dict):
        src = str(entry.get("source", "")).replace(BS, "/").strip()
        tgt = str(entry.get("target", "")).replace(BS, "/").strip()
        vtype = str(entry.get("type", "volume")).strip().lower()
        return src, tgt, vtype
    text = str(entry).replace(BS, "/").strip()
    parts = text.split(":")
    if len(parts) == 1:
        return "", parts[0], "anonymous"
    if len(parts) >= 2 and WIN_DRIVE_RE.match(text):
        src = ":".join(parts[:2])
        tgt = parts[2] if len(parts) >= 3 else ""
        return src, tgt, "bind"
    src, tgt = parts[0], parts[1]
    vtype = "bind" if (src.startswith("/") or src.startswith("./") or src.startswith("../")) else "volume"
    return src, tgt, vtype


def _parse_port(entry: Any) -> tuple[int | None, int | None, str]:
    if isinstance(entry, dict):
        pub = entry.get("published")
        tgt = entry.get("target")
        proto = str(entry.get("protocol", "tcp")).lower()
        return (int(pub) if pub is not None else None), (int(tgt) if tgt is not None else None), proto
    text = str(entry).strip()
    proto = "tcp"
    if "/" in text:
        text, proto = text.rsplit("/", 1)
        proto = proto.lower()
    parts = text.split(":")
    if len(parts) == 1 and parts[0].isdigit():
        return None, int(parts[0]), proto
    if len(parts) >= 2:
        host_p = parts[-2]
        cont_p = parts[-1]
        if host_p.isdigit() and cont_p.isdigit():
            return int(host_p), int(cont_p), proto
    return None, None, proto


def audit_volume_mounts(services: dict[str, Any]) -> dict[str, Any]:
    """Classify and audit volume mounts across services."""
    if not isinstance(services, dict):
        raise ValueError("services must be an object mapping service name to config")

    counts = {"named_volume": 0, "native_bind": 0, "cross_os_bind": 0, "anonymous": 0}
    findings: list[dict[str, Any]] = []

    for svc_name, cfg in sorted(services.items()):
        if not isinstance(cfg, dict):
            continue
        for raw_vol in cfg.get("volumes", []) or []:
            src, tgt, vtype = _parse_volume(raw_vol)
            if vtype == "anonymous":
                counts["anonymous"] += 1
            elif vtype == "volume":
                counts["named_volume"] += 1
            elif MNT_RE.match(src) or WIN_DRIVE_RE.match(src):
                counts["cross_os_bind"] += 1
                is_hot = any(h in src.lower() or h in tgt.lower() for h in HOT_SUBDIRS)
                findings.append({
                    "code": "SLOW_MNT_HOT_BIND" if is_hot else "SLOW_MNT_BIND",
                    "severity": "error" if is_hot else "warning",
                    "service": svc_name,
                    "source": src,
                    "target": tgt,
                    "message": (
                        f"Service {svc_name!r} bind-mounts cross-OS path {src!r} "
                        "with high DrvFs I/O latency."
                    ),
                })
            else:
                counts["native_bind"] += 1

    return {
        "counts": counts,
        "finding_count": len(findings),
        "findings": findings,
    }


def detect_port_clashes(services: dict[str, Any]) -> dict[str, Any]:
    """Detect host-port collisions and privileged ports across services."""
    if not isinstance(services, dict):
        raise ValueError("services must be an object mapping service name to config")

    seen: dict[tuple[str, int], str] = {}
    findings: list[dict[str, Any]] = []
    clashes: list[dict[str, Any]] = []

    for svc_name, cfg in sorted(services.items()):
        if not isinstance(cfg, dict):
            continue
        for raw_port in cfg.get("ports", []) or []:
            host_p, cont_p, proto = _parse_port(raw_port)
            if cont_p is None or not (1 <= cont_p <= 65535):
                findings.append({
                    "code": "INVALID_PORT_SPEC",
                    "severity": "error",
                    "service": svc_name,
                    "message": f"Invalid port specification {raw_port!r} in {svc_name!r}.",
                })
                continue
            if host_p is None:
                continue
            if not (1 <= host_p <= 65535):
                findings.append({
                    "code": "INVALID_HOST_PORT",
                    "severity": "error",
                    "service": svc_name,
                    "message": f"Host port {host_p} out of range in {svc_name!r}.",
                })
                continue
            if host_p < 1024:
                findings.append({
                    "code": "PRIVILEGED_HOST_PORT",
                    "severity": "warning",
                    "service": svc_name,
                    "message": f"Service {svc_name!r} binds privileged host port {host_p}.",
                })
            key = (proto, host_p)
            if key in seen:
                clash = {
                    "protocol": proto,
                    "host_port": host_p,
                    "first_service": seen[key],
                    "second_service": svc_name,
                }
                clashes.append(clash)
                findings.append({
                    "code": "HOST_PORT_CLASH",
                    "severity": "error",
                    "service": svc_name,
                    "message": (
                        f"Host {proto}/{host_p} clashes between "
                        f"{seen[key]!r} and {svc_name!r}."
                    ),
                })
            else:
                seen[key] = svc_name

    return {
        "clash_count": len(clashes),
        "clashes": clashes,
        "valid": not any(f["severity"] == "error" for f in findings),
        "findings": findings,
    }


def suggest_volume_optimizations(services: dict[str, Any]) -> dict[str, Any]:
    """Generate named-volume migration suggestions for slow cross-OS mounts."""
    vol_audit = audit_volume_mounts(services)
    suggestions: list[dict[str, str]] = []
    for item in vol_audit["findings"]:
        svc = item["service"]
        tgt = item["target"] or "/data"
        leaf = re.sub(r"[^a-z0-9]+", "_", tgt.strip("/").lower()).strip("_") or "data"
        vol_name = f"{svc}_{leaf}_vol"
        suggestions.append({
            "service": svc,
            "current_source": item["source"],
            "target": tgt,
            "recommended_volume": vol_name,
            "compose_mount": f"{vol_name}:{tgt}",
        })
    return {
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }


def audit_compose_spec(services: dict[str, Any]) -> dict[str, Any]:
    """Audit declarative Compose services for perf, reliability, and security."""
    if not isinstance(services, dict):
        raise ValueError("services must be an object mapping service name to config")

    findings: list[dict[str, Any]] = []
    vol_res = audit_volume_mounts(services)
    port_res = detect_port_clashes(services)
    findings.extend(vol_res["findings"])
    findings.extend(port_res["findings"])

    for svc_name, cfg in sorted(services.items()):
        if not isinstance(cfg, dict):
            continue
        image = str(cfg.get("image", "")).strip()
        if image and "@sha256:" not in image:
            _, sep, tag = image.rpartition(":")
            has_tag = bool(sep) and "/" not in tag
            if not has_tag or tag.lower() == "latest":
                findings.append({
                    "code": "UNPINNED_IMAGE",
                    "severity": "warning",
                    "service": svc_name,
                    "message": f"Service {svc_name!r} uses unpinned image {image!r}.",
                })

        if cfg.get("privileged") is True:
            findings.append({
                "code": "PRIVILEGED_SERVICE",
                "severity": "error",
                "service": svc_name,
                "message": f"Service {svc_name!r} enables privileged=true.",
            })

        user = str(cfg.get("user", "")).strip().lower()
        if user in ("root", "0", "0:0"):
            findings.append({
                "code": "ROOT_USER",
                "severity": "warning",
                "service": svc_name,
                "message": f"Service {svc_name!r} explicitly runs as root.",
            })

        if "healthcheck" not in cfg:
            findings.append({
                "code": "MISSING_HEALTHCHECK",
                "severity": "info",
                "service": svc_name,
                "message": f"Service {svc_name!r} lacks a healthcheck.",
            })

        restart = str(cfg.get("restart", "")).strip().lower()
        if restart and restart not in VALID_RESTART:
            findings.append({
                "code": "INVALID_RESTART_POLICY",
                "severity": "error",
                "service": svc_name,
                "message": f"Invalid restart policy {restart!r} in {svc_name!r}.",
            })

        logging_cfg = cfg.get("logging", {})
        opts = logging_cfg.get("options", {}) if isinstance(logging_cfg, dict) else {}
        if not (isinstance(opts, dict) and "max-size" in opts):
            findings.append({
                "code": "UNBOUNDED_LOGS",
                "severity": "warning",
                "service": svc_name,
                "message": f"Service {svc_name!r} lacks logging.options.max-size cap.",
            })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "service_count": len(services),
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "health_score": _score(findings),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the WSL2 compose auditor."""
    args = arguments or {}
    if name == "audit_compose_spec":
        return audit_compose_spec(services=args["services"])
    if name == "audit_volume_mounts":
        return audit_volume_mounts(services=args["services"])
    if name == "detect_port_clashes":
        return detect_port_clashes(services=args["services"])
    if name == "suggest_volume_optimizations":
        return suggest_volume_optimizations(services=args["services"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WSL2 Container Compose & Volume Perf Audit")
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
