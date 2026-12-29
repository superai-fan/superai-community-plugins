"""Runtime Env Doctor — offline runtime snapshot health & compatibility checker.

Pure Python 3.12 stdlib. Never invokes subprocesses or probes the host filesystem.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-runtime-env-doctor"

DEFAULT_MATRIX: dict[str, dict[str, Any]] = {
    "python": {
        "constraint": ">=3.10,<3.14",
        "advice": "Upgrade Python to a supported 3.10-3.13 release.",
    },
    "node": {
        "constraint": ">=18.0.0,<24.0.0",
        "advice": "Use an active Node.js LTS release (20.x or 22.x).",
    },
    "npm": {
        "constraint": ">=9.0.0",
        "advice": "Update npm to version 9 or newer.",
    },
    "pip": {
        "constraint": ">=23.0.0",
        "advice": "Upgrade pip using your active Python interpreter.",
    },
    "git": {
        "constraint": ">=2.35.0",
        "advice": "Upgrade Git to 2.35+ for modern security and worktree support.",
    },
    "pytest": {
        "constraint": ">=7.0.0",
        "advice": "Upgrade pytest to 7.x or 8.x for full Python 3.12 compatibility.",
    },
    "go": {
        "constraint": ">=1.21.0",
        "advice": "Upgrade Go toolchain to 1.21 or newer.",
    },
    "rust": {
        "constraint": ">=1.75.0",
        "advice": "Update Rust toolchain to 1.75+.",
    },
}

VERSION_RE = re.compile(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?")
CLAUSE_RE = re.compile(r"^(>=|<=|>|<|==|!=)\s*v?(\d+(?:\.\d+){0,2})$")
UTF8_TOKENS = frozenset({"utf-8", "utf8", "utf_8"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diagnose_runtime_snapshot",
        "description": "Validate tool versions in a runtime snapshot against the compatibility matrix and score overall health.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "runtimes": {
                    "type": "object",
                    "description": "Mapping of runtime name to version string (or null if missing).",
                },
                "requirements": {
                    "type": "object",
                    "description": "Optional custom constraint overrides (e.g. {'python': '>=3.11'}). ",
                },
                "required_tools": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of tools that are mandatory.",
                },
            },
            "required": ["runtimes"],
        },
    },
    {
        "name": "analyze_path_order",
        "description": "Analyze PATH entries for duplicates, empty segments, relative entries, and missing required entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path_value": {
                    "description": "PATH string or list of directory strings.",
                },
                "separator": {
                    "type": "string",
                    "enum": [":", ";"],
                },
                "expected_entries": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional entries expected to be present on PATH.",
                },
                "existing_entries": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional snapshot of directories known to exist.",
                },
            },
            "required": ["path_value"],
        },
    },
    {
        "name": "check_encoding_locale",
        "description": "Inspect encoding, locale, LANG, and timezone fields for UTF-8 and portability issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshot": {
                    "type": "object",
                    "description": "Locale snapshot with keys such as encoding, stdout_encoding, fs_encoding, locale, lang, tz.",
                },
            },
            "required": ["snapshot"],
        },
    },
]


def parse_version_tuple(raw: str) -> tuple[int, int, int] | None:
    """Extract a (major, minor, patch) tuple from a version string."""
    if not isinstance(raw, str):
        return None
    match = VERSION_RE.search(raw.strip())
    if not match:
        return None
    major = int(match.group(1))
    minor = int(match.group(2)) if match.group(2) is not None else 0
    patch = int(match.group(3)) if match.group(3) is not None else 0
    return (major, minor, patch)


def _eval_clause(ver: tuple[int, int, int], op: str, target: tuple[int, int, int]) -> bool:
    if op == ">=":
        return ver >= target
    if op == "<=":
        return ver <= target
    if op == ">":
        return ver > target
    if op == "<":
        return ver < target
    if op == "==":
        return ver == target
    if op == "!=":
        return ver != target
    return False


def check_constraint(version_str: str, constraint: str) -> tuple[bool, str]:
    """Evaluate a comma-separated version constraint against a version string."""
    ver = parse_version_tuple(version_str)
    if ver is None:
        return False, f"Unparseable version: {version_str!r}"
    for raw_clause in constraint.split(","):
        clause = raw_clause.strip()
        if not clause:
            continue
        m = CLAUSE_RE.match(clause)
        if not m:
            raise ValueError(f"Invalid version constraint clause: {clause!r}")
        op, target_str = m.group(1), m.group(2)
        target = parse_version_tuple(target_str)
        if target is None:
            raise ValueError(f"Invalid target version in clause: {clause!r}")
        if not _eval_clause(ver, op, target):
            return False, f"Version {ver[0]}.{ver[1]}.{ver[2]} fails {op}{target_str}"
    return True, "satisfies constraint"


def diagnose_runtimes(
    runtimes: dict[str, Any],
    requirements: dict[str, str] | None = None,
    required_tools: list[str] | None = None,
) -> dict[str, Any]:
    """Diagnose runtime versions and return a structured health report."""
    if not isinstance(runtimes, dict):
        raise ValueError("'runtimes' must be a JSON object")
    req_map: dict[str, str] = {k: v["constraint"] for k, v in DEFAULT_MATRIX.items()}
    if requirements:
        if not isinstance(requirements, dict):
            raise ValueError("'requirements' must be a JSON object")
        for k, v in requirements.items():
            req_map[k.strip().lower()] = str(v)

    normalized_rt = {str(k).strip().lower(): v for k, v in runtimes.items()}
    mandatory = {str(t).strip().lower() for t in (required_tools or [])}
    targets = sorted(set(normalized_rt.keys()) | mandatory | set((requirements or {}).keys()))

    findings: list[dict[str, Any]] = []
    score = 100
    for name in targets:
        raw_val = normalized_rt.get(name)
        constraint = req_map.get(name)
        advice = DEFAULT_MATRIX.get(name, {}).get("advice", f"Ensure '{name}' matches '{constraint}'.")
        if raw_val is None or (isinstance(raw_val, str) and not raw_val.strip()):
            status = "missing"
            if name in mandatory:
                score -= 25
            else:
                score -= 10
            findings.append(
                {
                    "tool": name,
                    "version": None,
                    "constraint": constraint,
                    "status": status,
                    "mandatory": name in mandatory,
                    "detail": f"{name} is not installed or absent from snapshot.",
                    "remediation": advice,
                }
            )
            continue
        ver_str = str(raw_val)
        if not constraint:
            findings.append(
                {
                    "tool": name,
                    "version": ver_str,
                    "constraint": None,
                    "status": "unknown_rule",
                    "mandatory": name in mandatory,
                    "detail": "No compatibility rule configured for this runtime.",
                    "remediation": None,
                }
            )
            continue
        ok, detail = check_constraint(ver_str, constraint)
        if ok:
            status = "ok"
            rem = None
        else:
            status = "incompatible"
            score -= 20 if name in mandatory else 12
            rem = advice
        findings.append(
            {
                "tool": name,
                "version": ver_str,
                "constraint": constraint,
                "status": status,
                "mandatory": name in mandatory,
                "detail": detail,
                "remediation": rem,
            }
        )

    score = max(0, min(100, score))
    if score >= 85 and not any(f["status"] in {"missing", "incompatible"} and f["mandatory"] for f in findings):
        overall = "healthy"
    elif score >= 60:
        overall = "degraded"
    else:
        overall = "critical"

    return {
        "overall_status": overall,
        "health_score": score,
        "checked_count": len(findings),
        "ok_count": sum(1 for f in findings if f["status"] == "ok"),
        "issue_count": sum(1 for f in findings if f["status"] in {"missing", "incompatible"}),
        "findings": findings,
    }


def _is_relative_entry(entry: str) -> bool:
    if entry.startswith("/") or entry.startswith("\\\\"):
        return False
    if len(entry) >= 2 and entry[0].isalpha() and entry[1] == ":":
        return False
    return True


def analyze_path_entries(
    path_value: str | list[str],
    separator: str | None = None,
    expected_entries: list[str] | None = None,
    existing_entries: list[str] | None = None,
) -> dict[str, Any]:
    """Inspect PATH ordering for duplicates, empties, relative paths, and missing items."""
    if isinstance(path_value, list):
        raw_entries = [str(item) for item in path_value]
        sep = separator or ":"
    elif isinstance(path_value, str):
        if separator:
            sep = separator
        else:
            sep = ";" if ";" in path_value else ":"
        raw_entries = path_value.split(sep) if path_value else []
    else:
        raise ValueError("'path_value' must be a string or list of strings")

    seen: dict[str, int] = {}
    duplicates: list[dict[str, Any]] = []
    empty_indices: list[int] = []
    relative_entries: list[str] = []
    deduped: list[str] = []
    for idx, entry in enumerate(raw_entries):
        cleaned = entry.strip()
        if not cleaned:
            empty_indices.append(idx)
            continue
        norm = cleaned.rstrip("/\\") or cleaned
        if _is_relative_entry(cleaned):
            relative_entries.append(cleaned)
        key = norm.lower() if sep == ";" else norm
        if key in seen:
            duplicates.append({"entry": cleaned, "first_index": seen[key], "duplicate_index": idx})
        else:
            seen[key] = idx
            deduped.append(cleaned)

    def _norm_key(val: str) -> str:
        stripped = val.strip().rstrip("/\\") or val.strip()
        return stripped.lower() if sep == ";" else stripped

    missing_expected: list[str] = []
    if expected_entries:
        present_keys = {_norm_key(e) for e in deduped}
        for exp in expected_entries:
            if _norm_key(str(exp)) not in present_keys:
                missing_expected.append(str(exp))

    non_existent: list[str] = []
    if existing_entries is not None:
        existing_keys = {_norm_key(str(e)) for e in existing_entries}
        non_existent = [e for e in deduped if _norm_key(e) not in existing_keys]

    recommendations: list[str] = []
    if duplicates:
        recommendations.append(f"Remove {len(duplicates)} duplicate PATH segment(s) to speed up binary resolution.")
    if empty_indices:
        recommendations.append("Remove empty PATH segments, which some shells treat as the current directory.")
    if relative_entries:
        recommendations.append("Replace relative PATH entries with canonical absolute paths.")
    if missing_expected:
        recommendations.append(f"Prepend or append missing expected tool directories: {', '.join(missing_expected)}.")
    if non_existent:
        recommendations.append(f"Prune stale directories not found in snapshot: {', '.join(non_existent)}.")

    return {
        "separator": sep,
        "total_entries": len(raw_entries),
        "unique_entries": len(deduped),
        "duplicates": duplicates,
        "empty_indices": empty_indices,
        "relative_entries": relative_entries,
        "missing_expected": missing_expected,
        "non_existent": non_existent,
        "normalized_entries": deduped,
        "normalized_path": sep.join(deduped),
        "recommendations": recommendations,
    }


def check_locale_encoding(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Check encoding and locale configuration fields for UTF-8 safety."""
    if not isinstance(snapshot, dict):
        raise ValueError("'snapshot' must be a JSON object")
    issues: list[dict[str, str]] = []
    for field_name in ("encoding", "stdout_encoding", "fs_encoding"):
        raw = snapshot.get(field_name)
        if raw is None:
            continue
        norm = str(raw).strip().lower()
        if norm not in UTF8_TOKENS:
            issues.append(
                {
                    "field": field_name,
                    "value": str(raw),
                    "severity": "warning",
                    "detail": f"{field_name} is '{raw}' instead of UTF-8; Unicode logs or paths may fail.",
                    "remediation": "Enable UTF-8 mode (e.g. PYTHONUTF8=1 / PYTHONIOENCODING=utf-8).",
                }
            )

    for field_name in ("locale", "lang"):
        raw = snapshot.get(field_name)
        if raw is None:
            continue
        norm = str(raw).strip().lower()
        if norm in {"c", "posix", "ascii"} or ("utf" not in norm and norm):
            issues.append(
                {
                    "field": field_name,
                    "value": str(raw),
                    "severity": "warning",
                    "detail": f"{field_name} '{raw}' is not a UTF-8 locale.",
                    "remediation": "Configure a UTF-8 locale such as C.UTF-8 or en_US.UTF-8.",
                }
            )

    tz = snapshot.get("tz")
    if tz is not None and not str(tz).strip():
        issues.append(
            {
                "field": "tz",
                "value": "",
                "severity": "info",
                "detail": "Timezone value is empty.",
                "remediation": "Set an explicit IANA timezone (e.g. UTC or Asia/Shanghai).",
            }
        )

    return {
        "utf8_ready": not any(i["severity"] == "warning" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
        "snapshot": snapshot,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured response."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "diagnose_runtime_snapshot":
            if "runtimes" not in args:
                return {"ok": False, "error": "Missing required argument: runtimes"}
            result = diagnose_runtimes(
                runtimes=args["runtimes"],
                requirements=args.get("requirements"),
                required_tools=args.get("required_tools"),
            )
            return {"ok": True, "result": result}
        if tool_name == "analyze_path_order":
            if "path_value" not in args:
                return {"ok": False, "error": "Missing required argument: path_value"}
            result = analyze_path_entries(
                path_value=args["path_value"],
                separator=args.get("separator"),
                expected_entries=args.get("expected_entries"),
                existing_entries=args.get("existing_entries"),
            )
            return {"ok": True, "result": result}
        if tool_name == "check_encoding_locale":
            if "snapshot" not in args:
                return {"ok": False, "error": "Missing required argument: snapshot"}
            return {"ok": True, "result": check_locale_encoding(args["snapshot"])}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Runtime Env Doctor CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 2
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(args.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
