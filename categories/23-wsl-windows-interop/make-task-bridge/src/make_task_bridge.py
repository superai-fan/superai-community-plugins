#!/usr/bin/env python3
"""Makefile / Justfile Cross-OS Portability Linter (pure Python 3.12 stdlib).

Offline auditor for Makefiles checking CRLF endings, space-indented recipes,
missing .PHONY targets, undefined variables, duplicate targets, and portability.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-make-task-bridge"

BS = chr(92)
VAR_DEF_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)[ \t]*(?:[:+?]?=)(.*)$")
VAR_REF_RE = re.compile(r"\$\(([A-Za-z_][A-Za-z0-9_]*)\)|\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
TARGET_RE = re.compile(r"^([A-Za-z0-9_.-]+)[ \t]*[:][ \t]*([^#]*?)(?:[ \t]*##[ \t]*(.*))?$")
PHONY_RE = re.compile(r"^\.PHONY[ \t]*[:][ \t]*(.+)$")
BACKSLASH_PATH_RE = re.compile(r"[A-Za-z0-9_.-]" + re.escape(BS) + r"[A-Za-z0-9_.-]")

MAKE_BUILTINS = frozenset({
    "MAKE",
    "MAKECMDGOALS",
    "MAKEFLAGS",
    "MAKEFILE_LIST",
    "CURDIR",
    "SHELL",
    "CC",
    "CXX",
    "CFLAGS",
    "CXXFLAGS",
    "LDFLAGS",
    "LDLIBS",
    "RM",
    "AR",
    "PATH",
    "HOME",
    "TMPDIR",
    "PREFIX",
    "DESTDIR",
})

COMMON_PHONY_NAMES = frozenset({
    "all",
    "test",
    "tests",
    "lint",
    "format",
    "fmt",
    "build",
    "clean",
    "help",
    "check",
    "install",
    "dev",
    "run",
    "docs",
    "verify",
    "release",
})

NON_PORTABLE_RECIPES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("sed_inplace", re.compile(r"\bsed[ \t]+-i\b"), "GNU 'sed -i' fails on BSD/macOS; prefer Python or temp-file mv."),
    ("date_gnu_d", re.compile(r"\bdate[ \t]+-d\b"), "GNU 'date -d' fails on BSD/macOS and BusyBox."),
    ("grep_pcre", re.compile(r"\bgrep[ \t]+-[A-Za-z]*P\b"), "GNU 'grep -P' is not portable to BSD/macOS."),
    ("cp_parents", re.compile(r"\bcp[ \t]+[^#\n]*--parents\b"), "GNU 'cp --parents' fails on BSD/macOS."),
    ("xargs_r", re.compile(r"\bxargs[ \t]+-[A-Za-z]*r\b"), "GNU 'xargs -r' is not POSIX portable."),
    ("double_bracket", re.compile(r"(?:^|[ \t;|&])\[\[[ \t]"), "Use POSIX '[ ... ]' instead of '[[ ... ]]' in Make recipes."),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_makefile",
        "description": (
            "Audit Makefile content for CRLF endings, space-indented recipe lines, "
            "missing .PHONY declarations, duplicate targets, undefined variables, "
            "and non-portable shell constructs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "known_env_vars": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": [],
                },
            },
            "required": ["content"],
        },
    },
    {
        "name": "extract_target_graph",
        "description": (
            "Extract Make targets, prerequisites, doc comments, PHONY flags, "
            "and missing prerequisite targets into a structured dependency graph."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "check_var_references",
        "description": (
            "Compare declared Makefile variables against $(VAR) and ${VAR} "
            "references, reporting undefined and unused variables."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "known_env_vars": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": [],
                },
            },
            "required": ["content"],
        },
    },
    {
        "name": "render_phony_help",
        "description": (
            "Generate a clean .PHONY header and a portable help target listing "
            "all documented tasks from Makefile text."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
]


def _parse_makefile(content: str) -> dict[str, Any]:
    lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    targets: dict[str, dict[str, Any]] = {}
    duplicate_targets: list[dict[str, Any]] = []
    phony_targets: set[str] = set()
    declared_vars: dict[str, int] = {}
    var_refs: dict[str, list[int]] = {}
    space_indented_recipes: list[int] = []
    recipe_lines: list[tuple[int, str]] = []
    in_recipe = False

    for line_no, raw in enumerate(lines, start=1):
        if not raw.strip():
            in_recipe = False
            continue
        if raw.lstrip().startswith("#"):
            continue

        for m in VAR_REF_RE.finditer(raw):
            vname = m.group(1) or m.group(2)
            var_refs.setdefault(vname, []).append(line_no)

        if raw.startswith("\t"):
            recipe_lines.append((line_no, raw[1:]))
            in_recipe = True
            continue

        if in_recipe and raw.startswith("  ") and not raw.lstrip().startswith("#"):
            space_indented_recipes.append(line_no)
            recipe_lines.append((line_no, raw.lstrip()))
            continue

        pm = PHONY_RE.match(raw)
        if pm:
            for tok in pm.group(1).split():
                phony_targets.add(tok.strip())
            in_recipe = False
            continue

        vm = VAR_DEF_RE.match(raw)
        if vm and not raw.startswith((" ", "\t")):
            declared_vars.setdefault(vm.group(1), line_no)
            in_recipe = False
            continue

        tm = TARGET_RE.match(raw)
        if tm and not raw.startswith((" ", "\t")):
            tname = tm.group(1)
            deps = [d for d in tm.group(2).split() if d and not d.startswith("|")]
            doc = (tm.group(3) or "").strip()
            if tname in targets:
                duplicate_targets.append({
                    "target": tname,
                    "first_line": targets[tname]["line"],
                    "duplicate_line": line_no,
                })
            else:
                targets[tname] = {
                    "name": tname,
                    "line": line_no,
                    "deps": deps,
                    "doc": doc,
                }
            in_recipe = True
            continue

        if raw.startswith("  ") and ":" not in raw:
            space_indented_recipes.append(line_no)

    return {
        "line_count": len(lines),
        "targets": targets,
        "duplicate_targets": duplicate_targets,
        "phony_targets": phony_targets,
        "declared_vars": declared_vars,
        "var_refs": var_refs,
        "space_indented_recipes": space_indented_recipes,
        "recipe_lines": recipe_lines,
    }


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def check_var_references(
    content: str,
    known_env_vars: list[str] | None = None,
) -> dict[str, Any]:
    """Compare declared variables with $(VAR)/${VAR} references."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    parsed = _parse_makefile(content)
    known = set(MAKE_BUILTINS) | {str(v).strip() for v in (known_env_vars or []) if str(v).strip()}
    declared = set(parsed["declared_vars"])
    referenced = set(parsed["var_refs"])

    undefined = sorted(referenced - declared - known)
    unused = sorted(declared - referenced)

    return {
        "declared_count": len(declared),
        "referenced_count": len(referenced),
        "undefined_vars": [
            {"name": name, "lines": parsed["var_refs"][name]}
            for name in undefined
        ],
        "unused_vars": [
            {"name": name, "line": parsed["declared_vars"][name]}
            for name in unused
        ],
        "clean": not undefined,
    }


