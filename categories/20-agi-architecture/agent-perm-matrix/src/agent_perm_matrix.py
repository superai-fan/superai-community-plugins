"""Multi-agent RBAC role inheritance, toxic-combo, and HITL permission-matrix auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-agent-perm-matrix"

CRITICAL_SCOPES = frozenset({"proc:spawn", "secret:read", "policy:write", "fs:delete"})
TOXIC_COMBOS: list[tuple[frozenset[str], str, str]] = [
    (frozenset({"secret:read", "net:egress"}), "CREDENTIAL_AND_EGRESS", "critical"),
    (frozenset({"secret:read", "ext:webhook"}), "CREDENTIAL_AND_WEBHOOK", "critical"),
    (frozenset({"fs:read", "net:egress", "fs:write"}), "READ_WRITE_EXFIL", "high"),
    (frozenset({"db:read", "ext:webhook"}), "DATA_EXPORT_RISK", "high"),
    (frozenset({"policy:write", "proc:spawn"}), "SELF_MODIFY_AND_EXEC", "critical"),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_matrix",
        "description": "Audit multi-agent RBAC roles and tools for cycles, wildcards, toxic combos, and missing HITL gates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "roles": {"type": "array", "items": {"type": "object"}},
                "tools": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["roles", "tools"],
        },
    },
    {
        "name": "check_access",
        "description": "Check whether an agent role may invoke a target tool and whether HITL approval is required.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "roles": {"type": "array", "items": {"type": "object"}},
                "tools": {"type": "array", "items": {"type": "object"}},
                "role": {"type": "string"},
                "tool": {"type": "string"},
            },
            "required": ["roles", "tools", "role", "tool"],
        },
    },
    {
        "name": "diff_matrices",
        "description": "Compare baseline and candidate RBAC matrices to detect permission expansion.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_roles": {"type": "array", "items": {"type": "object"}},
                "candidate_roles": {"type": "array", "items": {"type": "object"}},
                "tools": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["baseline_roles", "candidate_roles", "tools"],
        },
    },
    {
        "name": "render_matrix_md",
        "description": "Render effective role permissions as a Markdown summary table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "roles": {"type": "array", "items": {"type": "object"}},
                "tools": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["roles", "tools"],
        },
    },
]


def _resolve_roles(roles: list[dict[str, Any]], tools: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], list[dict[str, str]]]:
    if not isinstance(roles, list) or not roles:
        raise ValueError("roles must be a non-empty list")
    if not isinstance(tools, list):
        raise ValueError("tools must be a list")

    role_map = {str(r["name"]): r for r in roles}
    tool_map = {str(t["name"]): t for t in tools}
    issues: list[dict[str, str]] = []
    resolved: dict[str, dict[str, Any]] = {}
    visiting: set[str] = set()

    def resolve(name: str) -> tuple[set[str], set[str], set[str]]:
        if name in resolved:
            entry = resolved[name]
            return set(entry["tools"]), set(entry["scopes"]), set(entry["hitl_tools"])
        if name in visiting:
            issues.append({"severity": "error", "code": "INHERITANCE_CYCLE", "role": name, "message": f"Role inheritance cycle detected at '{name}'."})
            return set(), set(), set()
        if name not in role_map:
            issues.append({"severity": "error", "code": "UNKNOWN_PARENT_ROLE", "role": name, "message": f"Inherited role '{name}' is undefined."})
            return set(), set(), set()

        visiting.add(name)
        role = role_map[name]
        eff_tools = {str(t) for t in role.get("tools", [])}
        eff_hitl = {str(t) for t in role.get("hitl_required", [])}
        for parent in role.get("inherits", []):
            pt, _, ph = resolve(str(parent))
            eff_tools.update(pt)
            eff_hitl.update(ph)
        denied = {str(t) for t in role.get("denied_tools", [])}
        eff_tools -= denied
        visiting.discard(name)

        eff_scopes: set[str] = set()
        for tname in eff_tools:
            if tname == "*":
                eff_scopes.add("*")
                continue
            tinfo = tool_map.get(tname)
            if tinfo is None:
                issues.append({"severity": "warning", "code": "UNKNOWN_TOOL_REF", "role": name, "message": f"Role '{name}' grants unknown tool '{tname}'."})
                continue
            for sc in tinfo.get("scopes", []):
                eff_scopes.add(str(sc))
            if tinfo.get("requires_hitl"):
                eff_hitl.add(tname)

        resolved[name] = {
            "role": name,
            "tools": sorted(eff_tools),
            "scopes": sorted(eff_scopes),
            "hitl_tools": sorted(eff_hitl & eff_tools),
        }
        return eff_tools, eff_scopes, eff_hitl & eff_tools

    for rname in sorted(role_map.keys()):
        resolve(rname)

    return resolved, issues


def audit_matrix(roles: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit an RBAC matrix for inheritance cycles, wildcards, toxic combos, and missing HITL gates."""
    resolved, issues = _resolve_roles(roles, tools)
    tool_map = {str(t["name"]): t for t in tools}

    for rname, info in sorted(resolved.items()):
        scopes = set(info["scopes"])
        tools_set = set(info["tools"])
        hitl_set = set(info["hitl_tools"])

        if "*" in tools_set or "*" in scopes:
            issues.append({"severity": "error", "code": "WILDCARD_GRANT", "role": rname, "message": f"Role '{rname}' uses wildcard permission grant."})

        for combo, code, sev in TOXIC_COMBOS:
            if combo.issubset(scopes):
                issues.append({"severity": sev, "code": code, "role": rname, "message": f"Role '{rname}' combines toxic scopes {sorted(combo)}."})

        for tname in sorted(tools_set):
            tinfo = tool_map.get(tname, {})
            tscopes = set(str(s) for s in tinfo.get("scopes", []))
            if (tscopes & CRITICAL_SCOPES) and tname not in hitl_set:
                issues.append({"severity": "warning", "code": "MISSING_HITL_GATE", "role": rname, "message": f"Critical tool '{tname}' granted to '{rname}' lacks HITL approval gate."})

    errors = sum(1 for i in issues if i["severity"] in {"error", "critical"})
    warnings = len(issues) - errors
    return {
        "plugin_id": PLUGIN_ID,
        "role_count": len(resolved),
        "tool_count": len(tools),
        "compliant": errors == 0,
        "error_count": errors,
        "warning_count": warnings,
        "effective_roles": resolved,
        "issues": issues,
    }


