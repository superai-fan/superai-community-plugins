"""Pure-stdlib plugin TOOL_SPEC and handler-envelope ABI compatibility checker."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-abi-checker"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_tool_spec_abi",
        "description": "Diff v1 vs v2 TOOL_SPEC lists to classify breaking and non-breaking ABI changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_spec": {"type": "array", "items": {"type": "object"}},
                "new_spec": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["old_spec", "new_spec"],
        },
    },
    {
        "name": "check_envelope_contract",
        "description": "Validate sample handle_tool response envelopes against the SuperAI contract.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["responses"],
        },
    },
    {
        "name": "compute_semver_impact",
        "description": "Compute recommended SemVer bump (major, minor, patch, none) from TOOL_SPEC diff.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_spec": {"type": "array", "items": {"type": "object"}},
                "new_spec": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["old_spec", "new_spec"],
        },
    },
    {
        "name": "audit_abi_stability",
        "description": "Check a single TOOL_SPEC list for schema stability anti-patterns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool_spec": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tool_spec"],
        },
    },
    {
        "name": "render_abi_report",
        "description": "Render a Markdown ABI compatibility and SemVer impact report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_spec": {"type": "array", "items": {"type": "object"}},
                "new_spec": {"type": "array", "items": {"type": "object"}},
                "plugin_name": {"type": "string"},
            },
            "required": ["old_spec", "new_spec"],
        },
    },
]


def _spec_map(spec: Any, label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(spec, list):
        raise ValueError(f"{label} must be a list of tool objects")
    out: dict[str, dict[str, Any]] = {}
    for entry in spec:
        if not isinstance(entry, dict) or not entry.get("name"):
            raise ValueError(f"{label} entries must be objects with 'name'")
        out[str(entry["name"]).strip()] = entry
    return out


def _type_set(schema: dict[str, Any]) -> set[str]:
    t = schema.get("type")
    if isinstance(t, str):
        return {t}
    if isinstance(t, list):
        return {str(x) for x in t}
    return set()


def diff_tool_spec_abi(old_spec: list[dict[str, Any]], new_spec: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare v1 vs v2 TOOL_SPEC lists for breaking and non-breaking ABI changes."""
    old_map = _spec_map(old_spec, "old_spec")
    new_map = _spec_map(new_spec, "new_spec")
    changes: list[dict[str, str]] = []

    for name in sorted(set(old_map) - set(new_map)):
        changes.append({"tool": name, "kind": "tool_removed", "severity": "breaking", "detail": f"Removed tool '{name}'"})
    for name in sorted(set(new_map) - set(old_map)):
        changes.append({"tool": name, "kind": "tool_added", "severity": "non_breaking", "detail": f"Added tool '{name}'"})

    for name in sorted(set(old_map) & set(new_map)):
        o_entry, n_entry = old_map[name], new_map[name]
        o_schema = o_entry.get("inputSchema") or {}
        n_schema = n_entry.get("inputSchema") or {}
        o_props = o_schema.get("properties") if isinstance(o_schema.get("properties"), dict) else {}
        n_props = n_schema.get("properties") if isinstance(n_schema.get("properties"), dict) else {}
        o_req = set(str(k) for k in (o_schema.get("required") or []))
        n_req = set(str(k) for k in (n_schema.get("required") or []))

        for req_key in sorted(n_req - o_req):
            changes.append({"tool": name, "kind": "required_param_added", "severity": "breaking", "detail": f"Param '{req_key}' became required"})
        for req_key in sorted(o_req - n_req):
            changes.append({"tool": name, "kind": "required_param_relaxed", "severity": "non_breaking", "detail": f"Param '{req_key}' became optional"})
        for prop in sorted(set(o_props) - set(n_props)):
            changes.append({"tool": name, "kind": "param_removed", "severity": "breaking", "detail": f"Removed param '{prop}'"})
        for prop in sorted(set(n_props) - set(o_props)):
            if prop not in n_req:
                changes.append({"tool": name, "kind": "optional_param_added", "severity": "non_breaking", "detail": f"Added optional param '{prop}'"})

        for prop in sorted(set(o_props) & set(n_props)):
            op, np = o_props[prop], n_props[prop]
            if not isinstance(op, dict) or not isinstance(np, dict):
                continue
            ot, nt = _type_set(op), _type_set(np)
            if ot and nt and (ot - nt):
                changes.append({
                    "tool": name,
                    "kind": "param_type_narrowed",
                    "severity": "breaking",
                    "detail": f"Param '{prop}' dropped type(s): {sorted(ot - nt)}",
                })
            elif ot and nt and (nt - ot):
                changes.append({
                    "tool": name,
                    "kind": "param_type_widened",
                    "severity": "non_breaking",
                    "detail": f"Param '{prop}' added type(s): {sorted(nt - ot)}",
                })
            if isinstance(op.get("enum"), list) and isinstance(np.get("enum"), list):
                dropped = [v for v in op["enum"] if v not in np["enum"]]
                if dropped:
                    changes.append({
                        "tool": name,
                        "kind": "enum_value_removed",
                        "severity": "breaking",
                        "detail": f"Param '{prop}' removed enum value(s): {dropped}",
                    })

        if str(o_entry.get("description", "")) != str(n_entry.get("description", "")):
            changes.append({"tool": name, "kind": "description_updated", "severity": "patch", "detail": "Updated tool description"})

    breaking = sum(1 for c in changes if c["severity"] == "breaking")
    non_breaking = sum(1 for c in changes if c["severity"] == "non_breaking")
    patch_only = sum(1 for c in changes if c["severity"] == "patch")
    return {
        "compatible": breaking == 0,
        "breaking_count": breaking,
        "non_breaking_count": non_breaking,
        "patch_count": patch_only,
        "changes": changes,
    }


