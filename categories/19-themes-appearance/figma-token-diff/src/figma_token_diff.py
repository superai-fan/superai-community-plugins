"""Design Token Version Diff & Migration Mapper.

Clean-room pure Python 3.12 stdlib engine comparing v1 vs v2 W3C DTCG design
token trees, detecting probable renames, computing SemVer impact, and emitting
CSS custom-property codemod migration maps.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-figma-token-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_tokens",
        "description": "Diff two W3C DTCG token trees and classify added, removed, renamed, changed, and type-changed tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "v1": {"type": "object", "description": "Previous DTCG token tree."},
                "v2": {"type": "object", "description": "New DTCG token tree."},
                "detect_renames": {"type": "boolean", "description": "Match removed and added tokens sharing identical type and value (default true)."},
            },
            "required": ["v1", "v2"],
        },
    },
    {
        "name": "build_css_codemod",
        "description": "Build a CSS variable rename map from a token diff and optionally rewrite CSS text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "v1": {"type": "object"},
                "v2": {"type": "object"},
                "css": {"type": "string", "description": "Optional CSS snippet to rewrite with renamed variables."},
                "extra_renames": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                    "description": "Explicit token path renames (old.path -> new.path).",
                },
            },
            "required": ["v1", "v2"],
        },
    },
    {
        "name": "render_migration_md",
        "description": "Render a Markdown migration report from a v1 vs v2 DTCG token diff.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "v1": {"type": "object"},
                "v2": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["v1", "v2"],
        },
    },
    {
        "name": "summarize_token_tree",
        "description": "Summarize a DTCG token tree by group, $type distribution, and alias count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
            },
            "required": ["tokens"],
        },
    },
]


def _flatten(tree: dict[str, Any], prefix: tuple[str, ...] = (), inherited_type: str | None = None) -> dict[str, dict[str, Any]]:
    if not isinstance(tree, dict):
        raise ValueError("Token tree must be a JSON object.")
    result: dict[str, dict[str, Any]] = {}
    group_type = tree.get("$type") if isinstance(tree.get("$type"), str) else inherited_type
    for key, val in tree.items():
        if key.startswith("$"):
            continue
        path = (*prefix, str(key))
        if isinstance(val, dict) and "$value" in val:
            tok_type = val.get("$type") if isinstance(val.get("$type"), str) else group_type
            result[".".join(path)] = {
                "path": ".".join(path),
                "type": tok_type or "unknown",
                "value": val["$value"],
                "description": val.get("$description", ""),
            }
        elif isinstance(val, dict):
            result.update(_flatten(val, prefix=path, inherited_type=group_type))
    return result


def _value_signature(tok_type: str, value: Any) -> str:
    return f"{tok_type}::{json.dumps(value, sort_keys=True, ensure_ascii=False)}"


def _path_to_css_var(path: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", path.lower().replace(".", "-")).strip("-")
    return f"--{slug}"


def _norm_val_for_compare(value: Any) -> str:
    if isinstance(value, str):
        return value.strip().lower()
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def diff_tokens(
    v1: dict[str, Any],
    v2: dict[str, Any],
    detect_renames: bool = True,
) -> dict[str, Any]:
    """Compare two DTCG token trees with rename detection and SemVer impact."""
    flat1 = _flatten(v1)
    flat2 = _flatten(v2)
    keys1 = set(flat1.keys())
    keys2 = set(flat2.keys())

    raw_removed = sorted(keys1 - keys2)
    raw_added = sorted(keys2 - keys1)
    renames: list[dict[str, Any]] = []

    if detect_renames and raw_removed and raw_added:
        added_by_sig: dict[str, list[str]] = {}
        for add_key in raw_added:
            entry = flat2[add_key]
            sig = _value_signature(entry["type"], _norm_val_for_compare(entry["value"]))
            added_by_sig.setdefault(sig, []).append(add_key)

        matched_removed: set[str] = set()
        matched_added: set[str] = set()
        for rem_key in raw_removed:
            entry = flat1[rem_key]
            sig = _value_signature(entry["type"], _norm_val_for_compare(entry["value"]))
            candidates = [k for k in added_by_sig.get(sig, []) if k not in matched_added]
            if len(candidates) == 1:
                new_key = candidates[0]
                matched_removed.add(rem_key)
                matched_added.add(new_key)
                renames.append({
                    "old_path": rem_key,
                    "new_path": new_key,
                    "old_var": _path_to_css_var(rem_key),
                    "new_var": _path_to_css_var(new_key),
                    "type": entry["type"],
                    "value": entry["value"],
                })
        removed = [k for k in raw_removed if k not in matched_removed]
        added = [k for k in raw_added if k not in matched_added]
    else:
        removed = raw_removed
        added = raw_added

    changed: list[dict[str, Any]] = []
    type_changed: list[dict[str, Any]] = []
    for key in sorted(keys1 & keys2):
        e1, e2 = flat1[key], flat2[key]
        if _norm_val_for_compare(e1["value"]) != _norm_val_for_compare(e2["value"]):
            changed.append({
                "path": key,
                "var": _path_to_css_var(key),
                "before": e1["value"],
                "after": e2["value"],
                "type": e2["type"],
            })
        if e1["type"] != e2["type"]:
            type_changed.append({
                "path": key,
                "var": _path_to_css_var(key),
                "before_type": e1["type"],
                "after_type": e2["type"],
            })

    if removed or type_changed:
        semver_impact = "major"
    elif added or renames:
        semver_impact = "minor"
    elif changed:
        semver_impact = "patch"
    else:
        semver_impact = "none"

    return {
        "semver_impact": semver_impact,
        "v1_count": len(flat1),
        "v2_count": len(flat2),
        "added": [{"path": k, "var": _path_to_css_var(k), "type": flat2[k]["type"], "value": flat2[k]["value"]} for k in added],
        "removed": [{"path": k, "var": _path_to_css_var(k), "type": flat1[k]["type"], "value": flat1[k]["value"]} for k in removed],
        "renamed": renames,
        "changed": changed,
        "type_changed": type_changed,
    }


def build_css_codemod(
    v1: dict[str, Any],
    v2: dict[str, Any],
    css: str | None = None,
    extra_renames: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Generate a CSS variable rename map and optionally rewrite a CSS snippet."""
    report = diff_tokens(v1, v2, detect_renames=True)
    codemod: dict[str, str] = {item["old_var"]: item["new_var"] for item in report["renamed"]}
    if extra_renames:
        for old_p, new_p in extra_renames.items():
            old_var = old_p if old_p.startswith("--") else _path_to_css_var(old_p)
            new_var = new_p if new_p.startswith("--") else _path_to_css_var(new_p)
            codemod[old_var] = new_var

    result: dict[str, Any] = {
        "semver_impact": report["semver_impact"],
        "rename_count": len(codemod),
        "codemod_map": codemod,
    }
    if css is not None:
        replaced_count = 0

        def _sub_var(match: re.Match[str]) -> str:
            nonlocal replaced_count
            var_name = match.group(1)
            if var_name in codemod:
                replaced_count += 1
                return f"var({codemod[var_name]}"
            return match.group(0)

        rewritten = re.sub(r"var\(\s*(--[a-zA-Z0-9_-]+)", _sub_var, css)
        result["replacements"] = replaced_count
        result["css"] = rewritten
    return result


