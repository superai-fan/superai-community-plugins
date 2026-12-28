"""Cross-plugin registry CycloneDX-lite inventory aggregator.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-sbom-merge"
_STDLIB_NAMES: frozenset[str] = frozenset(getattr(sys, "stdlib_module_names", ()))
_DEFAULT_ALLOW_LICENSES = frozenset({"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "PSF-2.0"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "merge_catalog_sbom",
        "description": "Merge plugin manifests and stdlib/dependency usage into a unified CycloneDX-lite SBOM.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "catalog_name": {"type": "string"},
                "python_version": {"type": "string"},
            },
        },
    },
    {
        "name": "diff_sbom_snapshots",
        "description": "Diff baseline vs updated catalog SBOM documents for component and license drift.",
        "inputSchema": {
            "type": "object",
            "required": ["baseline", "updated"],
            "properties": {
                "baseline": {"type": "object"},
                "updated": {"type": "object"},
            },
        },
    },
    {
        "name": "summarize_license_mix",
        "description": "Summarize component licenses and flag missing or non-allowlisted licenses.",
        "inputSchema": {
            "type": "object",
            "required": ["sbom"],
            "properties": {
                "sbom": {"type": "object"},
                "allowed_licenses": {"type": "array"},
            },
        },
    },
    {
        "name": "trace_component_usage",
        "description": "Trace which plugins depend on a given stdlib module or library component.",
        "inputSchema": {
            "type": "object",
            "required": ["sbom", "component_name"],
            "properties": {
                "sbom": {"type": "object"},
                "component_name": {"type": "string"},
            },
        },
    },
    {
        "name": "render_sbom_summary",
        "description": "Render a Markdown catalog SBOM inventory and license summary report.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "title": {"type": "string"},
            },
        },
    },
]


def _make_ref(kind: str, name: str, version: str) -> str:
    return f"{kind}:{name}@{version}"


def _merge_sbom(args: dict[str, Any]) -> dict[str, Any]:
    raw_plugins = args.get("plugins")
    if not isinstance(raw_plugins, list):
        raise ValueError("'plugins' must be a list.")
    catalog_name = str(args.get("catalog_name") or "superai-wave-a-catalog").strip()
    py_ver = str(args.get("python_version") or "3.12").strip()

    components_map: dict[str, dict[str, Any]] = {}
    dependencies_list: list[dict[str, Any]] = []
    seen_plugins = 0
    stdlib_counter: Counter[str] = Counter()

    for idx, entry in enumerate(raw_plugins):
        if not isinstance(entry, dict):
            raise ValueError(f"Plugin entry #{idx} must be an object.")
        slug = str(entry.get("slug") or entry.get("id") or "").strip()
        if not slug:
            raise ValueError(f"Plugin entry #{idx} requires 'slug' or 'id'.")
        version = str(entry.get("version") or "1.0.0").strip()
        lic = str(entry.get("license") or "UNKNOWN").strip()
        category = str(entry.get("category") or "general").strip()
        mode = str(entry.get("execution_mode") or "cloud_mcp").strip()
        p_ref = _make_ref("plugin", slug, version)
        seen_plugins += 1

        components_map[p_ref] = {
            "type": "application",
            "bom-ref": p_ref,
            "name": slug,
            "version": version,
            "licenses": [{"license": {"id": lic}}],
            "properties": [
                {"name": "category", "value": category},
                {"name": "execution_mode", "value": mode},
            ],
        }

        dep_refs: list[str] = []
        raw_deps = entry.get("dependencies") if "dependencies" in entry else entry.get("imports", [])
        if not isinstance(raw_deps, list):
            raise ValueError(f"Plugin {slug!r} dependencies must be a list.")
        for dep in sorted({str(d).strip() for d in raw_deps if str(d).strip()}):
            is_stdlib = dep.split(".")[0] in _STDLIB_NAMES
            dep_kind = "stdlib" if is_stdlib else "library"
            dep_ver = f"py{py_ver}" if is_stdlib else "unspecified"
            d_ref = _make_ref(dep_kind, dep, dep_ver)
            dep_refs.append(d_ref)
            if is_stdlib:
                stdlib_counter[dep] += 1
            if d_ref not in components_map:
                components_map[d_ref] = {
                    "type": "library",
                    "bom-ref": d_ref,
                    "name": dep,
                    "version": dep_ver,
                    "licenses": [{"license": {"id": "PSF-2.0" if is_stdlib else "UNKNOWN"}}],
                    "properties": [{"name": "origin", "value": dep_kind}],
                }
        dependencies_list.append({"ref": p_ref, "dependsOn": sorted(dep_refs)})

    components = [components_map[key] for key in sorted(components_map)]
    dependencies_list.sort(key=lambda d: d["ref"])
    digest_input = json.dumps({"components": components, "dependencies": dependencies_list}, sort_keys=True, ensure_ascii=False)
    serial_hex = hashlib.sha256(digest_input.encode("utf-8")).hexdigest()[:32]
    sbom = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": f"urn:digest:{serial_hex}",
        "metadata": {
            "component": {"type": "platform", "name": catalog_name, "version": "1.0.0"},
            "pythonVersion": py_ver,
        },
        "components": components,
        "dependencies": dependencies_list,
    }
    return {
        "sbom": sbom,
        "summary": {
            "plugin_count": seen_plugins,
            "component_count": len(components),
            "stdlib_component_count": sum(1 for c in components if c["bom-ref"].startswith("stdlib:")),
            "external_component_count": sum(1 for c in components if c["bom-ref"].startswith("library:")),
            "top_stdlib": dict(stdlib_counter.most_common(10)),
        },
    }


def _extract_license(comp: dict[str, Any]) -> str:
    lics = comp.get("licenses") or []
    if lics and isinstance(lics[0], dict):
        inner = lics[0].get("license")
        if isinstance(inner, dict) and inner.get("id"):
            return str(inner["id"])
    return "UNKNOWN"


def _tool_merge_catalog_sbom(args: dict[str, Any]) -> dict[str, Any]:
    return _merge_sbom(args)


def _tool_diff_sbom_snapshots(args: dict[str, Any]) -> dict[str, Any]:
    base = args.get("baseline")
    upd = args.get("updated")
    if not isinstance(base, dict) or not isinstance(upd, dict):
        raise ValueError("'baseline' and 'updated' must be SBOM objects.")
    base_by_name = {f"{c.get('type')}:{c.get('name')}": c for c in (base.get("components") or []) if isinstance(c, dict)}
    upd_by_name = {f"{c.get('type')}:{c.get('name')}": c for c in (upd.get("components") or []) if isinstance(c, dict)}

    added = sorted(set(upd_by_name) - set(base_by_name))
    removed = sorted(set(base_by_name) - set(upd_by_name))
    version_changed: list[dict[str, str]] = []
    license_changed: list[dict[str, str]] = []
    for key in sorted(set(base_by_name) & set(upd_by_name)):
        b_comp, u_comp = base_by_name[key], upd_by_name[key]
        if b_comp.get("version") != u_comp.get("version"):
            version_changed.append({"component": key, "from": str(b_comp.get("version")), "to": str(u_comp.get("version"))})
        b_lic, u_lic = _extract_license(b_comp), _extract_license(u_comp)
        if b_lic != u_lic:
            license_changed.append({"component": key, "from": b_lic, "to": u_lic})

    return {
        "added": added,
        "removed": removed,
        "version_changed": version_changed,
        "license_changed": license_changed,
        "summary": {
            "added_count": len(added),
            "removed_count": len(removed),
            "version_changed_count": len(version_changed),
            "license_changed_count": len(license_changed),
        },
    }


def _tool_summarize_license_mix(args: dict[str, Any]) -> dict[str, Any]:
    sbom = args.get("sbom")
    if not isinstance(sbom, dict):
        raise ValueError("'sbom' must be an object.")
    allow_raw = args.get("allowed_licenses")
    allow = {str(x).strip() for x in allow_raw} if isinstance(allow_raw, list) else set(_DEFAULT_ALLOW_LICENSES)
    counts: Counter[str] = Counter()
    flagged: list[dict[str, str]] = []

    for comp in sbom.get("components") or []:
        if not isinstance(comp, dict):
            continue
        lic = _extract_license(comp)
        counts[lic] += 1
        if lic not in allow:
            flagged.append({"name": str(comp.get("name")), "bom_ref": str(comp.get("bom-ref")), "license": lic})

    return {
        "license_counts": dict(counts.most_common()),
        "flagged_components": flagged,
        "summary": {
            "component_count": sum(counts.values()),
            "unique_licenses": len(counts),
            "flagged_count": len(flagged),
        },
    }


def _tool_trace_component_usage(args: dict[str, Any]) -> dict[str, Any]:
    sbom = args.get("sbom")
    target = str(args.get("component_name") or "").strip().lower()
    if not isinstance(sbom, dict) or not target:
        raise ValueError("Requires 'sbom' object and non-empty 'component_name'.")
    deps = sbom.get("dependencies") or []
    users: list[str] = []
    total_plugins = 0
    for rec in deps:
        if not isinstance(rec, dict):
            continue
        ref = str(rec.get("ref") or "")
        if ref.startswith("plugin:"):
            total_plugins += 1
        dep_refs = [str(d) for d in (rec.get("dependsOn") or [])]
        if any(d.split(":", 1)[-1].split("@", 1)[0].lower() == target for d in dep_refs):
            users.append(ref.split(":", 1)[-1].split("@", 1)[0])
    users.sort()
    return {
        "component_name": target,
        "used_by": users,
        "usage_count": len(users),
        "usage_share_pct": round(100.0 * len(users) / max(1, total_plugins), 1),
    }


def _tool_render_sbom_summary(args: dict[str, Any]) -> dict[str, Any]:
    merged = _merge_sbom(args)
    lics = _tool_summarize_license_mix({"sbom": merged["sbom"]})
    title = str(args.get("title") or "Catalog CycloneDX-lite SBOM Report").strip()
    sm = merged["summary"]
    lines = [
        f"# {title}",
        "",
        f"- Format: `CycloneDX 1.5` | Serial: `{merged['sbom']['serialNumber']}`",
        f"- Plugins: **{sm['plugin_count']}** | Total components: **{sm['component_count']}** (stdlib: `{sm['stdlib_component_count']}`, external: `{sm['external_component_count']}`)",
        f"- Flagged licenses: **{lics['summary']['flagged_count']}**",
        "",
        "## License Mix",
        "",
    ]
    for lic, count in lics["license_counts"].items():
        lines.append(f"- `{lic}`: **{count}**")
    if sm["top_stdlib"]:
        lines.extend(["", "## Top Stdlib Modules", ""])
        for mod, count in sm["top_stdlib"].items():
            lines.append(f"- `{mod}`: **{count}** plugins")
    return {"markdown": "\n".join(lines) + "\n", "summary": sm}


_DISPATCH = {
    "merge_catalog_sbom": _tool_merge_catalog_sbom,
    "diff_sbom_snapshots": _tool_diff_sbom_snapshots,
    "summarize_license_mix": _tool_summarize_license_mix,
    "trace_component_usage": _tool_trace_component_usage,
    "render_sbom_summary": _tool_render_sbom_summary,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="plugin-sbom-merge")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