def check_envelope_contract(responses: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate sample handle_tool response envelopes."""
    if not isinstance(responses, list) or not responses:
        raise ValueError("responses must be a non-empty list of response dicts")
    violations: list[dict[str, Any]] = []
    valid_count = 0

    for idx, resp in enumerate(responses):
        if not isinstance(resp, dict):
            violations.append({"index": idx, "reason": "response_not_object"})
            continue
        ok = resp.get("ok")
        if not isinstance(ok, bool):
            violations.append({"index": idx, "reason": "missing_or_non_bool_ok"})
            continue
        if ok:
            missing = [k for k in ("plugin_id", "tool", "result") if k not in resp]
            if missing:
                violations.append({"index": idx, "reason": f"success_missing:{','.join(missing)}"})
                continue
        else:
            if not isinstance(resp.get("error"), str) or not resp["error"].strip():
                violations.append({"index": idx, "reason": "error_missing_message"})
                continue
        valid_count += 1

    return {
        "valid": len(violations) == 0,
        "total": len(responses),
        "valid_count": valid_count,
        "violations": violations,
    }


def compute_semver_impact(old_spec: list[dict[str, Any]], new_spec: list[dict[str, Any]]) -> dict[str, Any]:
    """Recommend SemVer bump based on TOOL_SPEC ABI diff."""
    diff = diff_tool_spec_abi(old_spec, new_spec)
    if diff["breaking_count"] > 0:
        bump = "major"
        reason = f"{diff['breaking_count']} breaking ABI change(s) detected"
    elif diff["non_breaking_count"] > 0:
        bump = "minor"
        reason = f"{diff['non_breaking_count']} backwards-compatible addition(s)/relaxation(s)"
    elif diff["patch_count"] > 0:
        bump = "patch"
        reason = f"{diff['patch_count']} metadata/description update(s)"
    else:
        bump = "none"
        reason = "No ABI changes detected"
    return {
        "recommended_bump": bump,
        "reason": reason,
        "diff": diff,
    }


def audit_abi_stability(tool_spec: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit a single TOOL_SPEC for stability anti-patterns."""
    mapping = _spec_map(tool_spec, "tool_spec")
    findings: list[dict[str, str]] = []
    for name, entry in sorted(mapping.items()):
        if not str(entry.get("description", "")).strip():
            findings.append({"tool": name, "kind": "missing_description", "detail": "Tool lacks description"})
        schema = entry.get("inputSchema")
        if not isinstance(schema, dict) or schema.get("type") != "object":
            findings.append({"tool": name, "kind": "non_object_input", "detail": "inputSchema should be type 'object'"})
            continue
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        for p_name, p_def in sorted(props.items()):
            if not isinstance(p_def, dict) or "type" not in p_def:
                findings.append({"tool": name, "kind": "untyped_param", "detail": f"Param '{p_name}' omits explicit type"})
    return {
        "stable": len(findings) == 0,
        "tool_count": len(mapping),
        "finding_count": len(findings),
        "findings": findings,
    }


def render_abi_report(
    old_spec: list[dict[str, Any]],
    new_spec: list[dict[str, Any]],
    plugin_name: str = "plugin",
) -> dict[str, Any]:
    """Render Markdown ABI compatibility and SemVer report."""
    impact = compute_semver_impact(old_spec, new_spec)
    diff = impact["diff"]
    lines = [
        f"# ABI Compatibility Report: {plugin_name}",
        "",
        f"- Recommended SemVer Bump: **`{impact['recommended_bump']}`** ({impact['reason']})",
        f"- Breaking: {diff['breaking_count']} | Non-breaking: {diff['non_breaking_count']} | Patch: {diff['patch_count']}",
        "",
    ]
    if diff["changes"]:
        lines.append("| Tool | Severity | Kind | Detail |")
        lines.append("| --- | --- | --- | --- |")
        for ch in diff["changes"]:
            lines.append(f"| `{ch['tool']}` | `{ch['severity']}` | `{ch['kind']}` | {ch['detail']} |")
    else:
        lines.append("_No ABI changes detected._")
    return {
        "plugin_name": plugin_name,
        "recommended_bump": impact["recommended_bump"],
        "compatible": diff["compatible"],
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "diff_tool_spec_abi":
            res = diff_tool_spec_abi(args["old_spec"], args["new_spec"])
        elif tool_name == "check_envelope_contract":
            res = check_envelope_contract(args["responses"])
        elif tool_name == "compute_semver_impact":
            res = compute_semver_impact(args["old_spec"], args["new_spec"])
        elif tool_name == "audit_abi_stability":
            res = audit_abi_stability(args["tool_spec"])
        elif tool_name == "render_abi_report":
            res = render_abi_report(
                args["old_spec"],
                args["new_spec"],
                plugin_name=str(args.get("plugin_name", "plugin")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Plugin TOOL_SPEC ABI compatibility checker")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
