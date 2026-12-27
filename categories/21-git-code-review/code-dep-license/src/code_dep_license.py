"""SPDX dependency license compatibility matrix guard (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-code-dep-license"

LICENSE_CLASS: dict[str, str] = {
    "MIT": "permissive",
    "BSD-2-Clause": "permissive",
    "BSD-3-Clause": "permissive",
    "ISC": "permissive",
    "CC0-1.0": "public_domain",
    "Unlicense": "public_domain",
    "PSF-2.0": "permissive",
    "Apache-2.0": "permissive_patent",
    "MPL-2.0": "weak_copyleft",
    "LGPL-2.1-only": "weak_copyleft",
    "LGPL-2.1-or-later": "weak_copyleft",
    "LGPL-3.0-only": "weak_copyleft",
    "LGPL-3.0-or-later": "weak_copyleft",
    "GPL-2.0-only": "strong_copyleft",
    "GPL-2.0-or-later": "strong_copyleft",
    "GPL-3.0-only": "strong_copyleft",
    "GPL-3.0-or-later": "strong_copyleft",
    "AGPL-3.0-only": "network_copyleft",
    "AGPL-3.0-or-later": "network_copyleft",
}

CANONICAL_MAP = {k.lower(): k for k in LICENSE_CLASS}

LICENSE_OBLIGATIONS: dict[str, list[str]] = {
    "permissive": ["retain_copyright", "include_license_text"],
    "permissive_patent": ["retain_copyright", "include_license_text", "preserve_notice_file", "state_changes"],
    "public_domain": [],
    "weak_copyleft": ["retain_copyright", "include_license_text", "disclose_modified_file_source"],
    "strong_copyleft": ["retain_copyright", "include_license_text", "disclose_combined_source"],
    "network_copyleft": ["retain_copyright", "include_license_text", "disclose_network_service_source"],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "explain_license_pair",
        "description": "Explain compatibility, risk level, and obligations between a target license and a dependency SPDX ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_license": {"type": "string"},
                "dep_license": {"type": "string"},
            },
            "required": ["target_license", "dep_license"],
        },
    },
    {
        "name": "check_license_compatibility",
        "description": "Check a list of dependencies (including OR/AND SPDX expressions) against a project target license.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_license": {"type": "string"},
                "dependencies": {"type": "array", "items": {"type": "object"}},
                "allow_unknown": {"type": "boolean"},
                "allow_weak_copyleft": {"type": "boolean"},
            },
            "required": ["target_license", "dependencies"],
        },
    },
    {
        "name": "summarize_license_obligations",
        "description": "Aggregate NOTICE, attribution, and source-disclosure obligations triggered by dependencies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dependencies": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["dependencies"],
        },
    },
    {
        "name": "render_license_matrix_md",
        "description": "Render a Markdown SPDX license compatibility matrix report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_license": {"type": "string"},
                "dependencies": {"type": "array", "items": {"type": "object"}},
                "project_name": {"type": "string"},
            },
            "required": ["target_license", "dependencies"],
        },
    },
]


def _canon(spdx: str) -> str:
    clean = str(spdx).strip()
    return CANONICAL_MAP.get(clean.lower(), clean)


def _pair_decision(target_id: str, dep_id: str, allow_weak: bool = True) -> dict[str, Any]:
    tgt = _canon(target_id)
    dep = _canon(dep_id)
    t_cls = LICENSE_CLASS.get(tgt, "unknown")
    d_cls = LICENSE_CLASS.get(dep, "unknown")

    if not dep:
        return {"status": "unknown", "risk": "high", "dep_class": "missing", "reason": "Dependency license is missing."}
    if d_cls == "unknown":
        return {"status": "unknown", "risk": "medium", "dep_class": "unknown", "reason": f"Unrecognized SPDX ID '{dep}'."}
    if d_cls in {"public_domain", "permissive"}:
        return {"status": "compatible", "risk": "none", "dep_class": d_cls, "reason": f"{dep} is permissive and compatible with {tgt}."}
    if d_cls == "permissive_patent":
        if tgt == "GPL-2.0-only":
            return {"status": "conflict", "risk": "high", "dep_class": d_cls, "reason": "Apache-2.0 patent terms conflict with GPL-2.0-only."}
        return {"status": "compatible", "risk": "low", "dep_class": d_cls, "reason": f"{dep} is compatible with {tgt}; preserve NOTICE."}
    if d_cls == "weak_copyleft":
        if allow_weak:
            return {"status": "review", "risk": "medium", "dep_class": d_cls, "reason": f"{dep} is weak copyleft; avoid modifying copyleft files inline without disclosure."}
        return {"status": "conflict", "risk": "high", "dep_class": d_cls, "reason": f"Weak copyleft license '{dep}' disallowed by policy."}
    if d_cls == "strong_copyleft":
        if tgt in {"GPL-3.0-only", "GPL-3.0-or-later", "AGPL-3.0-only", "AGPL-3.0-or-later"} and dep != "GPL-2.0-only":
            return {"status": "compatible", "risk": "medium", "dep_class": d_cls, "reason": f"Compatible under copyleft target '{tgt}'."}
        if tgt == "GPL-2.0-only" and dep in {"GPL-2.0-only", "GPL-2.0-or-later"}:
            return {"status": "compatible", "risk": "medium", "dep_class": d_cls, "reason": "Compatible GPL-2.0 pairing."}
        return {"status": "conflict", "risk": "high", "dep_class": d_cls, "reason": f"Strong copyleft '{dep}' conflicts with target '{tgt}'."}
    if d_cls == "network_copyleft":
        if tgt in {"AGPL-3.0-only", "AGPL-3.0-or-later"}:
            return {"status": "compatible", "risk": "medium", "dep_class": d_cls, "reason": f"Compatible with AGPL target '{tgt}'."}
        return {"status": "conflict", "risk": "high", "dep_class": d_cls, "reason": f"Network copyleft '{dep}' conflicts with target '{tgt}'."}
    return {"status": "review", "risk": "medium", "dep_class": d_cls, "reason": f"Manual review advised for '{dep}' under '{tgt}'."}


def _eval_spdx_expr(target_id: str, expr: str, allow_weak: bool = True) -> dict[str, Any]:
    raw = str(expr).strip()
    if not raw:
        return _pair_decision(target_id, "", allow_weak=allow_weak)
    cleaned = raw.strip("()")
    if re.search(r"\s+OR\s+", cleaned, re.IGNORECASE):
        options = [part.strip("() ") for part in re.split(r"\s+OR\s+", cleaned, flags=re.IGNORECASE) if part.strip()]
        evaluated = [_eval_spdx_expr(target_id, opt, allow_weak=allow_weak) for opt in options]
        rank = {"compatible": 0, "review": 1, "unknown": 2, "conflict": 3}
        best_idx = min(range(len(evaluated)), key=lambda i: rank[evaluated[i]["status"]])
        best = dict(evaluated[best_idx])
        best["chosen_option"] = options[best_idx]
        return best
    if re.search(r"\s+AND\s+", cleaned, re.IGNORECASE):
        parts = [part.strip("() ") for part in re.split(r"\s+AND\s+", cleaned, flags=re.IGNORECASE) if part.strip()]
        evaluated = [_eval_spdx_expr(target_id, part, allow_weak=allow_weak) for part in parts]
        rank = {"conflict": 0, "unknown": 1, "review": 2, "compatible": 3}
        worst_idx = min(range(len(evaluated)), key=lambda i: rank[evaluated[i]["status"]])
        worst = dict(evaluated[worst_idx])
        worst["constraining_term"] = parts[worst_idx]
        return worst
    return _pair_decision(target_id, cleaned, allow_weak=allow_weak)


def explain_license_pair(target_license: str, dep_license: str) -> dict[str, Any]:
    """Explain compatibility and obligations between target and dependency SPDX IDs."""
    tgt = _canon(target_license)
    res = _eval_spdx_expr(tgt, dep_license, allow_weak=True)
    d_cls = res["dep_class"]
    return {
        "target_license": tgt,
        "dep_license": dep_license,
        "obligations": LICENSE_OBLIGATIONS.get(d_cls, []),
        **res,
    }


def check_license_compatibility(
    target_license: str,
    dependencies: list[dict[str, Any]],
    allow_unknown: bool = False,
    allow_weak_copyleft: bool = True,
) -> dict[str, Any]:
    """Validate all dependencies against target project license."""
    tgt = _canon(target_license)
    if not tgt:
        raise ValueError("'target_license' must be non-empty.")
    if not isinstance(dependencies, list):
        raise ValueError("'dependencies' must be a list of dependency objects.")

    results: list[dict[str, Any]] = []
    status_counts: Counter[str] = Counter()

    for raw in dependencies:
        if not isinstance(raw, dict):
            raise ValueError("Each dependency entry must be a JSON object.")
        name = str(raw.get("name", "unnamed")).strip() or "unnamed"
        expr = str(raw.get("license", raw.get("spdx", ""))).strip()
        verdict = _eval_spdx_expr(tgt, expr, allow_weak=allow_weak_copyleft)
        status_counts[verdict["status"]] += 1
        results.append({"name": name, "license": expr, **verdict})

    conflicts = status_counts["conflict"]
    unknowns = status_counts["unknown"]
    passed = conflicts == 0 and (allow_unknown or unknowns == 0)

    return {
        "target_license": tgt,
        "dependency_count": len(results),
        "compatible_count": status_counts["compatible"],
        "review_count": status_counts["review"],
        "unknown_count": unknowns,
        "conflict_count": conflicts,
        "passed": passed,
        "results": results,
    }


def summarize_license_obligations(dependencies: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate unique attribution, NOTICE, and source-disclosure obligations."""
    if not isinstance(dependencies, list):
        raise ValueError("'dependencies' must be a list of dependency objects.")
    by_obligation: dict[str, list[str]] = {}
    for raw in dependencies:
        if not isinstance(raw, dict):
            raise ValueError("Each dependency entry must be a JSON object.")
        name = str(raw.get("name", "unnamed")).strip() or "unnamed"
        expr = str(raw.get("license", raw.get("spdx", ""))).strip()
        primary = _canon(re.split(r"\s+OR\s+", expr, flags=re.IGNORECASE)[0].strip("() "))
        d_cls = LICENSE_CLASS.get(primary, "unknown")
        for duty in LICENSE_OBLIGATIONS.get(d_cls, []):
            by_obligation.setdefault(duty, []).append(name)

    return {
        "dependency_count": len(dependencies),
        "obligation_count": len(by_obligation),
        "obligations": {k: sorted(set(v)) for k, v in sorted(by_obligation.items())},
    }


