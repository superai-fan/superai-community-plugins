"""Multi-version OpenAPI compatibility matrix, diff, and deprecation sunset tracker."""

from __future__ import annotations

import argparse
from datetime import date
import json
import sys
from typing import Any

PLUGIN_ID = "superai-api-version-diff"

_METHODS = ("get", "post", "put", "patch", "delete", "head", "options")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_version_matrix",
        "description": "Build a support matrix (active, deprecated, absent) across multiple OpenAPI versions.",
        "inputSchema": {
            "type": "object",
            "properties": {"versions": {"type": "object"}},
            "required": ["versions"],
        },
    },
    {
        "name": "diff_two_versions",
        "description": "Compare two OpenAPI versions flagging added/removed endpoints, deprecations, and param drops.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_spec": {"type": "object"},
                "new_spec": {"type": "object"},
                "old_label": {"type": "string"},
                "new_label": {"type": "string"},
            },
            "required": ["old_spec", "new_spec"],
        },
    },
    {
        "name": "audit_deprecation_sunset",
        "description": "Track deprecated endpoints and compute days remaining until x-sunset dates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "versions": {"type": "object"},
                "as_of": {"type": "string"},
            },
            "required": ["versions"],
        },
    },
    {
        "name": "render_version_matrix_markdown",
        "description": "Render a Markdown multi-version OpenAPI compatibility matrix and migration notes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "versions": {"type": "object"},
                "as_of": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["versions"],
        },
    },
]