def render_migration_md(
    v1: dict[str, Any],
    v2: dict[str, Any],
    title: str = "Design Token Migration Guide",
) -> dict[str, Any]:
    """Render a concise Markdown migration guide for a token diff."""
    report = diff_tokens(v1, v2, detect_renames=True)
    lines = [
        f"# {title.strip() or 'Design Token Migration Guide'}",
        "",
        f"- **SemVer Impact**: `{report['semver_impact']}`",
        f"- **Token Count**: {report['v1_count']} -> {report['v2_count']}",
        f"- **Summary**: +{len(report['added'])} added / -{len(report['removed'])} removed / "
        f"{len(report['renamed'])} renamed / {len(report['changed'])} changed / {len(report['type_changed'])} type-changed",
        "",
    ]
    if report["renamed"]:
        lines.extend(["## Renamed Tokens", "", "| Old CSS Var | New CSS Var | Value |", "| --- | --- | --- |"])
        for item in report["renamed"]:
            lines.append(f"| `{item['old_var']}` | `{item['new_var']}` | `{item['value']}` |")
        lines.append("")
    if report["removed"]:
        lines.extend(["## Removed Tokens (Breaking)", ""])
        for item in report["removed"]:
            lines.append(f"- `{item['path']}` (`{item['var']}`)")
        lines.append("")
    if report["changed"]:
        lines.extend(["## Value Changes", "", "| Token | Before | After |", "| --- | --- | --- |"])
        for item in report["changed"]:
            lines.append(f"| `{item['path']}` | `{item['before']}` | `{item['after']}` |")
        lines.append("")
    if report["added"]:
        lines.extend(["## Added Tokens", ""])
        for item in report["added"]:
            lines.append(f"- `{item['path']}` (`{item['type']}` = `{item['value']}`)")
    return {
        "semver_impact": report["semver_impact"],
        "markdown": "\n".join(lines).strip(),
    }


def summarize_token_tree(tokens: dict[str, Any]) -> dict[str, Any]:
    """Summarize a single DTCG token tree by group, $type counts, and aliases."""
    flat = _flatten(tokens)
    groups: Counter[str] = Counter()
    types: Counter[str] = Counter()
    alias_count = 0
    for path, entry in flat.items():
        groups[path.split(".", 1)[0]] += 1
        types[entry["type"]] += 1
        val = entry["value"]
        if isinstance(val, str) and val.strip().startswith("{") and val.strip().endswith("}"):
            alias_count += 1
    return {
        "token_count": len(flat),
        "alias_count": alias_count,
        "groups": dict(sorted(groups.items())),
        "types": dict(sorted(types.items())),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "diff_tokens":
            data = diff_tokens(
                v1=args["v1"],
                v2=args["v2"],
                detect_renames=bool(args.get("detect_renames", True)),
            )
        elif name == "build_css_codemod":
            data = build_css_codemod(
                v1=args["v1"],
                v2=args["v2"],
                css=args.get("css"),
                extra_renames=args.get("extra_renames"),
            )
        elif name == "render_migration_md":
            data = render_migration_md(
                v1=args["v1"],
                v2=args["v2"],
                title=args.get("title", "Design Token Migration Guide"),
            )
        elif name == "summarize_token_tree":
            data = summarize_token_tree(tokens=args["tokens"])
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Design Token Version Diff & Migration Mapper CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}), file=sys.stderr)
        return 2
    if not isinstance(arguments, dict):
        print(json.dumps({"ok": False, "error": "--args must be a JSON object."}), file=sys.stderr)
        return 2

    response = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(response, indent=2, ensure_ascii=False))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
