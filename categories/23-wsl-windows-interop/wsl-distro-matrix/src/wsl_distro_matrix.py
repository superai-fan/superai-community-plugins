#!/usr/bin/env python3
"""Multi-Distro Toolchain & Runtime Parity Matrix (pure Python 3.12 stdlib).

Offline comparator for Python/Node/Git/Go/Rust toolchain versions across
WSL distros and host snapshots with policy validation and parity matrices.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-distro-matrix"

VERSION_RE = re.compile(r"^v?(\d+)(?:\.(\d+))?(?:\.(\d+))?")
CONSTRAINT_RE = re.compile(r"^(>=|<=|==|!=|>|<|~=|~|\^)?[ \t]*v?(\d+(?:\.\d+){0,2})$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compare_toolchains",
        "description": (
            "Compare tool and runtime versions across host and WSL distro snapshots, "
            "flagging missing entries and major/minor/patch skew."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshots": {
                    "type": "object",
                    "additionalProperties": {"type": "object"},
                },
            },
            "required": ["snapshots"],
        },
    },
    {
        "name": "check_version_policy",
        "description": (
            "Validate each distro/host snapshot against declarative SemVer-style "
            "version policy constraints (>=, <=, ==, ^, ~)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshots": {
                    "type": "object",
                    "additionalProperties": {"type": "object"},
                },
                "policy": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                },
            },
            "required": ["snapshots", "policy"],
        },
    },
    {
        "name": "build_parity_matrix",
        "description": (
            "Render a sorted cross-distro toolchain parity table in markdown, "
            "json, or csv format."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshots": {
                    "type": "object",
                    "additionalProperties": {"type": "object"},
                },
                "output_format": {
                    "type": "string",
                    "enum": ["markdown", "json", "csv"],
                    "default": "markdown",
                },
            },
            "required": ["snapshots"],
        },
    },
    {
        "name": "suggest_upgrade_plan",
        "description": (
            "Compare snapshots against a baseline environment and emit prioritized "
            "install/upgrade/align actions."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshots": {
                    "type": "object",
                    "additionalProperties": {"type": "object"},
                },
                "baseline": {"type": "string"},
            },
            "required": ["snapshots"],
        },
    },
]


def _parse_ver(raw: str | None) -> tuple[int, int, int] | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    m = VERSION_RE.match(text)
    if not m:
        return None
    major = int(m.group(1))
    minor = int(m.group(2) or 0)
    patch = int(m.group(3) or 0)
    return (major, minor, patch)


def _check_constraint(ver: tuple[int, int, int], spec: str) -> bool:
    m = CONSTRAINT_RE.match(spec.strip())
    if not m:
        raise ValueError(f"Invalid version constraint: {spec!r}")
    op = m.group(1) or "=="
    target = _parse_ver(m.group(2))
    if target is None:
        raise ValueError(f"Invalid constraint version: {spec!r}")
    if op == "==":
        return ver == target
    if op == "!=":
        return ver != target
    if op == ">=":
        return ver >= target
    if op == "<=":
        return ver <= target
    if op == ">":
        return ver > target
    if op == "<":
        return ver < target
    if op == "^":
        return ver >= target and ver[0] == target[0]
    if op in ("~", "~="):
        return ver >= target and ver[0] == target[0] and ver[1] == target[1]
    return False


def _collect_tools(snapshots: dict[str, dict[str, str]]) -> tuple[list[str], list[str]]:
    if not isinstance(snapshots, dict) or not snapshots:
        raise ValueError("snapshots must be a non-empty mapping of env -> {tool: version}")
    envs = sorted(str(e) for e in snapshots)
    tools: set[str] = set()
    for env in envs:
        mapping = snapshots[env]
        if not isinstance(mapping, dict):
            raise ValueError(f"snapshot for {env!r} must be an object")
        for tool in mapping:
            tools.add(str(tool).strip().lower())
    return envs, sorted(tools)


def _lookup_tool_ver(mapping: dict[str, str], tool_lower: str) -> str | None:
    for k, v in mapping.items():
        if str(k).strip().lower() == tool_lower:
            return str(v).strip()
    return None


def compare_toolchains(snapshots: dict[str, dict[str, str]]) -> dict[str, Any]:
    """Compare runtime/tool versions across snapshots and report skew."""
    envs, tools = _collect_tools(snapshots)
    findings: list[dict[str, Any]] = []
    aligned_count = 0

    for tool in tools:
        raw_by_env: dict[str, str | None] = {}
        parsed_vals: list[tuple[int, int, int]] = []
        missing_envs: list[str] = []

        for env in envs:
            raw = _lookup_tool_ver(snapshots[env], tool)
            raw_by_env[env] = raw
            pv = _parse_ver(raw)
            if pv is None:
                missing_envs.append(env)
            else:
                parsed_vals.append(pv)

        skew_level = "none"
        if missing_envs:
            skew_level = "missing"
            findings.append({
                "tool": tool,
                "severity": "error",
                "skew_level": skew_level,
                "missing_in": missing_envs,
                "versions": raw_by_env,
                "message": f"Tool {tool!r} is missing or unparseable in {missing_envs}.",
            })
        elif len(set(parsed_vals)) > 1:
            majors = {v[0] for v in parsed_vals}
            minors = {(v[0], v[1]) for v in parsed_vals}
            if len(majors) > 1:
                skew_level = "major"
                sev = "error"
            elif len(minors) > 1:
                skew_level = "minor"
                sev = "warning"
            else:
                skew_level = "patch"
                sev = "info"
            findings.append({
                "tool": tool,
                "severity": sev,
                "skew_level": skew_level,
                "versions": raw_by_env,
                "message": f"Tool {tool!r} has {skew_level} version skew across environments.",
            })
        else:
            aligned_count += 1

    parity_score = round((aligned_count / len(tools)) * 100.0, 1) if tools else 100.0
    return {
        "env_count": len(envs),
        "tool_count": len(tools),
        "aligned_count": aligned_count,
        "parity_score": parity_score,
        "findings": findings,
    }


def check_version_policy(
    snapshots: dict[str, dict[str, str]],
    policy: dict[str, str],
) -> dict[str, Any]:
    """Validate every snapshot against declarative version constraints."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be a mapping of tool -> constraint")
    envs, _ = _collect_tools(snapshots)
    violations: list[dict[str, str]] = []

    for env in envs:
        for tool, constraint in sorted(policy.items()):
            tkey = str(tool).strip().lower()
            raw = _lookup_tool_ver(snapshots[env], tkey)
            pv = _parse_ver(raw)
            if pv is None:
                violations.append({
                    "env": env,
                    "tool": tkey,
                    "constraint": str(constraint),
                    "observed": raw or "missing",
                    "reason": "missing_or_invalid_version",
                })
                continue
            if not _check_constraint(pv, str(constraint)):
                violations.append({
                    "env": env,
                    "tool": tkey,
                    "constraint": str(constraint),
                    "observed": raw or "",
                    "reason": "constraint_not_met",
                })

    return {
        "compliant": len(violations) == 0,
        "env_count": len(envs),
        "policy_rule_count": len(policy),
        "violation_count": len(violations),
        "violations": violations,
    }