def render_license_matrix_md(
    target_license: str,
    dependencies: list[dict[str, Any]],
    project_name: str = "project",
) -> dict[str, Any]:
    """Render a Markdown SPDX license compatibility matrix report."""
    checked = check_license_compatibility(target_license, dependencies)
    obligations = summarize_license_obligations(dependencies)

    lines = [
        f"# License Compatibility Matrix: {project_name}",
        "",
        f"- Target license: **`{checked['target_license']}`** | Verdict: **{'PASS' if checked['passed'] else 'BLOCKED'}**",
        f"- Dependencies: **{checked['dependency_count']}** (compatible={checked['compatible_count']}, review={checked['review_count']}, unknown={checked['unknown_count']}, conflict={checked['conflict_count']})",
        "",
        "| Dependency | SPDX | Class | Status | Risk | Reason |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in checked["results"]:
        lines.append(
            f"| `{row['name']}` | `{row['license'] or '<missing>'}` | {row['dep_class']} | {row['status']} | {row['risk']} | {row['reason']} |"
        )
    if obligations["obligations"]:
        lines.append("")
        lines.append("## Triggered Obligations / 触发的合规义务")
        lines.append("")
        for duty, pkgs in obligations["obligations"].items():
            lines.append(f"- **`{duty}`**: {', '.join(f'`{p}`' for p in pkgs)}")

    return {
        "project_name": project_name,
        "target_license": checked["target_license"],
        "passed": checked["passed"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for code-dep-license."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "explain_license_pair":
        return explain_license_pair(
            target_license=str(args.get("target_license", "")),
            dep_license=str(args.get("dep_license", "")),
        )
    if name == "check_license_compatibility":
        return check_license_compatibility(
            target_license=str(args.get("target_license", "")),
            dependencies=args.get("dependencies", []),
            allow_unknown=bool(args.get("allow_unknown", False)),
            allow_weak_copyleft=bool(args.get("allow_weak_copyleft", True)),
        )
    if name == "summarize_license_obligations":
        return summarize_license_obligations(dependencies=args.get("dependencies", []))
    if name == "render_license_matrix_md":
        return render_license_matrix_md(
            target_license=str(args.get("target_license", "")),
            dependencies=args.get("dependencies", []),
            project_name=str(args.get("project_name", "project")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="code_dep_license", description="SPDX license compatibility CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
