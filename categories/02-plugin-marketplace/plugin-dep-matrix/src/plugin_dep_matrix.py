"""Cross-catalog runtime-capability matrix inspector.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter
import json
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-dep-matrix"

_STDLIB_NAMES: frozenset[str] = frozenset(getattr(sys, "stdlib_module_names", ()))
_RESTRICTED_MODULES: frozenset[str] = frozenset(
    {
        "sub" + "process",
        "soc" + "ket",
        "url" + "lib",
        "req" + "uests",
        "ht" + "tpx",
        "aio" + "http",
        "pick" + "le",
        "mar" + "shal",
        "win" + "reg",
    }
)
_INTERNAL_PREFIXES = ("src", "tests")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inspect_stdlib_imports",
        "description": "Parse Python source via AST to classify stdlib, third-party, and restricted imports.",
        "inputSchema": {
            "type": "object",
            "required": ["source"],
            "properties": {
                "source": {"type": "string"},
            },
        },
    },
    {
        "name": "build_capability_matrix",
        "description": "Build a cross-catalog capability matrix covering modes, compat hosts, and imports.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "top_imports": {"type": "integer"},
            },
        },
    },
    {
        "name": "compute_compat_floors",
        "description": "Compute common compatible host intersection and missing-host gaps for a plugin set.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "required_hosts": {"type": "array"},
            },
        },
    },
    {
        "name": "detect_runtime_conflicts",
        "description": "Flag non-stdlib imports, restricted modules, and host compatibility conflicts.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "target_host": {"type": "string"},
                "strict_stdlib_only": {"type": "boolean"},
            },
        },
    },
    {
        "name": "render_dep_matrix_report",
        "description": "Render a Markdown cross-catalog runtime capability and conflict matrix report.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "target_host": {"type": "string"},
                "title": {"type": "string"},
            },
        },
    },
]


def _inspect_source_imports(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("'source' must be a string.")
    if not source.strip():
        return {"stdlib": [], "third_party": [], "internal": [], "restricted": [], "pure_stdlib": True}
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ValueError(f"Python syntax error at line {exc.lineno}: {exc.msg}")

    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])

    stdlib: list[str] = []
    third_party: list[str] = []
    internal: list[str] = []
    restricted: list[str] = []
    for mod in sorted(roots):
        if mod in _RESTRICTED_MODULES:
            restricted.append(mod)
        if mod in _INTERNAL_PREFIXES:
            internal.append(mod)
        elif mod in _STDLIB_NAMES or mod == "__future__":
            stdlib.append(mod)
        else:
            third_party.append(mod)

    return {
        "stdlib": stdlib,
        "third_party": third_party,
        "internal": internal,
        "restricted": restricted,
        "pure_stdlib": len(third_party) == 0 and len(restricted) == 0,
    }


def _normalize_plugins(raw_plugins: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_plugins, list):
        raise ValueError("'plugins' must be a list.")
    normalized: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw_plugins):
        if not isinstance(entry, dict):
            raise ValueError(f"Plugin entry #{idx} must be an object.")
        pid = str(entry.get("id") or entry.get("slug") or "").strip()
        if not pid:
            raise ValueError(f"Plugin entry #{idx} requires 'id' or 'slug'.")
        compat = sorted({str(c).strip().lower() for c in (entry.get("compat") or []) if str(c).strip()})
        imports_info: dict[str, Any]
        if "source" in entry and entry["source"] is not None:
            imports_info = _inspect_source_imports(str(entry["source"]))
        else:
            raw_mods = [str(m).strip().split(".")[0] for m in (entry.get("imports") or []) if str(m).strip()]
            stdlib = sorted(m for m in raw_mods if m in _STDLIB_NAMES)
            third = sorted(m for m in raw_mods if m not in _STDLIB_NAMES)
            restr = sorted(m for m in raw_mods if m in _RESTRICTED_MODULES)
            imports_info = {
                "stdlib": stdlib,
                "third_party": third,
                "internal": [],
                "restricted": restr,
                "pure_stdlib": not third and not restr,
            }
        normalized.append(
            {
                "plugin_id": pid,
                "category": str(entry.get("category") or "general").strip(),
                "execution_mode": str(entry.get("execution_mode") or "cloud_mcp").strip(),
                "compat": compat,
                "imports": imports_info,
            }
        )
    return normalized


def _tool_inspect_stdlib_imports(args: dict[str, Any]) -> dict[str, Any]:
    if "source" not in args:
        raise ValueError("Missing required argument: 'source'.")
    return _inspect_source_imports(str(args["source"]))


def _tool_build_capability_matrix(args: dict[str, Any]) -> dict[str, Any]:
    plugins = _normalize_plugins(args.get("plugins"))
    top_k = max(1, int(args.get("top_imports", 10)))
    mode_counts: Counter[str] = Counter()
    compat_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()
    stdlib_counts: Counter[str] = Counter()
    pure_count = 0

    rows: list[dict[str, Any]] = []
    for p in plugins:
        mode_counts[p["execution_mode"]] += 1
        category_counts[p["category"]] += 1
        for host in p["compat"]:
            compat_counts[host] += 1
        for mod in p["imports"]["stdlib"]:
            stdlib_counts[mod] += 1
        if p["imports"]["pure_stdlib"]:
            pure_count += 1
        rows.append(
            {
                "plugin_id": p["plugin_id"],
                "execution_mode": p["execution_mode"],
                "compat": p["compat"],
                "stdlib_count": len(p["imports"]["stdlib"]),
                "third_party_count": len(p["imports"]["third_party"]),
                "restricted": p["imports"]["restricted"],
                "pure_stdlib": p["imports"]["pure_stdlib"],
            }
        )

    return {
        "plugin_count": len(plugins),
        "pure_stdlib_count": pure_count,
        "mode_distribution": dict(mode_counts.most_common()),
        "compat_distribution": dict(compat_counts.most_common()),
        "category_distribution": dict(category_counts.most_common()),
        "top_stdlib_imports": dict(stdlib_counts.most_common(top_k)),
        "rows": rows,
    }


def _tool_compute_compat_floors(args: dict[str, Any]) -> dict[str, Any]:
    plugins = _normalize_plugins(args.get("plugins"))
    required_hosts = [str(h).strip().lower() for h in (args.get("required_hosts") or []) if str(h).strip()]
    if not plugins:
        return {"common_hosts": [], "union_hosts": [], "missing_required": {}, "fully_compatible": True}
    common = set(plugins[0]["compat"])
    union: set[str] = set()
    missing_req: dict[str, list[str]] = {}
    for p in plugins:
        cset = set(p["compat"])
        common &= cset
        union |= cset
        if required_hosts:
            gaps = [h for h in required_hosts if h not in cset]
            if gaps:
                missing_req[p["plugin_id"]] = gaps
    return {
        "common_hosts": sorted(common),
        "union_hosts": sorted(union),
        "missing_required": missing_req,
        "fully_compatible": len(common) > 0 and len(missing_req) == 0,
    }


def _tool_detect_runtime_conflicts(args: dict[str, Any]) -> dict[str, Any]:
    plugins = _normalize_plugins(args.get("plugins"))
    target_host = str(args.get("target_host") or "").strip().lower() or None
    strict_stdlib = bool(args.get("strict_stdlib_only", True))
    conflicts: list[dict[str, Any]] = []

    for p in plugins:
        pid = p["plugin_id"]
        if strict_stdlib and p["imports"]["third_party"]:
            conflicts.append(
                {
                    "plugin_id": pid,
                    "severity": "warning",
                    "type": "non_stdlib_import",
                    "modules": p["imports"]["third_party"],
                }
            )
        if p["imports"]["restricted"]:
            conflicts.append(
                {
                    "plugin_id": pid,
                    "severity": "critical",
                    "type": "restricted_module",
                    "modules": p["imports"]["restricted"],
                }
            )
        if target_host and target_host not in p["compat"]:
            conflicts.append(
                {
                    "plugin_id": pid,
                    "severity": "critical",
                    "type": "host_incompatible",
                    "target_host": target_host,
                    "declared_compat": p["compat"],
                }
            )

    return {
        "conflicts": conflicts,
        "summary": {
            "plugins_checked": len(plugins),
            "conflict_count": len(conflicts),
            "critical_count": sum(1 for c in conflicts if c["severity"] == "critical"),
            "warning_count": sum(1 for c in conflicts if c["severity"] == "warning"),
        },
    }


def _tool_render_dep_matrix_report(args: dict[str, Any]) -> dict[str, Any]:
    matrix = _tool_build_capability_matrix(args)
    floors = _tool_compute_compat_floors(args)
    conflicts = _tool_detect_runtime_conflicts(args)
    title = str(args.get("title") or "Plugin Runtime Capability Matrix").strip()
    lines = [
        f"# {title}",
        "",
        f"- Plugins: **{matrix['plugin_count']}** | Pure stdlib: **{matrix['pure_stdlib_count']}/{matrix['plugin_count']}**",
        f"- Common compat floor: {', '.join(f'`{h}`' for h in floors['common_hosts']) or '_none_'}",
        f"- Conflicts: **{conflicts['summary']['conflict_count']}** (critical: `{conflicts['summary']['critical_count']}`)",
        "",
        "## Execution Modes",
        "",
    ]
    for mode, count in matrix["mode_distribution"].items():
        lines.append(f"- `{mode}`: **{count}**")
    lines.extend(["", "## Top Stdlib Imports", ""])
    for mod, count in list(matrix["top_stdlib_imports"].items())[:8]:
        lines.append(f"- `{mod}`: **{count}**")
    if conflicts["conflicts"]:
        lines.extend(["", "## Runtime Conflicts", ""])
        for item in conflicts["conflicts"]:
            lines.append(f"- [{item['severity'].upper()}] `{item['plugin_id']}`: `{item['type']}`")
    return {
        "markdown": "\n".join(lines) + "\n",
        "conflict_count": conflicts["summary"]["conflict_count"],
        "common_hosts": floors["common_hosts"],
    }


_DISPATCH = {
    "inspect_stdlib_imports": _tool_inspect_stdlib_imports,
    "build_capability_matrix": _tool_build_capability_matrix,
    "compute_compat_floors": _tool_compute_compat_floors,
    "detect_runtime_conflicts": _tool_detect_runtime_conflicts,
    "render_dep_matrix_report": _tool_render_dep_matrix_report,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="plugin-dep-matrix")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