def extract_target_graph(content: str) -> dict[str, Any]:
    """Extract targets, dependencies, PHONY flags, and missing prerequisites."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    parsed = _parse_makefile(content)
    targets = parsed["targets"]
    phony = parsed["phony_targets"]
    nodes: list[dict[str, Any]] = []
    missing_deps: list[dict[str, str]] = []

    for name in sorted(targets):
        info = targets[name]
        nodes.append({
            "name": name,
            "line": info["line"],
            "is_phony": name in phony,
            "doc": info["doc"],
            "deps": info["deps"],
        })
        for dep in info["deps"]:
            if not dep.startswith("$") and "." not in dep and "/" not in dep and dep not in targets:
                missing_deps.append({"target": name, "missing_dep": dep})

    return {
        "target_count": len(nodes),
        "phony_count": sum(1 for n in nodes if n["is_phony"]),
        "missing_dep_count": len(missing_deps),
        "targets": nodes,
        "missing_deps": missing_deps,
    }


def audit_makefile(
    content: str,
    known_env_vars: list[str] | None = None,
) -> dict[str, Any]:
    """Audit Makefile text for cross-OS portability and structural defects."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    findings: list[dict[str, Any]] = []
    crlf_count = content.count("\r\n")
    if crlf_count > 0:
        findings.append({
            "code": "CRLF_LINE_ENDINGS",
            "severity": "error",
            "line": 0,
            "message": f"Detected {crlf_count} CRLF endings; Makefiles require LF.",
        })

    parsed = _parse_makefile(content)

    for line_no in parsed["space_indented_recipes"]:
        findings.append({
            "code": "SPACE_INDENTED_RECIPE",
            "severity": "error",
            "line": line_no,
            "message": "Recipe line starts with spaces instead of a literal TAB character.",
        })

    for dup in parsed["duplicate_targets"]:
        findings.append({
            "code": "DUPLICATE_TARGET",
            "severity": "warning",
            "line": dup["duplicate_line"],
            "message": f"Target {dup['target']!r} already defined on line {dup['first_line']}.",
        })

    for tname, info in sorted(parsed["targets"].items()):
        if tname in COMMON_PHONY_NAMES and tname not in parsed["phony_targets"]:
            findings.append({
                "code": "MISSING_PHONY",
                "severity": "warning",
                "line": info["line"],
                "message": f"Task target {tname!r} should be declared in .PHONY.",
            })

    if parsed["targets"] and "help" not in parsed["targets"]:
        findings.append({
            "code": "MISSING_HELP_TARGET",
            "severity": "info",
            "line": 0,
            "message": "Add a documented 'help' target for discoverability.",
        })

    var_check = check_var_references(content, known_env_vars=known_env_vars)
    for item in var_check["undefined_vars"]:
        findings.append({
            "code": "UNDEFINED_VARIABLE",
            "severity": "warning",
            "line": item["lines"][0],
            "message": f"Variable $({item['name']}) is referenced without a local definition.",
        })

    for line_no, recipe in parsed["recipe_lines"]:
        if BACKSLASH_PATH_RE.search(recipe) and not recipe.rstrip().endswith(BS):
            if not re.fullmatch(r".*printf\b.*\\[nt].*", recipe):
                findings.append({
                    "code": "BACKSLASH_IN_RECIPE",
                    "severity": "warning",
                    "line": line_no,
                    "message": "Recipe contains backslash path separator; prefer forward slashes.",
                })
        for rule_id, pat, advice in NON_PORTABLE_RECIPES:
            if pat.search(recipe):
                findings.append({
                    "code": f"NON_PORTABLE_{rule_id.upper()}",
                    "severity": "warning",
                    "line": line_no,
                    "message": advice,
                })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "target_count": len(parsed["targets"]),
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "portability_score": _score(findings),
    }