def build_parity_matrix(
    snapshots: dict[str, dict[str, str]],
    output_format: str = "markdown",
) -> dict[str, Any]:
    """Render a cross-distro parity table in markdown, json, or csv."""
    if output_format not in ("markdown", "json", "csv"):
        raise ValueError(f"Unsupported output_format: {output_format}")
    envs, tools = _collect_tools(snapshots)
    rows: list[dict[str, Any]] = []
    for tool in tools:
        vals = {env: (_lookup_tool_ver(snapshots[env], tool) or "-") for env in envs}
        parsed = {_parse_ver(v) for v in vals.values() if v != "-"}
        aligned = len(parsed) == 1 and "-" not in vals.values()
        rows.append({"tool": tool, "versions": vals, "aligned": aligned})

    if output_format == "markdown":
        header = "| Tool | " + " | ".join(envs) + " | Status |"
        divider = "| --- | " + " | ".join(["---"] * len(envs)) + " | --- |"
        body = [
            f"| {r['tool']} | "
            + " | ".join(r["versions"][e] for e in envs)
            + f" | {'ok' if r['aligned'] else 'skew'} |"
            for r in rows
        ]
        rendered = "\n".join([header, divider, *body]) + "\n"
    elif output_format == "csv":
        header = ",".join(["tool", *envs, "status"])
        body = [
            ",".join([r["tool"], *[r["versions"][e] for e in envs], "ok" if r["aligned"] else "skew"])
            for r in rows
        ]
        rendered = "\n".join([header, *body]) + "\n"
    else:
        rendered = json.dumps({"envs": envs, "rows": rows}, indent=2, ensure_ascii=False)

    return {
        "output_format": output_format,
        "env_count": len(envs),
        "tool_count": len(tools),
        "rendered": rendered,
    }


def suggest_upgrade_plan(
    snapshots: dict[str, dict[str, str]],
    baseline: str | None = None,
) -> dict[str, Any]:
    """Generate prioritized install/upgrade steps relative to a baseline env."""
    envs, tools = _collect_tools(snapshots)
    base_env = baseline if baseline in snapshots else envs[0]
    actions: list[dict[str, Any]] = []

    for tool in tools:
        base_raw = _lookup_tool_ver(snapshots[base_env], tool)
        base_ver = _parse_ver(base_raw)
        if base_ver is None:
            continue
        for env in envs:
            if env == base_env:
                continue
            cur_raw = _lookup_tool_ver(snapshots[env], tool)
            cur_ver = _parse_ver(cur_raw)
            if cur_ver is None:
                actions.append({
                    "priority": "high",
                    "env": env,
                    "tool": tool,
                    "action": "install",
                    "current": None,
                    "target": base_raw,
                })
            elif cur_ver < base_ver:
                priority = "high" if cur_ver[0] < base_ver[0] else ("medium" if cur_ver[1] < base_ver[1] else "low")
                actions.append({
                    "priority": priority,
                    "env": env,
                    "tool": tool,
                    "action": "upgrade",
                    "current": cur_raw,
                    "target": base_raw,
                })
            elif cur_ver > base_ver:
                actions.append({
                    "priority": "low",
                    "env": env,
                    "tool": tool,
                    "action": "align_baseline_or_pin",
                    "current": cur_raw,
                    "target": base_raw,
                })

    order = {"high": 0, "medium": 1, "low": 2}
    actions.sort(key=lambda a: (order[a["priority"]], a["env"], a["tool"]))
    return {
        "baseline": base_env,
        "action_count": len(actions),
        "actions": actions,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the distro toolchain matrix."""
    args = arguments or {}
    if name == "compare_toolchains":
        return compare_toolchains(snapshots=args["snapshots"])
    if name == "check_version_policy":
        return check_version_policy(
            snapshots=args["snapshots"],
            policy=args["policy"],
        )
    if name == "build_parity_matrix":
        return build_parity_matrix(
            snapshots=args["snapshots"],
            output_format=args.get("output_format", "markdown"),
        )
    if name == "suggest_upgrade_plan":
        return suggest_upgrade_plan(
            snapshots=args["snapshots"],
            baseline=args.get("baseline"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Distro Toolchain & Runtime Parity Matrix")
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
