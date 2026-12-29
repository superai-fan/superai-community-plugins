"""Dependency Constraint & Lockfile Drift Auditor (semver-compat-chk).

Pure Python 3.12 stdlib implementation providing:
- SemVer and PEP 440 version parser and comparator (including prereleases)
- Constraint expression matcher (^, ~, ~=, >=, <=, >, <, ==, !=, *)
- Multi-source constraint conflict / intersection detector
- Manifest-vs-lockfile drift auditor and unpinned/prerelease spec linter
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-semver-compat-chk"

_VER_RE = r"^v?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:[-._]?((?:alpha|beta|rc|dev|pre|a|b)[0-9A-Za-z.-]*|[A-Za-z][0-9A-Za-z.-]*))?$"
_CLAUSE_RE = r"^(>=|<=|!=|==|~=|===|>|<|\^|~|=)?\s*(.+)$"


def _parse_version(raw: str) -> tuple[int, int, int, int, str]:
    cleaned = str(raw).strip()
    if not cleaned:
        raise ValueError("Version string cannot be empty.")
    m = re.fullmatch(_VER_RE, cleaned, flags=re.IGNORECASE)
    if not m:
        raise ValueError(f"Invalid version string: {raw!r}")
    maj = int(m.group(1))
    min_v = int(m.group(2) or "0")
    pat = int(m.group(3) or "0")
    pre = (m.group(4) or "").lower()
    # stable sorts higher (1) than prerelease (0)
    is_stable = 0 if pre else 1
    return (maj, min_v, pat, is_stable, pre)


def _format_core(ver: tuple[int, int, int, int, str]) -> str:
    return f"{ver[0]}.{ver[1]}.{ver[2]}"


def _expand_clause(clause: str) -> list[tuple[str, tuple[int, int, int, int, str]]]:
    c = clause.strip()
    if not c or c == "*":
        return []
    m = re.fullmatch(_CLAUSE_RE, c)
    if not m:
        raise ValueError(f"Invalid constraint clause: {clause!r}")
    op = m.group(1) or "=="
    target_str = m.group(2).strip()
    if target_str == "*":
        return []
    ver = _parse_version(target_str)
    maj, min_v, pat, _, _ = ver

    if op == "^":
        if maj > 0:
            upper = (maj + 1, 0, 0, 0, "")
        elif min_v > 0:
            upper = (0, min_v + 1, 0, 0, "")
        else:
            upper = (0, 0, pat + 1, 0, "")
        return [(">=", ver), ("<", upper)]
    if op in {"~", "~="}:
        if op == "~=" and "." not in target_str.lstrip("v"):
            raise ValueError(f"PEP 440 ~= requires at least major.minor: {clause!r}")
        if target_str.count(".") >= 2 or op == "~":
            upper = (maj, min_v + 1, 0, 0, "")
        else:
            upper = (maj + 1, 0, 0, 0, "")
        return [(">=", ver), ("<", upper)]
    if op in {"=", "==="}:
        op = "=="
    return [(op, ver)]


def _parse_constraint(expr: str) -> list[tuple[str, tuple[int, int, int, int, str]]]:
    if not isinstance(expr, str):
        raise ValueError("Constraint expression must be a string.")
    comparators: list[tuple[str, tuple[int, int, int, int, str]]] = []
    for part in expr.split(","):
        if part.strip():
            comparators.extend(_expand_clause(part))
    return comparators


def _compare_one(ver: tuple[int, int, int, int, str], op: str, tgt: tuple[int, int, int, int, str]) -> bool:
    if op == "==":
        return ver == tgt
    if op == "!=":
        return ver != tgt
    if op == ">=":
        return ver >= tgt
    if op == "<=":
        return ver <= tgt
    if op == ">":
        return ver > tgt
    if op == "<":
        return ver < tgt
    raise ValueError(f"Unsupported operator: {op!r}")


def check_version_satisfies(version: str, constraint: str) -> dict[str, Any]:
    """Check whether a concrete version satisfies a SemVer/PEP 440 constraint."""
    ver = _parse_version(version)
    comps = _parse_constraint(constraint)
    failed: list[str] = []
    for op, tgt in comps:
        if not _compare_one(ver, op, tgt):
            failed.append(f"{op} {_format_core(tgt)}")
    return {
        "version": version.strip(),
        "constraint": constraint.strip(),
        "is_prerelease": ver[3] == 0,
        "satisfies": len(failed) == 0,
        "failed_clauses": failed,
    }


def _compute_bounds(
    comps: list[tuple[str, tuple[int, int, int, int, str]]]
) -> tuple[bool, tuple[int, int, int, int, str] | None, tuple[int, int, int, int, str] | None]:
    lower: tuple[str, tuple[int, int, int, int, str]] | None = None
    upper: tuple[str, tuple[int, int, int, int, str]] | None = None
    exact: tuple[int, int, int, int, str] | None = None
    excluded: set[tuple[int, int, int, int, str]] = set()

    for op, ver in comps:
        if op == "==":
            if exact is not None and exact != ver:
                return False, None, None
            exact = ver
        elif op == "!=":
            excluded.add(ver)
        elif op in {">=", ">"}:
            if lower is None or ver > lower[1] or (ver == lower[1] and op == ">"):
                lower = (op, ver)
        elif op in {"<=", "<"}:
            if upper is None or ver < upper[1] or (ver == upper[1] and op == "<"):
                upper = (op, ver)

    if exact is not None:
        if exact in excluded:
            return False, exact, exact
        if lower and not _compare_one(exact, lower[0], lower[1]):
            return False, exact, exact
        if upper and not _compare_one(exact, upper[0], upper[1]):
            return False, exact, exact
        return True, exact, exact

    if lower and upper:
        if lower[1] > upper[1]:
            return False, lower[1], upper[1]
        if lower[1] == upper[1] and (lower[0] == ">" or upper[0] == "<" or lower[1] in excluded):
            return False, lower[1], upper[1]

    return True, (lower[1] if lower else None), (upper[1] if upper else None)


def detect_constraint_conflicts(constraints_by_package: dict[str, list[str]]) -> dict[str, Any]:
    """Check whether multiple version constraints per package have a non-empty intersection."""
    if not isinstance(constraints_by_package, dict):
        raise ValueError("'constraints_by_package' must be a mapping of package -> list of constraints.")

    conflicts: list[dict[str, Any]] = []
    checked = 0
    for pkg in sorted(constraints_by_package):
        exprs = constraints_by_package[pkg]
        if not isinstance(exprs, list):
            raise ValueError(f"Constraints for '{pkg}' must be a list of strings.")
        all_comps: list[tuple[str, tuple[int, int, int, int, str]]] = []
        for expr in exprs:
            all_comps.extend(_parse_constraint(expr))
        ok, lo, hi = _compute_bounds(all_comps)
        checked += 1
        if not ok:
            conflicts.append(
                {
                    "package": pkg,
                    "constraints": exprs,
                    "reason": "Constraint bounds have no valid intersecting version.",
                    "lower_bound": _format_core(lo) if lo else None,
                    "upper_bound": _format_core(hi) if hi else None,
                }
            )

    return {
        "packages_checked": checked,
        "conflict_count": len(conflicts),
        "has_conflicts": bool(conflicts),
        "conflicts": conflicts,
    }


def lint_dependency_specs(dependencies: dict[str, str]) -> dict[str, Any]:
    """Lint manifest dependency constraints for wildcards, missing upper bounds, and prereleases."""
    if not isinstance(dependencies, dict):
        raise ValueError("'dependencies' must be a mapping of package -> constraint string.")

    findings: list[dict[str, str]] = []
    for pkg in sorted(dependencies):
        expr = str(dependencies[pkg]).strip()
        if not expr or expr == "*":
            findings.append(
                {"package": pkg, "rule": "unpinned_wildcard", "severity": "error", "detail": "Dependency has no version constraint."}
            )
            continue
        comps = _parse_constraint(expr)
        has_upper = any(op in {"<", "<=", "=="} for op, _ in comps)
        has_pre = any(ver[3] == 0 for _, ver in comps)
        if not has_upper:
            findings.append(
                {"package": pkg, "rule": "missing_upper_bound", "severity": "warning", "detail": f"Constraint '{expr}' lacks an upper bound."}
            )
        if has_pre:
            findings.append(
                {"package": pkg, "rule": "prerelease_constraint", "severity": "warning", "detail": f"Constraint '{expr}' references a prerelease version."}
            )

    return {
        "dependency_count": len(dependencies),
        "finding_count": len(findings),
        "findings": findings,
    }


def audit_lockfile_drift(
    manifest_deps: dict[str, str],
    lockfile_pins: dict[str, str],
    allow_prerelease: bool = False,
) -> dict[str, Any]:
    """Compare declared manifest constraints against resolved lockfile versions."""
    if not isinstance(manifest_deps, dict) or not isinstance(lockfile_pins, dict):
        raise ValueError("'manifest_deps' and 'lockfile_pins' must be JSON objects.")

    drifted: list[dict[str, Any]] = []
    missing_from_lock: list[str] = []
    prerelease_leaks: list[dict[str, str]] = []

    for pkg in sorted(manifest_deps):
        constraint = str(manifest_deps[pkg])
        if pkg not in lockfile_pins:
            missing_from_lock.append(pkg)
            continue
        pinned = str(lockfile_pins[pkg])
        res = check_version_satisfies(pinned, constraint)
        if not res["satisfies"]:
            drifted.append(
                {
                    "package": pkg,
                    "constraint": constraint,
                    "locked_version": pinned,
                    "failed_clauses": res["failed_clauses"],
                }
            )
        if res["is_prerelease"] and not allow_prerelease:
            prerelease_leaks.append({"package": pkg, "locked_version": pinned})

    in_sync = not drifted and not missing_from_lock and not prerelease_leaks
    return {
        "in_sync": in_sync,
        "manifest_count": len(manifest_deps),
        "lockfile_count": len(lockfile_pins),
        "drift_count": len(drifted),
        "missing_from_lock": missing_from_lock,
        "drifted": drifted,
        "prerelease_leaks": prerelease_leaks,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_version_satisfies",
        "description": "Check whether a concrete version satisfies a SemVer or PEP 440 constraint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "version": {"type": "string"},
                "constraint": {"type": "string"},
            },
            "required": ["version", "constraint"],
        },
    },
    {
        "name": "detect_constraint_conflicts",
        "description": "Detect incompatible version constraints across multiple manifests or packages.",
        "inputSchema": {
            "type": "object",
            "properties": {"constraints_by_package": {"type": "object"}},
            "required": ["constraints_by_package"],
        },
    },
    {
        "name": "lint_dependency_specs",
        "description": "Audit dependency declarations for wildcards, missing upper bounds, and prerelease leaks.",
        "inputSchema": {
            "type": "object",
            "properties": {"dependencies": {"type": "object"}},
            "required": ["dependencies"],
        },
    },
    {
        "name": "audit_lockfile_drift",
        "description": "Compare manifest constraints against lockfile pinned versions for drift or missing entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest_deps": {"type": "object"},
                "lockfile_pins": {"type": "object"},
                "allow_prerelease": {"type": "boolean", "default": False},
            },
            "required": ["manifest_deps", "lockfile_pins"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "check_version_satisfies":
        return check_version_satisfies(version=args["version"], constraint=args["constraint"])
    if name == "detect_constraint_conflicts":
        return detect_constraint_conflicts(constraints_by_package=args["constraints_by_package"])
    if name == "lint_dependency_specs":
        return lint_dependency_specs(dependencies=args["dependencies"])
    if name == "audit_lockfile_drift":
        return audit_lockfile_drift(
            manifest_deps=args["manifest_deps"],
            lockfile_pins=args["lockfile_pins"],
            allow_prerelease=bool(args.get("allow_prerelease", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Dependency Constraint & Lockfile Drift Auditor MCP plugin")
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