def _extract_ops(spec: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if not isinstance(spec, dict):
        raise ValueError("OpenAPI spec must be a dict")
    ops: dict[str, dict[str, Any]] = {}
    for route, item in (spec.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        for method in _METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            key = f"{method.upper()} {route}"
            params = {}
            for p in op.get("parameters") or []:
                if isinstance(p, dict) and p.get("name"):
                    pname = str(p["name"]).strip()
                    params[pname] = bool(p.get("required", False))
            ops[key] = {
                "deprecated": bool(op.get("deprecated", False)),
                "sunset": str(op.get("x-sunset") or "").strip(),
                "replacement": str(op.get("x-replacement") or "").strip(),
                "params": params,
            }
    return ops


def build_version_matrix(versions: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Construct a support status matrix across named API versions."""
    if not isinstance(versions, dict) or not versions:
        raise ValueError("versions must be a non-empty dict")
    ver_names = list(versions.keys())
    parsed = {vn: _extract_ops(versions[vn]) for vn in ver_names}
    all_ops = sorted({op_id for ops in parsed.values() for op_id in ops.keys()})

    rows: list[dict[str, Any]] = []
    for op_id in all_ops:
        statuses: dict[str, str] = {}
        for vn in ver_names:
            info = parsed[vn].get(op_id)
            if info is None:
                statuses[vn] = "absent"
            elif info["deprecated"]:
                statuses[vn] = "deprecated"
            else:
                statuses[vn] = "active"
        rows.append({"operation": op_id, "statuses": statuses})

    return {
        "versions": ver_names,
        "operation_count": len(all_ops),
        "matrix": rows,
    }


def diff_two_versions(
    old_spec: dict[str, Any],
    new_spec: dict[str, Any],
    old_label: str = "v1",
    new_label: str = "v2",
) -> dict[str, Any]:
    """Diff two OpenAPI specs highlighting breaking removals and deprecations."""
    old_ops = _extract_ops(old_spec)
    new_ops = _extract_ops(new_spec)

    added = sorted(set(new_ops) - set(old_ops))
    removed = sorted(set(old_ops) - set(new_ops))
    newly_deprecated: list[str] = []
    param_changes: list[dict[str, Any]] = []

    for op_id in sorted(set(old_ops) & set(new_ops)):
        o, n = old_ops[op_id], new_ops[op_id]
        if not o["deprecated"] and n["deprecated"]:
            newly_deprecated.append(op_id)
        dropped_params = sorted(set(o["params"]) - set(n["params"]))
        new_required = sorted(p for p, req in n["params"].items() if req and not o["params"].get(p, False))
        if dropped_params or new_required:
            param_changes.append(
                {
                    "operation": op_id,
                    "dropped_params": dropped_params,
                    "new_required_params": new_required,
                }
            )

    breaking_count = len(removed) + sum(len(c["dropped_params"]) + len(c["new_required_params"]) for c in param_changes)
    return {
        "from_version": old_label,
        "to_version": new_label,
        "added_operations": added,
        "removed_operations": removed,
        "newly_deprecated": newly_deprecated,
        "param_changes": param_changes,
        "breaking_change_count": breaking_count,
    }


def audit_deprecation_sunset(
    versions: dict[str, dict[str, Any]],
    as_of: str = "2026-12-26",
) -> dict[str, Any]:
    """Check deprecated operations across versions for sunset countdowns."""
    if not isinstance(versions, dict) or not versions:
        raise ValueError("versions must be a non-empty dict")
    ref_day = date.fromisoformat(as_of.strip())
    items: list[dict[str, Any]] = []
    overdue = 0
    missing_sunset = 0

    for vn, spec in versions.items():
        for op_id, info in sorted(_extract_ops(spec).items()):
            if not info["deprecated"]:
                continue
            sunset = info["sunset"]
            days_left: int | None = None
            status = "missing_sunset"
            if sunset:
                try:
                    sd = date.fromisoformat(sunset)
                    days_left = (sd - ref_day).days
                    status = "past_sunset" if days_left < 0 else "scheduled"
                    if days_left < 0:
                        overdue += 1
                except ValueError:
                    status = "invalid_sunset_date"
                    missing_sunset += 1
            else:
                missing_sunset += 1
            items.append(
                {
                    "version": vn,
                    "operation": op_id,
                    "sunset": sunset or None,
                    "days_remaining": days_left,
                    "status": status,
                    "replacement": info["replacement"] or None,
                }
            )

    return {
        "as_of": as_of,
        "deprecated_count": len(items),
        "overdue_count": overdue,
        "missing_sunset_count": missing_sunset,
        "deprecations": items,
    }


def render_version_matrix_markdown(
    versions: dict[str, dict[str, Any]],
    as_of: str = "2026-12-26",
    title: str = "API Multi-Version Compatibility Matrix",
) -> dict[str, Any]:
    """Render a Markdown compatibility matrix and deprecation tracker."""
    mat = build_version_matrix(versions)
    deps = audit_deprecation_sunset(versions, as_of=as_of)
    ver_names = mat["versions"]

    lines = [
        f"# {title}",
        "",
        f"- **Versions:** {', '.join(ver_names)} | **Operations:** {mat['operation_count']} | **Deprecated:** {deps['deprecated_count']}",
        "",
        "| Operation | " + " | ".join(ver_names) + " |",
        "| --- | " + " | ".join(":---:" for _ in ver_names) + " |",
    ]
    for row in mat["matrix"]:
        marks = [row["statuses"][vn] for vn in ver_names]
        lines.append(f"| `{row['operation']}` | " + " | ".join(marks) + " |")

    if deps["deprecations"]:
        lines.extend(["", "## Deprecation Schedule", ""])
        for d in deps["deprecations"]:
            rem = f"{d['days_remaining']}d" if d["days_remaining"] is not None else "TBD"
            rep = f" -> `{d['replacement']}`" if d["replacement"] else ""
            lines.append(f"- `{d['version']}` `{d['operation']}` [{d['status']}, {rem}]{rep}")

    return {
        "operation_count": mat["operation_count"],
        "deprecated_count": deps["deprecated_count"],
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "build_version_matrix":
        return build_version_matrix(args.get("versions", {}))
    if name == "diff_two_versions":
        return diff_two_versions(
            args.get("old_spec", {}),
            args.get("new_spec", {}),
            old_label=str(args.get("old_label", "v1")),
            new_label=str(args.get("new_label", "v2")),
        )
    if name == "audit_deprecation_sunset":
        return audit_deprecation_sunset(args.get("versions", {}), as_of=str(args.get("as_of", "2026-12-26")))
    if name == "render_version_matrix_markdown":
        return render_version_matrix_markdown(
            args.get("versions", {}),
            as_of=str(args.get("as_of", "2026-12-26")),
            title=str(args.get("title", "API Multi-Version Compatibility Matrix")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-version OpenAPI diff CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
