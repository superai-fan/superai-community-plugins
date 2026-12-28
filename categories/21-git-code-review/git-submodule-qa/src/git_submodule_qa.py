"""Git Submodule & Pinning Hygiene Auditor (git-submodule-qa).

Pure Python 3.12 stdlib implementation providing:
- .gitmodules config parser
- Transport security (HTTPS vs HTTP/git://), path collision, and nesting depth checks
- Immutable 40-char hex commit-SHA pinning verifier
- Combined Markdown submodule governance report renderer
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-git-submodule-qa"

_SECTION_RE = r'^\[submodule\s+"([^"]+)"\]$'
_KV_RE = r"^\s*([A-Za-z][A-Za-z0-9_-]*)\s*=\s*(.+)$"
_HEX40_RE = r"^[0-9a-fA-F]{40}$"


def parse_gitmodules(gitmodules_text: str) -> dict[str, Any]:
    """Parse .gitmodules INI text into structured submodule records."""
    if not isinstance(gitmodules_text, str):
        raise ValueError("'gitmodules_text' must be a string.")

    modules: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for line_no, raw in enumerate(gitmodules_text.replace("\r\n", "\n").split("\n"), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith(("#", ";")):
            continue
        sec_m = re.match(_SECTION_RE, stripped)
        if sec_m:
            if current is not None:
                modules.append(current)
            current = {
                "name": sec_m.group(1).strip(),
                "line": line_no,
                "path": "",
                "url": "",
                "branch": "",
                "shallow": False,
                "ignore": "",
            }
            continue
        kv_m = re.match(_KV_RE, raw)
        if kv_m and current is not None:
            key = kv_m.group(1).strip().lower()
            val = kv_m.group(2).strip()
            if key == "shallow":
                current["shallow"] = val.lower() in {"true", "1", "yes"}
            else:
                current[key] = val

    if current is not None:
        modules.append(current)

    return {
        "submodule_count": len(modules),
        "submodules": modules,
    }


def _path_depth(path: str) -> int:
    clean = path.replace("\\", "/").strip("/")
    return len([p for p in clean.split("/") if p]) if clean else 0


def audit_submodule_hygiene(
    gitmodules_text: str,
    max_path_depth: int = 4,
    allow_floating_branch: bool = False,
) -> dict[str, Any]:
    """Audit submodule definitions for HTTPS policy, duplicates, nesting, and branch drift."""
    parsed = parse_gitmodules(gitmodules_text)
    findings: list[dict[str, str]] = []
    seen_paths: dict[str, str] = {}
    seen_names: set[str] = set()

    for mod in parsed["submodules"]:
        name = mod["name"]
        path = mod["path"].replace("\\", "/").strip()
        url = mod["url"].strip()
        branch = mod["branch"].strip()

        if name in seen_names:
            findings.append({"submodule": name, "rule": "duplicate_name", "severity": "error", "detail": f"Duplicate submodule section '{name}'."})
        seen_names.add(name)

        if not path:
            findings.append({"submodule": name, "rule": "missing_path", "severity": "error", "detail": "Submodule is missing 'path'."})
        else:
            if path in seen_paths:
                findings.append({"submodule": name, "rule": "duplicate_path", "severity": "error", "detail": f"Path '{path}' collides with '{seen_paths[path]}'."})
            seen_paths[path] = name
            if ".." in path.split("/") or path.startswith("/"):
                findings.append({"submodule": name, "rule": "unsafe_path", "severity": "error", "detail": f"Submodule path '{path}' escapes repository root."})
            depth = _path_depth(path)
            if depth > max_path_depth:
                findings.append({"submodule": name, "rule": "deep_nesting", "severity": "warning", "detail": f"Path depth {depth} exceeds max {max_path_depth}."})

        if not url:
            findings.append({"submodule": name, "rule": "missing_url", "severity": "error", "detail": "Submodule is missing 'url'."})
        elif url.lower().startswith(("http://", "git://")):
            findings.append({"submodule": name, "rule": "insecure_transport", "severity": "error", "detail": f"Insecure scheme in '{url}'; use https:// instead."})
        elif url.startswith("../"):
            findings.append({"submodule": name, "rule": "relative_url", "severity": "info", "detail": "Relative URL couples submodule hosting layout to parent repo."})

        if branch and not allow_floating_branch:
            findings.append({"submodule": name, "rule": "floating_branch_tracking", "severity": "warning", "detail": f"Tracking branch '{branch}' risks non-reproducible updates."})

        if mod.get("ignore"):
            findings.append({"submodule": name, "rule": "ignore_dirty_masked", "severity": "info", "detail": f"Submodule sets ignore={mod['ignore']}; local drift may be hidden."})

    err_count = sum(1 for f in findings if f["severity"] == "error")
    warn_count = sum(1 for f in findings if f["severity"] == "warning")
    return {
        "submodule_count": parsed["submodule_count"],
        "passed": err_count == 0,
        "error_count": err_count,
        "warning_count": warn_count,
        "findings": findings,
    }


def verify_commit_pins(
    gitmodules_text: str,
    pinned_shas: dict[str, str],
) -> dict[str, Any]:
    """Verify each configured submodule is pinned to a valid 40-char hex commit SHA."""
    if not isinstance(pinned_shas, dict):
        raise ValueError("'pinned_shas' must be a mapping of submodule name/path -> commit SHA.")
    parsed = parse_gitmodules(gitmodules_text)
    unpinned: list[dict[str, str]] = []
    pinned_ok: list[str] = []

    for mod in parsed["submodules"]:
        name = mod["name"]
        path = mod["path"]
        sha = str(pinned_shas.get(name, pinned_shas.get(path, ""))).strip()
        if not sha:
            unpinned.append({"submodule": name, "path": path, "reason": "No commit SHA provided."})
        elif not re.fullmatch(_HEX40_RE, sha):
            unpinned.append({"submodule": name, "path": path, "reason": f"Value '{sha}' is not a 40-char hex commit SHA."})
        else:
            pinned_ok.append(name)

    return {
        "submodule_count": parsed["submodule_count"],
        "pinned_count": len(pinned_ok),
        "unpinned_count": len(unpinned),
        "all_pinned": len(unpinned) == 0,
        "pinned": pinned_ok,
        "unpinned": unpinned,
    }


def render_submodule_report(
    gitmodules_text: str,
    pinned_shas: dict[str, str] | None = None,
    max_path_depth: int = 4,
) -> dict[str, Any]:
    """Render a combined Markdown report covering submodule hygiene and commit pinning."""
    hygiene = audit_submodule_hygiene(gitmodules_text, max_path_depth=max_path_depth)
    pins = verify_commit_pins(gitmodules_text, pinned_shas or {}) if pinned_shas is not None else None
    passed = hygiene["passed"] and (pins["all_pinned"] if pins is not None else True)

    lines = [
        f"## Git Submodule QA — `{'PASS' if passed else 'FAIL'}`",
        "",
        f"- **Submodules**: {hygiene['submodule_count']} | **Errors**: {hygiene['error_count']} | **Warnings**: {hygiene['warning_count']}",
    ]
    if pins is not None:
        lines.append(f"- **Commit Pinning**: `{pins['pinned_count']}/{pins['submodule_count']}` pinned")
    if hygiene["findings"]:
        lines.extend(["", "### Hygiene Findings"])
        for f in hygiene["findings"]:
            lines.append(f"- [{f['severity'].upper()}] `{f['submodule']}` (`{f['rule']}`): {f['detail']}")
    if pins and pins["unpinned"]:
        lines.extend(["", "### Unpinned Submodules"])
        for u in pins["unpinned"]:
            lines.append(f"- `{u['submodule']}`: {u['reason']}")

    return {
        "passed": passed,
        "hygiene": hygiene,
        "pins": pins,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_gitmodules",
        "description": "Parse .gitmodules INI text into structured submodule entries.",
        "inputSchema": {
            "type": "object",
            "properties": {"gitmodules_text": {"type": "string"}},
            "required": ["gitmodules_text"],
        },
    },
    {
        "name": "audit_submodule_hygiene",
        "description": "Audit submodule URLs, duplicates, unsafe paths, nesting depth, and branch tracking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "gitmodules_text": {"type": "string"},
                "max_path_depth": {"type": "integer", "default": 4},
                "allow_floating_branch": {"type": "boolean", "default": False},
            },
            "required": ["gitmodules_text"],
        },
    },
    {
        "name": "verify_commit_pins",
        "description": "Verify each submodule is pinned to a 40-char hex commit SHA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "gitmodules_text": {"type": "string"},
                "pinned_shas": {"type": "object"},
            },
            "required": ["gitmodules_text", "pinned_shas"],
        },
    },
    {
        "name": "render_submodule_report",
        "description": "Render a combined Markdown report covering submodule hygiene and commit pinning.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "gitmodules_text": {"type": "string"},
                "pinned_shas": {"type": ["object", "null"]},
                "max_path_depth": {"type": "integer", "default": 4},
            },
            "required": ["gitmodules_text"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "parse_gitmodules":
        return parse_gitmodules(gitmodules_text=args["gitmodules_text"])
    if name == "audit_submodule_hygiene":
        return audit_submodule_hygiene(
            gitmodules_text=args["gitmodules_text"],
            max_path_depth=int(args.get("max_path_depth", 4)),
            allow_floating_branch=bool(args.get("allow_floating_branch", False)),
        )
    if name == "verify_commit_pins":
        return verify_commit_pins(
            gitmodules_text=args["gitmodules_text"],
            pinned_shas=args["pinned_shas"],
        )
    if name == "render_submodule_report":
        return render_submodule_report(
            gitmodules_text=args["gitmodules_text"],
            pinned_shas=args.get("pinned_shas"),
            max_path_depth=int(args.get("max_path_depth", 4)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Git Submodule & Pinning Hygiene Auditor MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
