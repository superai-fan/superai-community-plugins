"""Pure-stdlib curated role-based plugin starter-pack builder and auditor."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-tier-bundle-pack"

ROLE_PROFILES: dict[str, dict[str, Any]] = {
    "dev": {
        "label": "Developer Pack",
        "categories": {"开发与运行时", "工具与能力", "插件市场与管理"},
        "keywords": {"ast", "lint", "sql", "schema", "test", "diff", "json", "debug", "refactor", "format"},
    },
    "ops": {
        "label": "Operations & SRE Pack",
        "categories": {"工作流与自动化", "开发与运行时", "插件市场与管理"},
        "keywords": {"slo", "retry", "quota", "cron", "health", "circuit", "deploy", "log", "metrics", "sla"},
    },
    "sec": {
        "label": "Security & Compliance Pack",
        "categories": {"安全与权限", "插件市场与管理", "身份与通信"},
        "keywords": {"security", "audit", "rbac", "license", "spdx", "jwt", "permissions", "firewall", "zero-trust"},
    },
    "creator": {
        "label": "Creator & Docs Pack",
        "categories": {"视觉与多模态", "会话与消息", "专家技能", "浏览器与网页"},
        "keywords": {"svg", "chart", "markdown", "summary", "i18n", "changelog", "seo", "release", "diagram", "skill"},
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_role_bundle",
        "description": "Assemble a curated role-based starter pack (dev, ops, sec, creator) from a catalog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "role": {"type": "string", "enum": sorted(ROLE_PROFILES.keys())},
                "catalog": {"type": "array", "items": {"type": "object"}},
                "max_size": {"type": "integer"},
            },
            "required": ["role", "catalog"],
        },
    },
    {
        "name": "audit_bundle_composition",
        "description": "Check a plugin bundle for missing dependencies, tag overlaps, and mode balance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle": {"type": "array", "items": {"type": "object"}},
                "overlap_threshold": {"type": "number"},
            },
            "required": ["bundle"],
        },
    },
    {
        "name": "balance_execution_modes",
        "description": "Analyze execution-mode distribution across a plugin bundle and flag skew.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle": {"type": "array", "items": {"type": "object"}},
                "max_share": {"type": "number"},
            },
            "required": ["bundle"],
        },
    },
    {
        "name": "emit_install_manifest",
        "description": "Emit a deterministic dependency-first install manifest with SHA-256 digest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_name": {"type": "string"},
                "bundle": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["bundle_name", "bundle"],
        },
    },
    {
        "name": "compare_starter_packs",
        "description": "Compare two starter packs showing shared and exclusive plugin IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pack_a": {"type": "array", "items": {"type": "object"}},
                "pack_b": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["pack_a", "pack_b"],
        },
    },
]


def _pid(entry: dict[str, Any]) -> str:
    return str(entry.get("id") or entry.get("slug") or "unknown")


def _tag_set(entry: dict[str, Any]) -> set[str]:
    return {str(t).strip().lower() for t in (entry.get("intent_tags") or []) if str(t).strip()}


def build_role_bundle(
    role: str,
    catalog: list[dict[str, Any]],
    max_size: int = 8,
) -> dict[str, Any]:
    """Select highest-relevance plugins for a target role."""
    if role not in ROLE_PROFILES:
        raise ValueError(f"Unknown role: {role!r}; choose from {sorted(ROLE_PROFILES)}")
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin dicts")
    prof = ROLE_PROFILES[role]
    limit = max(1, int(max_size))

    scored: list[tuple[float, str, dict[str, Any]]] = []
    for entry in catalog:
        pid = _pid(entry)
        cat = str(entry.get("category", ""))
        tags = _tag_set(entry)
        text = (pid + " " + str(entry.get("summary_en", ""))).lower()
        score = 0.0
        if cat in prof["categories"]:
            score += 3.0
        tag_hits = tags & prof["keywords"]
        score += len(tag_hits) * 2.0
        for kw in prof["keywords"]:
            if kw in text and kw not in tag_hits:
                score += 0.5
        if score > 0.0:
            scored.append((round(score, 2), pid, entry))

    scored.sort(key=lambda t: (-t[0], t[1]))
    chosen = scored[:limit]
    return {
        "role": role,
        "label": prof["label"],
        "candidate_matches": len(scored),
        "selected_count": len(chosen),
        "selected_ids": [pid for _, pid, _ in chosen],
        "bundle": [entry for _, _, entry in chosen],
        "scores": {pid: sc for sc, pid, _ in chosen},
    }


def balance_execution_modes(bundle: list[dict[str, Any]], max_share: float = 0.75) -> dict[str, Any]:
    """Measure execution-mode balance across a plugin bundle."""
    if not isinstance(bundle, list):
        raise ValueError("bundle must be a list of plugin dicts")
    counts: dict[str, int] = {}
    for entry in bundle:
        mode = str(entry.get("execution_mode") or "unspecified")
        counts[mode] = counts.get(mode, 0) + 1
    total = len(bundle)
    shares = {m: round(c / total, 4) for m, c in sorted(counts.items())} if total else {}
    skewed_modes = [m for m, sh in shares.items() if total >= 3 and sh > max_share]
    return {
        "total_plugins": total,
        "counts": dict(sorted(counts.items())),
        "shares": shares,
        "balanced": len(skewed_modes) == 0,
        "skewed_modes": skewed_modes,
    }


def audit_bundle_composition(
    bundle: list[dict[str, Any]],
    overlap_threshold: float = 0.5,
) -> dict[str, Any]:
    """Audit missing dependencies, tag overlaps, and mode balance in a bundle."""
    if not isinstance(bundle, list):
        raise ValueError("bundle must be a list of plugin dicts")
    ids = {_pid(e) for e in bundle}
    missing_deps: list[dict[str, str]] = []
    for entry in bundle:
        pid = _pid(entry)
        deps = entry.get("dependencies") or []
        if isinstance(deps, dict):
            dep_list = list(deps.keys())
        elif isinstance(deps, list):
            dep_list = [str(d) for d in deps]
        else:
            dep_list = []
        for dep in dep_list:
            if dep not in ids:
                missing_deps.append({"plugin": pid, "missing_dependency": str(dep)})

    overlaps: list[dict[str, Any]] = []
    for i in range(len(bundle)):
        pi, ti = _pid(bundle[i]), _tag_set(bundle[i])
        for j in range(i + 1, len(bundle)):
            pj, tj = _pid(bundle[j]), _tag_set(bundle[j])
            union = ti | tj
            shared = sorted(ti & tj)
            jacc = (len(shared) / len(union)) if union else 0.0
            if shared and jacc >= overlap_threshold:
                overlaps.append({
                    "plugin_a": pi,
                    "plugin_b": pj,
                    "jaccard": round(jacc, 4),
                    "shared_tags": shared,
                })

    balance = balance_execution_modes(bundle)
    return {
        "plugin_count": len(bundle),
        "healthy": not missing_deps and not overlaps,
        "missing_dependencies": missing_deps,
        "high_overlaps": overlaps,
        "mode_balance": balance,
    }


def emit_install_manifest(bundle_name: str, bundle: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate a deterministic dependency-first install manifest with SHA-256 digest."""
    if not isinstance(bundle, list):
        raise ValueError("bundle must be a list of plugin dicts")
    by_id = {_pid(e): e for e in bundle}
    ordered: list[str] = []
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(pid: str) -> None:
        if pid in visited or pid in visiting or pid not in by_id:
            return
        visiting.add(pid)
        deps = by_id[pid].get("dependencies") or []
        dep_ids = list(deps.keys()) if isinstance(deps, dict) else [str(d) for d in deps]
        for d in sorted(dep_ids):
            visit(d)
        visiting.remove(pid)
        visited.add(pid)
        ordered.append(pid)

    for pid in sorted(by_id):
        visit(pid)

    install_steps = [
        {"order": idx, "id": pid, "version": str(by_id[pid].get("version", "1.0.0"))}
        for idx, pid in enumerate(ordered, start=1)
    ]
    payload = {"bundle_name": bundle_name, "plugins": install_steps}
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "bundle_name": bundle_name,
        "plugin_count": len(install_steps),
        "manifest_sha256": f"sha256-{digest}",
        "install_order": ordered,
        "plugins": install_steps,
    }


