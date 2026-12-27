#!/usr/bin/env python3
"""APT / Winget / Brew Package Parity Mapper (pure Python 3.12 stdlib).

Offline mapper and parity auditor translating dev-tool dependencies across
APT (WSL/Ubuntu/Debian), Winget (Windows), and Homebrew (macOS/Linux).
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-cross-os-pkg-map"

VALID_MANAGERS = ("apt", "winget", "brew")

BUILTIN_CATALOG: dict[str, dict[str, Any]] = {
    "git": {"apt": "git", "winget": "Git.Git", "brew": "git", "caveat": ""},
    "python": {"apt": "python3", "winget": "Python.Python.3.12", "brew": "python@3.12", "caveat": "On Debian/Ubuntu, binary is python3."},
    "node": {"apt": "nodejs", "winget": "OpenJS.NodeJS.LTS", "brew": "node@20", "caveat": "Prefer LTS version pinning."},
    "go": {"apt": "golang-go", "winget": "GoLang.Go", "brew": "go", "caveat": "Distro apt golang may lag latest minor."},
    "rust": {"apt": "rustc", "winget": "Rustlang.Rustup", "brew": "rustup", "caveat": "Prefer rustup for toolchain parity."},
    "jq": {"apt": "jq", "winget": "jqlang.jq", "brew": "jq", "caveat": ""},
    "ripgrep": {"apt": "ripgrep", "winget": "BurntSushi.ripgrep.MSVC", "brew": "ripgrep", "caveat": "Binary name is rg."},
    "fd": {"apt": "fd-find", "winget": "sharkdp.fd", "brew": "fd", "caveat": "On Debian/Ubuntu apt, binary is fdfind."},
    "fzf": {"apt": "fzf", "winget": "junegunn.fzf", "brew": "fzf", "caveat": ""},
    "bat": {"apt": "bat", "winget": "sharkdp.bat", "brew": "bat", "caveat": "On Debian/Ubuntu apt, binary is batcat."},
    "make": {"apt": "make", "winget": "GnuWin32.Make", "brew": "make", "caveat": "Homebrew ships GNU make as gmake."},
    "cmake": {"apt": "cmake", "winget": "Kitware.CMake", "brew": "cmake", "caveat": ""},
    "tmux": {"apt": "tmux", "winget": None, "brew": "tmux", "caveat": "Native Windows lacks tmux; use inside WSL."},
    "rsync": {"apt": "rsync", "winget": None, "brew": "rsync", "caveat": "Use rsync inside WSL or Linux."},
    "sqlite": {"apt": "sqlite3", "winget": "SQLite.SQLite", "brew": "sqlite", "caveat": ""},
    "unzip": {"apt": "unzip", "winget": "GnuWin32.UnZip", "brew": "unzip", "caveat": ""},
    "ffmpeg": {"apt": "ffmpeg", "winget": "Gyan.FFmpeg", "brew": "ffmpeg", "caveat": ""},
    "pandoc": {"apt": "pandoc", "winget": "JohnMacFarlane.Pandoc", "brew": "pandoc", "caveat": ""},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "map_packages",
        "description": (
            "Map logical developer tool names to APT, Winget, and Homebrew "
            "package identifiers with platform caveats."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "custom_map": {
                    "type": "object",
                    "default": {},
                },
            },
            "required": ["tools"],
        },
    },
    {
        "name": "audit_package_parity",
        "description": (
            "Audit a tool list for duplicates, unknown tools, and missing "
            "APT/Winget/Brew package coverage."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "custom_map": {
                    "type": "object",
                    "default": {},
                },
            },
            "required": ["tools"],
        },
    },
    {
        "name": "render_parity_table",
        "description": (
            "Render a cross-OS package parity matrix in markdown or json."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "output_format": {
                    "type": "string",
                    "enum": ["markdown", "json"],
                    "default": "markdown",
                },
                "custom_map": {
                    "type": "object",
                    "default": {},
                },
            },
            "required": ["tools"],
        },
    },
    {
        "name": "export_install_manifest",
        "description": (
            "Export a declarative install checklist for apt, winget, or brew."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "manager": {
                    "type": "string",
                    "enum": ["apt", "winget", "brew"],
                    "default": "apt",
                },
                "output_format": {
                    "type": "string",
                    "enum": ["json", "markdown"],
                    "default": "json",
                },
                "custom_map": {
                    "type": "object",
                    "default": {},
                },
            },
            "required": ["tools"],
        },
    },
]


def _merged_catalog(custom_map: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    catalog = {k: dict(v) for k, v in BUILTIN_CATALOG.items()}
    if isinstance(custom_map, dict):
        for k, v in custom_map.items():
            if isinstance(v, dict):
                key = str(k).strip().lower()
                catalog[key] = {
                    "apt": v.get("apt"),
                    "winget": v.get("winget"),
                    "brew": v.get("brew"),
                    "caveat": str(v.get("caveat", "")).strip(),
                }
    return catalog


def map_packages(
    tools: list[str],
    custom_map: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Translate logical tool names into APT, Winget, and Brew identifiers."""
    if not isinstance(tools, list):
        raise ValueError("tools must be a list of strings")

    catalog = _merged_catalog(custom_map)
    rows: list[dict[str, Any]] = []
    unmapped: list[str] = []

    for raw in tools:
        key = str(raw).strip().lower()
        if not key:
            continue
        spec = catalog.get(key)
        if spec is None:
            unmapped.append(key)
            rows.append({
                "tool": key,
                "found": False,
                "apt": None,
                "winget": None,
                "brew": None,
                "missing_managers": list(VALID_MANAGERS),
                "caveat": "Not in catalog; provide a custom_map entry.",
            })
            continue
        missing = [mgr for mgr in VALID_MANAGERS if not spec.get(mgr)]
        rows.append({
            "tool": key,
            "found": True,
            "apt": spec.get("apt"),
            "winget": spec.get("winget"),
            "brew": spec.get("brew"),
            "missing_managers": missing,
            "caveat": spec.get("caveat", ""),
        })

    return {
        "tool_count": len(rows),
        "mapped_count": len(rows) - len(unmapped),
        "unmapped_tools": unmapped,
        "mappings": rows,
    }


