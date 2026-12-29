"""Cross-OS Tool-Root & XDG Path Policy Map plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-path-env-map"

BS = chr(92)
WIN_DRIVE_RE = re.compile(r"^([A-Za-z]):/(.*)$")
WSL_MNT_RE = re.compile(r"^/mnt/([a-zA-Z])(?:/(.*))?$")
SAFE_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")
XDG_SLOTS: dict[str, tuple[str, str]] = {
    "config": ("XDG_CONFIG_HOME", "config"),
    "cache": ("XDG_CACHE_HOME", "cache"),
    "data": ("XDG_DATA_HOME", "local/share"),
    "state": ("XDG_STATE_HOME", "local/state"),
    "runtime": ("XDG_RUNTIME_DIR", "run"),
}
TOOL_SUBDIRS: dict[str, dict[str, str]] = {
    "node": {"cache": "npm-cache", "data": "npm-global"},
    "python": {"cache": "pip-cache", "data": "venvs"},
    "rust": {"cache": "cargo-cache", "data": "rustup"},
    "go": {"cache": "go-build", "data": "go-mod"},
    "pnpm": {"cache": "pnpm-store", "data": "pnpm-home"},
}
HIGH_IO_SLOTS = frozenset({"cache", "state", "runtime"})
TARGET_MODES = ("posix", "win_slash")
SEVERITY_PENALTY = {"error": 22, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "resolve_xdg_layout",
        "description": "Compute normalized XDG_* and optional per-app directory paths from a portable base_root.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_root": {
                    "type": "string",
                    "description": "Base directory root (e.g. /opt/xdg or e:/dev/xdg).",
                },
                "app_name": {
                    "type": "string",
                    "description": "Optional app slug appended beneath each XDG slot.",
                },
                "target": {
                    "type": "string",
                    "enum": ["posix", "win_slash"],
                    "description": "Output path format (default posix).",
                },
                "overrides": {
                    "type": "object",
                    "description": "Optional per-slot path overrides.",
                },
            },
            "required": ["base_root"],
        },
    },
    {
        "name": "audit_dir_policy",
        "description": "Audit logical directory mappings for collisions, nesting overlaps, DrvFs high-I/O caches, and relative paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dirs": {
                    "type": "object",
                    "description": "Mapping of slot name (config/cache/data/state/runtime) to directory path.",
                },
                "allow_drvfs_cache": {
                    "type": "boolean",
                    "description": "Downgrade DrvFs warnings on cache/state/runtime slots (default false).",
                },
            },
            "required": ["dirs"],
        },
    },
    {
        "name": "map_tool_roots",
        "description": "Map multiple developer tools onto isolated non-overlapping cache and data sub-trees.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_root": {
                    "type": "string",
                    "description": "Shared portable root directory.",
                },
                "tools": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of tool names (e.g. node, python, rust, go, pnpm).",
                },
                "target": {
                    "type": "string",
                    "enum": ["posix", "win_slash"],
                    "description": "Output path style (default posix).",
                },
            },
            "required": ["base_root", "tools"],
        },
    },
    {
        "name": "export_xdg_env_snippet",
        "description": "Render a quote-safe POSIX export snippet for XDG_* variables based on a base root.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_root": {
                    "type": "string",
                    "description": "Portable POSIX base root.",
                },
                "app_name": {
                    "type": "string",
                    "description": "Optional app slug.",
                },
                "include_runtime": {
                    "type": "boolean",
                    "description": "Include XDG_RUNTIME_DIR export (default false).",
                },
            },
            "required": ["base_root"],
        },
    },
]


def _normalize_root(raw: str, target: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("base_root must be a non-empty string")
    text = raw.strip().replace(BS, "/")
    text = re.sub(r"/+", "/", text)
    if target == "posix":
        m = WIN_DRIVE_RE.match(text)
        if m:
            drive = m.group(1).lower()
            rest = m.group(2).rstrip("/")
            return f"/mnt/{drive}/{rest}" if rest else f"/mnt/{drive}"
        return text.rstrip("/") or "/"
    m = WSL_MNT_RE.match(text)
    if m:
        drive = m.group(1).lower()
        rest = (m.group(2) or "").rstrip("/")
        return f"{drive}:/{rest}" if rest else f"{drive}:/"
    dm = WIN_DRIVE_RE.match(text)
    if dm:
        drive = dm.group(1).lower()
        rest = dm.group(2).rstrip("/")
        return f"{drive}:/{rest}" if rest else f"{drive}:/"
    return text.rstrip("/") or "/"


def _join(base: str, *parts: str) -> str:
    head = base.rstrip("/")
    tail = "/".join(p.strip("/") for p in parts if p and p.strip("/"))
    if not tail:
        return base
    return f"{head}/{tail}" if head else f"/{tail}"


def _canonical(path: str) -> str:
    norm = re.sub(r"/+", "/", path.strip().replace(BS, "/"))
    if len(norm) > 1 and not re.fullmatch(r"[A-Za-z]:/", norm):
        norm = norm.rstrip("/")
    if WIN_DRIVE_RE.match(norm) or WSL_MNT_RE.match(norm):
        return norm.lower()
    return norm


def _is_drvfs_or_host(path: str) -> bool:
    norm = path.strip().replace(BS, "/")
    return bool(WSL_MNT_RE.match(norm) or WIN_DRIVE_RE.match(norm))


def resolve_xdg_layout(
    base_root: str,
    app_name: str | None = None,
    target: str = "posix",
    overrides: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Compute XDG base dirs and optional app-scoped sub-directories."""
    mode = target.strip().lower() if isinstance(target, str) else ""
    if mode not in TARGET_MODES:
        raise ValueError(f"target must be one of {TARGET_MODES}")

    root = _normalize_root(base_root, mode)
    clean_app = ""
    if app_name is not None and str(app_name).strip():
        clean_app = str(app_name).strip().lower()
        if not SAFE_SLUG_RE.match(clean_app):
            raise ValueError(f"invalid app_name slug: {app_name}")

    override_map = overrides if isinstance(overrides, dict) else {}
    xdg_vars: dict[str, str] = {}
    slots: dict[str, str] = {}
    app_dirs: dict[str, str] = {}

    for slot, (env_name, rel_path) in XDG_SLOTS.items():
        if slot in override_map and isinstance(override_map[slot], str) and override_map[slot].strip():
            resolved = _normalize_root(override_map[slot], mode)
        else:
            resolved = _join(root, rel_path)
        slots[slot] = resolved
        xdg_vars[env_name] = resolved
        app_dirs[slot] = _join(resolved, clean_app) if clean_app else resolved

    audit = audit_dir_policy(slots)
    return {
        "base_root": root,
        "target": mode,
        "app_name": clean_app or None,
        "slots": slots,
        "app_dirs": app_dirs,
        "xdg_vars": xdg_vars,
        "policy_status": audit["status"],
        "policy_score": audit["score"],
    }


