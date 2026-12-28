"""Pure-stdlib monorepo package-boundary and build-ownership review toolkit."""

from __future__ import annotations

import argparse
from collections import deque
import json
import sys
from typing import Any

PLUGIN_ID = "superai-monorepo-arch-kit"

_DEFAULT_LAYERS = ("app", "feature", "domain", "shared", "infra")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_codeowners",
        "description": "Validate CODEOWNERS rule coverage against monorepo package paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "string"}},
                "packages": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["rules", "packages"],
        },
    },
    {
        "name": "check_layer_boundaries",
        "description": "Validate package dependency directions against ordered architectural layers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pkg_layers": {"type": "object"},
                "graph": {"type": "object"},
                "layer_order": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["pkg_layers", "graph"],
        },
    },
    {
        "name": "compute_blast_radius",
        "description": "Compute transitive reverse dependents and blast-radius percentage for changed packages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changed": {"type": "array", "items": {"type": "string"}},
                "graph": {"type": "object"},
            },
            "required": ["changed", "graph"],
        },
    },
    {
        "name": "audit_affected_ci",
        "description": "Audit CI config for affected-target scoping, caching, and root-config fallbacks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ci_config": {"type": "object"},
            },
            "required": ["ci_config"],
        },
    },
    {
        "name": "render_boundary_report",
        "description": "Render a Markdown monorepo package-boundary and ownership review report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string"},
                "rules": {"type": "array", "items": {"type": "string"}},
                "packages": {"type": "array", "items": {"type": "string"}},
                "pkg_layers": {"type": "object"},
                "graph": {"type": "object"},
                "changed": {"type": "array", "items": {"type": "string"}},
                "ci_config": {"type": "object"},
            },
            "required": ["repo", "packages", "graph"],
        },
    },
]


def _match_owner_pattern(pattern: str, path: str) -> bool:
    pat = pattern.strip().lstrip("/")
    pth = path.strip().lstrip("/")
    if pat == "*":
        return True
    if pat.endswith("/*"):
        prefix = pat[:-1]
        return pth.startswith(prefix)
    if pat.endswith("/"):
        return pth.startswith(pat) or (pth + "/").startswith(pat)
    return pth == pat or pth.startswith(pat.rstrip("/") + "/")


def audit_codeowners(rules: list[str], packages: list[str]) -> dict[str, Any]:
    """Validate CODEOWNERS rules against package paths."""
    if not isinstance(rules, list) or not isinstance(packages, list):
        raise ValueError("rules and packages must be lists")
    parsed: list[tuple[str, list[str]]] = []
    duplicates: list[str] = []
    seen_pats: set[str] = set()
    ownerless_rules: list[str] = []

    for raw in rules:
        line = str(raw).split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        pat = parts[0]
        owners = parts[1:]
        if pat in seen_pats:
            duplicates.append(pat)
        seen_pats.add(pat)
        if not owners:
            ownerless_rules.append(pat)
        parsed.append((pat, owners))

    unowned: list[str] = []
    wildcard_only: list[str] = []
    assignments: dict[str, list[str]] = {}
    for pkg in packages:
        matched_owners: list[str] = []
        matched_pat = ""
        for pat, owners in parsed:
            if _match_owner_pattern(pat, pkg):
                matched_owners = owners
                matched_pat = pat
        if not matched_owners:
            unowned.append(pkg)
        else:
            assignments[pkg] = matched_owners
            if matched_pat == "*":
                wildcard_only.append(pkg)

    cov = round(((len(packages) - len(unowned)) / max(1, len(packages))) * 100.0, 1)
    return {
        "total_packages": len(packages),
        "coverage_pct": cov,
        "unowned": unowned,
        "wildcard_only": wildcard_only,
        "duplicate_patterns": duplicates,
        "ownerless_rules": ownerless_rules,
        "assignments": assignments,
    }


def check_layer_boundaries(
    pkg_layers: dict[str, str],
    graph: dict[str, list[str]],
    layer_order: list[str] | None = None,
) -> dict[str, Any]:
    """Flag upward dependencies violating ordered architectural layers."""
    if not isinstance(pkg_layers, dict) or not isinstance(graph, dict):
        raise ValueError("pkg_layers and graph must be objects")
    order = [str(l).strip().lower() for l in (layer_order or list(_DEFAULT_LAYERS))]
    rank = {name: idx for idx, name in enumerate(order)}
    violations: list[dict[str, str]] = []
    unknown_layers: list[str] = []

    for pkg, deps in sorted(graph.items()):
        src_layer = str(pkg_layers.get(pkg, "")).strip().lower()
        if src_layer and src_layer not in rank:
            unknown_layers.append(f"{pkg}:{src_layer}")
            continue
        for dep in deps:
            dst_layer = str(pkg_layers.get(dep, "")).strip().lower()
            if dst_layer and dst_layer not in rank:
                unknown_layers.append(f"{dep}:{dst_layer}")
                continue
            if src_layer and dst_layer and rank[src_layer] > rank[dst_layer]:
                violations.append({
                    "from": pkg,
                    "from_layer": src_layer,
                    "to": dep,
                    "to_layer": dst_layer,
                    "rule": "upward_layer_dependency",
                })

    return {
        "valid": len(violations) == 0,
        "layer_order": order,
        "violation_count": len(violations),
        "violations": violations,
        "unknown_layers": sorted(set(unknown_layers)),
    }