def audit_package_parity(
    tools: list[str],
    custom_map: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit tool list for duplicates, unknown tools, and missing platform coverage."""
    if not isinstance(tools, list):
        raise ValueError("tools must be a list of strings")

    findings: list[dict[str, Any]] = []
    seen: set[str] = set()
    dedup_tools: list[str] = []
    for raw in tools:
        key = str(raw).strip().lower()
        if not key:
            continue
        if key in seen:
            findings.append({
                "code": "DUPLICATE_TOOL",
                "severity": "warning",
                "tool": key,
                "message": f"Duplicate tool entry: {key!r}.",
            })
            continue
        seen.add(key)
        dedup_tools.append(key)

    mapped = map_packages(dedup_tools, custom_map=custom_map)
    full_parity = 0
    for row in mapped["mappings"]:
        if not row["found"]:
            findings.append({
                "code": "UNMAPPED_TOOL",
                "severity": "error",
                "tool": row["tool"],
                "message": f"Tool {row['tool']!r} has no mapping in catalog.",
            })
        elif row["missing_managers"]:
            findings.append({
                "code": "PARTIAL_PLATFORM_COVERAGE",
                "severity": "warning",
                "tool": row["tool"],
                "missing_managers": row["missing_managers"],
                "message": f"Tool {row['tool']!r} lacks packages for {row['missing_managers']}.",
            })
        else:
            full_parity += 1

    parity_pct = round((full_parity / len(dedup_tools)) * 100.0, 1) if dedup_tools else 100.0
    return {
        "unique_tool_count": len(dedup_tools),
        "full_parity_count": full_parity,
        "parity_pct": parity_pct,
        "valid": not any(f["severity"] == "error" for f in findings),
        "findings": findings,
    }


def render_parity_table(
    tools: list[str],
    output_format: str = "markdown",
    custom_map: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Export a cross-OS package parity matrix in markdown or json."""
    if output_format not in ("markdown", "json"):
        raise ValueError(f"Unsupported output_format: {output_format}")

    mapped = map_packages(tools, custom_map=custom_map)
    if output_format == "markdown":
        lines = [
            "| Tool | APT | Winget | Brew | Caveat |",
            "| --- | --- | --- | --- | --- |",
        ]
        for row in mapped["mappings"]:
            lines.append(
                f"| `{row['tool']}` | `{row['apt'] or '-'}` | "
                f"`{row['winget'] or '-'}` | `{row['brew'] or '-'}` | "
                f"{row['caveat'] or '-'} |"
            )
        rendered = "\n".join(lines) + "\n"
    else:
        rendered = json.dumps(mapped, indent=2, ensure_ascii=False)

    return {
        "output_format": output_format,
        "tool_count": mapped["tool_count"],
        "rendered": rendered,
    }


def export_install_manifest(
    tools: list[str],
    manager: str = "apt",
    output_format: str = "json",
    custom_map: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a declarative install manifest for a single package manager."""
    mgr = manager.strip().lower()
    if mgr not in VALID_MANAGERS:
        raise ValueError(f"Unsupported manager: {manager}")
    if output_format not in ("json", "markdown"):
        raise ValueError(f"Unsupported output_format: {output_format}")

    mapped = map_packages(tools, custom_map=custom_map)
    packages: list[str] = []
    skipped: list[str] = []
    for row in mapped["mappings"]:
        pkg = row.get(mgr)
        if pkg:
            packages.append(pkg)
        else:
            skipped.append(row["tool"])

    if output_format == "markdown":
        lines = [f"# {mgr.upper()} Install Checklist", ""]
        lines.extend(f"- [ ] `{p}`" for p in packages)
        if skipped:
            lines.extend(["", "## Unavailable on " + mgr, *[f"- {s}" for s in skipped]])
        rendered = "\n".join(lines) + "\n"
    else:
        rendered = json.dumps(
            {"manager": mgr, "packages": packages, "skipped": skipped},
            indent=2,
            ensure_ascii=False,
        )

    return {
        "manager": mgr,
        "package_count": len(packages),
        "skipped_count": len(skipped),
        "packages": packages,
        "skipped": skipped,
        "rendered": rendered,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the cross-OS package mapper."""
    args = arguments or {}
    if name == "map_packages":
        return map_packages(
            tools=args["tools"],
            custom_map=args.get("custom_map"),
        )
    if name == "audit_package_parity":
        return audit_package_parity(
            tools=args["tools"],
            custom_map=args.get("custom_map"),
        )
    if name == "render_parity_table":
        return render_parity_table(
            tools=args["tools"],
            output_format=args.get("output_format", "markdown"),
            custom_map=args.get("custom_map"),
        )
    if name == "export_install_manifest":
        return export_install_manifest(
            tools=args["tools"],
            manager=args.get("manager", "apt"),
            output_format=args.get("output_format", "json"),
            custom_map=args.get("custom_map"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="APT / Winget / Brew Package Parity Mapper")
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