def audit_dir_policy(
    dirs: dict[str, str],
    allow_drvfs_cache: bool = False,
) -> dict[str, Any]:
    """Audit logical directory mappings for collisions, nesting, and DrvFs hazards."""
    if not isinstance(dirs, dict) or not dirs:
        raise ValueError("dirs must be a non-empty object")

    findings: list[dict[str, str]] = []
    canonical_items: list[tuple[str, str, str]] = []

    for slot, raw_path in sorted(dirs.items()):
        if not isinstance(slot, str) or not slot.strip():
            raise ValueError("slot names must be non-empty strings")
        if not isinstance(raw_path, str) or not raw_path.strip():
            findings.append(
                {
                    "code": "EMPTY_DIR_PATH",
                    "severity": "error",
                    "slot": slot,
                    "message": f"Slot '{slot}' has an empty directory path.",
                }
            )
            continue
        if BS in raw_path:
            findings.append(
                {
                    "code": "BACKSLASH_SEPARATOR",
                    "severity": "warning",
                    "slot": slot,
                    "message": f"Slot '{slot}' uses backslash separator; prefer forward slashes.",
                }
            )
        norm = raw_path.strip().replace(BS, "/")
        if not (norm.startswith("/") or WIN_DRIVE_RE.match(norm)):
            findings.append(
                {
                    "code": "RELATIVE_DIR_PATH",
                    "severity": "error",
                    "slot": slot,
                    "message": f"Slot '{slot}' path '{raw_path}' is relative instead of absolute.",
                }
            )
        if slot.lower() in HIGH_IO_SLOTS and _is_drvfs_or_host(norm):
            findings.append(
                {
                    "code": "HIGH_IO_ON_DRVFS",
                    "severity": "info" if allow_drvfs_cache else "warning",
                    "slot": slot,
                    "message": f"High-I/O slot '{slot}' points at DrvFs/host mount '{norm}'.",
                }
            )
        if norm.strip() == "/":
            findings.append(
                {
                    "code": "ROOT_DIR_ASSIGNED",
                    "severity": "error",
                    "slot": slot,
                    "message": f"Slot '{slot}' must not point to filesystem root '/'.",
                }
            )
        canonical_items.append((slot, norm, _canonical(norm)))

    by_canon: dict[str, str] = {}
    for slot, _norm, key in canonical_items:
        if key in by_canon:
            findings.append(
                {
                    "code": "DIR_COLLISION",
                    "severity": "error",
                    "slot": f"{by_canon[key]}:{slot}",
                    "message": f"Slots '{by_canon[key]}' and '{slot}' resolve to the same directory '{key}'.",
                }
            )
        else:
            by_canon[key] = slot

    for i, (slot_a, _na, key_a) in enumerate(canonical_items):
        for slot_b, _nb, key_b in canonical_items[i + 1 :]:
            if key_a == key_b:
                continue
            if key_b.startswith(key_a.rstrip("/") + "/") or key_a.startswith(key_b.rstrip("/") + "/"):
                findings.append(
                    {
                        "code": "NESTED_DIR_OVERLAP",
                        "severity": "warning",
                        "slot": f"{slot_a}:{slot_b}",
                        "message": f"Slots '{slot_a}' and '{slot_b}' are nested inside one another.",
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
        "slot_count": len(dirs),
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def map_tool_roots(
    base_root: str,
    tools: list[str],
    target: str = "posix",
) -> dict[str, Any]:
    """Map developer tools to non-overlapping cache and data sub-directories."""
    if not isinstance(tools, list) or not tools or not all(isinstance(t, str) and t.strip() for t in tools):
        raise ValueError("tools must be a non-empty list of strings")
    mode = target.strip().lower() if isinstance(target, str) else ""
    if mode not in TARGET_MODES:
        raise ValueError(f"target must be one of {TARGET_MODES}")

    root = _normalize_root(base_root, mode)
    tool_map: dict[str, dict[str, str]] = {}
    all_paths: dict[str, str] = {}

    for raw in tools:
        tool = raw.strip().lower()
        if not SAFE_SLUG_RE.match(tool):
            raise ValueError(f"invalid tool name: {raw}")
        if tool in tool_map:
            continue
        spec = TOOL_SUBDIRS.get(tool, {"cache": f"{tool}-cache", "data": f"{tool}-data"})
        cache_dir = _join(root, "cache", spec["cache"])
        data_dir = _join(root, "data", spec["data"])
        tool_map[tool] = {"cache": cache_dir, "data": data_dir}
        all_paths[f"{tool}.cache"] = cache_dir
        all_paths[f"{tool}.data"] = data_dir

    audit = audit_dir_policy(all_paths)
    return {
        "base_root": root,
        "target": mode,
        "tool_count": len(tool_map),
        "tools": tool_map,
        "collision_free": audit["counts"]["error"] == 0,
    }


def export_xdg_env_snippet(
    base_root: str,
    app_name: str | None = None,
    include_runtime: bool = False,
) -> dict[str, Any]:
    """Render a quote-safe POSIX export snippet for XDG directories."""
    layout = resolve_xdg_layout(base_root=base_root, app_name=app_name, target="posix")
    lines = ["# Portable XDG directory configuration"]
    exported: dict[str, str] = {}

    for slot, (env_name, _rel) in XDG_SLOTS.items():
        if slot == "runtime" and not include_runtime:
            continue
        val = layout["slots"][slot]
        exported[env_name] = val
        lines.append(f"export {env_name}={shlex.quote(val)}")
    if layout["app_name"]:
        app_key = re.sub(r"[^A-Za-z0-9]+", "_", layout["app_name"]).upper()
        for slot in ("config", "cache", "data", "state"):
            env_key = f"{app_key}_{slot.upper()}_DIR"
            val = layout["app_dirs"][slot]
            exported[env_key] = val
            lines.append(f"export {env_key}={shlex.quote(val)}")

    return {
        "app_name": layout["app_name"],
        "var_count": len(exported),
        "vars": exported,
        "snippet": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "resolve_xdg_layout":
        return resolve_xdg_layout(
            base_root=args["base_root"],
            app_name=args.get("app_name"),
            target=args.get("target", "posix"),
            overrides=args.get("overrides"),
        )
    if name == "audit_dir_policy":
        return audit_dir_policy(
            dirs=args["dirs"],
            allow_drvfs_cache=bool(args.get("allow_drvfs_cache", False)),
        )
    if name == "map_tool_roots":
        return map_tool_roots(
            base_root=args["base_root"],
            tools=args["tools"],
            target=args.get("target", "posix"),
        )
    if name == "export_xdg_env_snippet":
        return export_xdg_env_snippet(
            base_root=args["base_root"],
            app_name=args.get("app_name"),
            include_runtime=bool(args.get("include_runtime", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Tool-Root & XDG Path Policy Map CLI")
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