def compute_blast_radius(changed: list[str], graph: dict[str, list[str]]) -> dict[str, Any]:
    """Compute transitive reverse dependents and blast-radius percentage."""
    if not isinstance(changed, list) or not isinstance(graph, dict):
        raise ValueError("changed must be a list and graph must be an object")
    all_nodes: set[str] = set(graph.keys())
    reverse: dict[str, list[str]] = {}
    for pkg, deps in graph.items():
        all_nodes.update(deps)
        for dep in deps:
            reverse.setdefault(dep, []).append(pkg)

    affected: set[str] = set()
    queue: deque[str] = deque(str(c) for c in changed)
    while queue:
        curr = queue.popleft()
        if curr in affected:
            continue
        affected.add(curr)
        for parent in reverse.get(curr, []):
            if parent not in affected:
                queue.append(parent)

    pct = round((len(affected) / max(1, len(all_nodes))) * 100.0, 1)
    level = "critical" if pct >= 70 else ("wide" if pct >= 40 else ("moderate" if pct >= 15 else "contained"))
    return {
        "total_packages": len(all_nodes),
        "changed": list(changed),
        "affected_count": len(affected),
        "affected_packages": sorted(affected),
        "blast_radius_pct": pct,
        "risk_level": level,
    }


def audit_affected_ci(ci_config: dict[str, Any]) -> dict[str, Any]:
    """Audit CI configuration for affected-target builds, cache, and fallbacks."""
    if not isinstance(ci_config, dict):
        raise ValueError("ci_config must be an object")
    issues: list[str] = []
    if not ci_config.get("uses_affected_filter", False):
        issues.append("missing_affected_target_filter")
    if not ci_config.get("remote_or_local_cache", False):
        issues.append("missing_build_cache")
    if not ci_config.get("full_run_on_root_change", False):
        issues.append("missing_root_config_full_run_fallback")
    if not ci_config.get("concurrency_cancel_in_progress", False):
        issues.append("missing_concurrency_cancellation")
    max_par = int(ci_config.get("max_parallel", 0))
    if max_par <= 0:
        issues.append("missing_max_parallel_cap")

    score = max(0, 100 - len(issues) * 18)
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {"score": score, "grade": grade, "healthy": len(issues) == 0, "issues": issues}


def render_boundary_report(
    repo: str,
    packages: list[str],
    graph: dict[str, list[str]],
    rules: list[str] | None = None,
    pkg_layers: dict[str, str] | None = None,
    changed: list[str] | None = None,
    ci_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a clean Markdown monorepo architecture review report."""
    owners = audit_codeowners(rules or [], packages)
    layers = check_layer_boundaries(pkg_layers or {}, graph)
    blast = compute_blast_radius(changed or [], graph) if changed else None
    ci = audit_affected_ci(ci_config) if ci_config is not None else None

    lines = [
        f"# Monorepo Architecture Report: `{repo}`",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Packages | {owners['total_packages']} |",
        f"| CODEOWNERS Coverage | **{owners['coverage_pct']}%** |",
        f"| Layer Violations | {layers['violation_count']} |",
    ]
    if blast:
        lines.append(f"| Blast Radius | `{blast['risk_level']}` ({blast['affected_count']}/{blast['total_packages']} = {blast['blast_radius_pct']}%) |")
    if ci:
        lines.append(f"| Affected-CI Score | {ci['score']}/100 (Grade {ci['grade']}) |")

    lines.extend(["", "## Layer Violations"])
    if layers["violations"]:
        for v in layers["violations"]:
            lines.append(f"- `{v['from']}` (`{v['from_layer']}`) -> `{v['to']}` (`{v['to_layer']}`)")
    else:
        lines.append("- None.")

    if owners["unowned"]:
        lines.extend(["", "## Unowned Packages"])
        lines.extend(f"- `{p}`" for p in owners["unowned"])

    return {
        "markdown": "\n".join(lines) + "\n",
        "codeowners": owners,
        "layers": layers,
        "blast_radius": blast,
        "ci_audit": ci,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_codeowners":
            result = audit_codeowners(payload["rules"], payload["packages"])
        elif name == "check_layer_boundaries":
            result = check_layer_boundaries(payload["pkg_layers"], payload["graph"], payload.get("layer_order"))
        elif name == "compute_blast_radius":
            result = compute_blast_radius(payload["changed"], payload["graph"])
        elif name == "audit_affected_ci":
            result = audit_affected_ci(payload["ci_config"])
        elif name == "render_boundary_report":
            result = render_boundary_report(
                repo=payload["repo"],
                packages=payload["packages"],
                graph=payload["graph"],
                rules=payload.get("rules"),
                pkg_layers=payload.get("pkg_layers"),
                changed=payload.get("changed"),
                ci_config=payload.get("ci_config"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Monorepo package-boundary and build-ownership skill")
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