def render_phony_help(content: str) -> dict[str, Any]:
    """Generate a .PHONY line and portable help target for documented tasks."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    parsed = _parse_makefile(content)
    targets = parsed["targets"]
    phony_list = sorted(
        set(parsed["phony_targets"])
        | {t for t in targets if t in COMMON_PHONY_NAMES}
        | {"help"}
    )
    lines = [
        f".PHONY: {' '.join(phony_list)}",
        "",
        "help: ## Show available targets",
    ]
    for name in sorted(targets):
        if name == "help":
            continue
        desc = targets[name]["doc"] or "Run task"
        lines.append(f"\t@printf '  %-18s %s\\n' '{name}' '{desc}'")

    return {
        "phony_targets": phony_list,
        "documented_count": sum(1 for t in targets.values() if t["doc"]),
        "snippet": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the Makefile portability linter."""
    args = arguments or {}
    if name == "audit_makefile":
        return audit_makefile(
            content=args["content"],
            known_env_vars=args.get("known_env_vars"),
        )
    if name == "extract_target_graph":
        return extract_target_graph(content=args["content"])
    if name == "check_var_references":
        return check_var_references(
            content=args["content"],
            known_env_vars=args.get("known_env_vars"),
        )
    if name == "render_phony_help":
        return render_phony_help(content=args["content"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Makefile / Justfile Cross-OS Portability Linter")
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