def check_access(roles: list[dict[str, Any]], tools: list[dict[str, Any]], role: str, tool: str) -> dict[str, Any]:
    """Evaluate whether a role may invoke a specific tool."""
    resolved, _ = _resolve_roles(roles, tools)
    if role not in resolved:
        return {"plugin_id": PLUGIN_ID, "role": role, "tool": tool, "allowed": False, "reason": "unknown_role"}
    info = resolved[role]
    allowed = tool in info["tools"] or "*" in info["tools"]
    requires_hitl = tool in info["hitl_tools"]
    return {
        "plugin_id": PLUGIN_ID,
        "role": role,
        "tool": tool,
        "allowed": allowed,
        "requires_hitl": requires_hitl if allowed else False,
        "reason": "granted" if allowed else "not_granted",
    }


def diff_matrices(
    baseline_roles: list[dict[str, Any]],
    candidate_roles: list[dict[str, Any]],
    tools: list[dict[str, Any]],
) -> dict[str, Any]:
    """Detect permission expansions between baseline and candidate role matrices."""
    base_res, _ = _resolve_roles(baseline_roles, tools)
    cand_res, _ = _resolve_roles(candidate_roles, tools)
    changes = []
    for rname in sorted(set(base_res.keys()) | set(cand_res.keys())):
        bt = set(base_res.get(rname, {}).get("tools", []))
        ct = set(cand_res.get(rname, {}).get("tools", []))
        added = sorted(ct - bt)
        removed = sorted(bt - ct)
        if added or removed:
            changes.append({"role": rname, "added_tools": added, "removed_tools": removed})
    expansions = sum(len(c["added_tools"]) for c in changes)
    return {
        "plugin_id": PLUGIN_ID,
        "changed_roles": len(changes),
        "total_added_grants": expansions,
        "verdict": "review_required" if expansions > 0 else "approved",
        "changes": changes,
    }


def render_matrix_md(roles: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
    """Render effective role permissions as a Markdown table."""
    resolved, _ = _resolve_roles(roles, tools)
    lines = [
        "| Role | Effective Tools | Scopes | HITL Required |",
        "| --- | --- | --- | --- |",
    ]
    for rname, info in sorted(resolved.items()):
        t_str = ", ".join(info["tools"]) or "-"
        s_str = ", ".join(info["scopes"]) or "-"
        h_str = ", ".join(info["hitl_tools"]) or "-"
        lines.append(f"| `{rname}` | {t_str} | {s_str} | {h_str} |")
    return {"plugin_id": PLUGIN_ID, "row_count": len(resolved), "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_matrix":
        return audit_matrix(roles=args["roles"], tools=args["tools"])
    if name == "check_access":
        return check_access(roles=args["roles"], tools=args["tools"], role=args["role"], tool=args["tool"])
    if name == "diff_matrices":
        return diff_matrices(baseline_roles=args["baseline_roles"], candidate_roles=args["candidate_roles"], tools=args["tools"])
    if name == "render_matrix_md":
        return render_matrix_md(roles=args["roles"], tools=args["tools"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Multi-Agent RBAC & Tool Permission Matrix CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