def compare_starter_packs(pack_a: list[dict[str, Any]], pack_b: list[dict[str, Any]]) -> dict[str, Any]:
    """Diff two starter packs by plugin IDs and categories."""
    if not isinstance(pack_a, list) or not isinstance(pack_b, list):
        raise ValueError("pack_a and pack_b must be lists")
    ids_a = {_pid(e) for e in pack_a}
    ids_b = {_pid(e) for e in pack_b}
    cats_a = {str(e.get("category", "")) for e in pack_a if e.get("category")}
    cats_b = {str(e.get("category", "")) for e in pack_b if e.get("category")}
    return {
        "shared_plugins": sorted(ids_a & ids_b),
        "only_in_a": sorted(ids_a - ids_b),
        "only_in_b": sorted(ids_b - ids_a),
        "shared_categories": sorted(cats_a & cats_b),
        "unique_categories_a": sorted(cats_a - cats_b),
        "unique_categories_b": sorted(cats_b - cats_a),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_role_bundle":
            res = build_role_bundle(
                str(args["role"]),
                args["catalog"],
                max_size=int(args.get("max_size", 8)),
            )
        elif tool_name == "audit_bundle_composition":
            res = audit_bundle_composition(
                args["bundle"],
                overlap_threshold=float(args.get("overlap_threshold", 0.5)),
            )
        elif tool_name == "balance_execution_modes":
            res = balance_execution_modes(args["bundle"], max_share=float(args.get("max_share", 0.75)))
        elif tool_name == "emit_install_manifest":
            res = emit_install_manifest(str(args["bundle_name"]), args["bundle"])
        elif tool_name == "compare_starter_packs":
            res = compare_starter_packs(args["pack_a"], args["pack_b"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Curated role-based plugin starter-pack builder")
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
