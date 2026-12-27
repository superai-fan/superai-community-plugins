"""Pure-stdlib multi-plugin SPDX compliance matrix and THIRD_PARTY_NOTICES.md builder."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-dep-license-notice"

_SPDX_CATALOG: dict[str, dict[str, Any]] = {
    "MIT": {"category": "permissive", "copyleft": False, "notice_required": True, "patent_grant": False},
    "BSD-2-CLAUSE": {"category": "permissive", "copyleft": False, "notice_required": True, "patent_grant": False},
    "BSD-3-CLAUSE": {"category": "permissive", "copyleft": False, "notice_required": True, "patent_grant": False},
    "ISC": {"category": "permissive", "copyleft": False, "notice_required": True, "patent_grant": False},
    "APACHE-2.0": {"category": "permissive", "copyleft": False, "notice_required": True, "patent_grant": True},
    "UNLICENSE": {"category": "permissive", "copyleft": False, "notice_required": False, "patent_grant": False},
    "CC0-1.0": {"category": "permissive", "copyleft": False, "notice_required": False, "patent_grant": False},
    "MPL-2.0": {"category": "weak_copyleft", "copyleft": True, "notice_required": True, "patent_grant": True},
    "LGPL-2.1-ONLY": {"category": "weak_copyleft", "copyleft": True, "notice_required": True, "patent_grant": False},
    "LGPL-3.0-ONLY": {"category": "weak_copyleft", "copyleft": True, "notice_required": True, "patent_grant": True},
    "EPL-2.0": {"category": "weak_copyleft", "copyleft": True, "notice_required": True, "patent_grant": True},
    "GPL-2.0-ONLY": {"category": "strong_copyleft", "copyleft": True, "notice_required": True, "patent_grant": False},
    "GPL-3.0-ONLY": {"category": "strong_copyleft", "copyleft": True, "notice_required": True, "patent_grant": True},
    "GPL-3.0-OR-LATER": {"category": "strong_copyleft", "copyleft": True, "notice_required": True, "patent_grant": True},
    "AGPL-3.0-ONLY": {"category": "strong_copyleft", "copyleft": True, "notice_required": True, "patent_grant": True},
    "SSPL-1.0": {"category": "strong_copyleft", "copyleft": True, "notice_required": True, "patent_grant": False},
    "PROPRIETARY": {"category": "proprietary", "copyleft": False, "notice_required": True, "patent_grant": False},
}

_ALIASES: dict[str, str] = {
    "APACHE2": "APACHE-2.0",
    "APACHE 2.0": "APACHE-2.0",
    "BSD-3": "BSD-3-CLAUSE",
    "BSD-2": "BSD-2-CLAUSE",
    "GPL-3.0": "GPL-3.0-ONLY",
    "GPLV3": "GPL-3.0-ONLY",
    "AGPL-3.0": "AGPL-3.0-ONLY",
    "LGPL-3.0": "LGPL-3.0-ONLY",
    "COMMERCIAL": "PROPRIETARY",
}

_NOTICE_TEMPLATES: dict[str, str] = {
    "MIT": "Licensed under the MIT License; include copyright and permission notice.",
    "APACHE-2.0": "Licensed under the Apache License, Version 2.0; retain NOTICE and license text.",
    "BSD-3-CLAUSE": "Licensed under the BSD 3-Clause License; retain copyright and disclaimer.",
    "BSD-2-CLAUSE": "Licensed under the BSD 2-Clause License; retain copyright and disclaimer.",
    "ISC": "Licensed under the ISC License; retain copyright and permission notice.",
    "MPL-2.0": "Licensed under the Mozilla Public License 2.0; disclose modified MPL files.",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_spdx_license",
        "description": "Classify an SPDX license identifier into risk category, copyleft status, and obligations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spdx": {"type": "string"},
            },
            "required": ["spdx"],
        },
    },
    {
        "name": "audit_license_compliance",
        "description": "Audit component licenses against project distribution policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "components": {"type": "array", "items": {"type": "object"}},
                "allow_weak_copyleft": {"type": "boolean"},
                "allow_strong_copyleft": {"type": "boolean"},
                "allow_unknown": {"type": "boolean"},
            },
            "required": ["components"],
        },
    },
    {
        "name": "build_spdx_matrix",
        "description": "Summarize SPDX license distribution across a list of plugins or dependencies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "components": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["components"],
        },
    },
    {
        "name": "generate_third_party_notices",
        "description": "Aggregate component attributions into a publishable THIRD_PARTY_NOTICES.md document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "components": {"type": "array", "items": {"type": "object"}},
                "project_name": {"type": "string"},
            },
            "required": ["components"],
        },
    },
    {
        "name": "check_notice_completeness",
        "description": "Verify an existing THIRD_PARTY_NOTICES.md covers every declared component and license.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notice_markdown": {"type": "string"},
                "components": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["notice_markdown", "components"],
        },
    },
]


def _normalize_spdx(raw: str) -> str:
    cleaned = str(raw or "").strip().upper()
    return _ALIASES.get(cleaned, cleaned)


def classify_spdx_license(spdx: str) -> dict[str, Any]:
    """Classify an SPDX license string."""
    if not isinstance(spdx, str) or not spdx.strip():
        return {
            "spdx": "",
            "canonical": "",
            "category": "missing",
            "copyleft": False,
            "notice_required": True,
            "patent_grant": False,
            "recognized": False,
        }
    canon = _normalize_spdx(spdx)
    info = _SPDX_CATALOG.get(canon)
    if not info:
        return {
            "spdx": spdx.strip(),
            "canonical": canon,
            "category": "unknown",
            "copyleft": False,
            "notice_required": True,
            "patent_grant": False,
            "recognized": False,
        }
    return {
        "spdx": spdx.strip(),
        "canonical": canon,
        "category": info["category"],
        "copyleft": info["copyleft"],
        "notice_required": info["notice_required"],
        "patent_grant": info["patent_grant"],
        "recognized": True,
    }


def _validate_components(components: Any) -> list[dict[str, str]]:
    if not isinstance(components, list):
        raise ValueError("components must be a list of objects")
    out: list[dict[str, str]] = []
    for item in components:
        if not isinstance(item, dict) or not item.get("name"):
            raise ValueError("Each component must be an object with a non-empty 'name'")
        out.append({
            "name": str(item["name"]).strip(),
            "version": str(item.get("version", "")).strip(),
            "license": str(item.get("license", "")).strip(),
            "author": str(item.get("author", "Open-Source Contributors")).strip(),
            "notice": str(item.get("notice", "")).strip(),
        })
    return out


def audit_license_compliance(
    components: list[dict[str, Any]],
    allow_weak_copyleft: bool = True,
    allow_strong_copyleft: bool = False,
    allow_unknown: bool = False,
) -> dict[str, Any]:
    """Audit component licenses against project distribution policy."""
    items = _validate_components(components)
    violations: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    for comp in items:
        cls = classify_spdx_license(comp["license"])
        cat = cls["category"]
        if cat == "missing":
            violations.append({"component": comp["name"], "license": "", "reason": "missing_license"})
        elif cat == "unknown" and not allow_unknown:
            violations.append({"component": comp["name"], "license": cls["spdx"], "reason": "unknown_spdx"})
        elif cat == "strong_copyleft" and not allow_strong_copyleft:
            violations.append({"component": comp["name"], "license": cls["canonical"], "reason": "strong_copyleft_blocked"})
        elif cat == "proprietary":
            warnings.append({"component": comp["name"], "license": cls["canonical"], "reason": "proprietary_review"})
        elif cat == "weak_copyleft":
            if not allow_weak_copyleft:
                violations.append({"component": comp["name"], "license": cls["canonical"], "reason": "weak_copyleft_blocked"})
            else:
                warnings.append({"component": comp["name"], "license": cls["canonical"], "reason": "weak_copyleft_notice"})

    return {
        "total_components": len(items),
        "compliant": len(violations) == 0,
        "violation_count": len(violations),
        "warning_count": len(warnings),
        "violations": violations,
        "warnings": warnings,
    }


def build_spdx_matrix(components: list[dict[str, Any]]) -> dict[str, Any]:
    """Build SPDX category and identifier matrix."""
    items = _validate_components(components)
    by_category: dict[str, int] = {}
    by_license: dict[str, list[str]] = {}
    for comp in items:
        cls = classify_spdx_license(comp["license"])
        cat = cls["category"]
        lic = cls["canonical"] or "UNSPECIFIED"
        by_category[cat] = by_category.get(cat, 0) + 1
        by_license.setdefault(lic, []).append(comp["name"])

    total = len(items)
    rows = [
        {
            "license": lic,
            "category": classify_spdx_license("" if lic == "UNSPECIFIED" else lic)["category"],
            "count": len(names),
            "share_pct": round((len(names) / total) * 100.0, 2) if total else 0.0,
            "components": sorted(names),
        }
        for lic, names in sorted(by_license.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]
    return {
        "total_components": total,
        "categories": dict(sorted(by_category.items())),
        "licenses": rows,
    }


def generate_third_party_notices(
    components: list[dict[str, Any]],
    project_name: str = "SuperAI Plugin Distribution",
) -> dict[str, Any]:
    """Render publishable THIRD_PARTY_NOTICES.md grouped by license."""
    items = _validate_components(components)
    grouped: dict[str, list[dict[str, str]]] = {}
    for comp in items:
        lic = classify_spdx_license(comp["license"])["canonical"] or "UNSPECIFIED"
        grouped.setdefault(lic, []).append(comp)

    lines = [
        f"# Third-Party Notices — {project_name}",
        "",
        f"Total components attributed: {len(items)}",
        "",
    ]
    for lic in sorted(grouped):
        lines.append(f"## {lic}")
        tmpl = _NOTICE_TEMPLATES.get(lic)
        if tmpl:
            lines.append(tmpl)
        lines.append("")
        for comp in sorted(grouped[lic], key=lambda c: c["name"]):
            ver_txt = f" `{comp['version']}`" if comp["version"] else ""
            lines.append(f"- **{comp['name']}**{ver_txt} — {comp['author']}")
            if comp["notice"]:
                lines.append(f"  - {comp['notice']}")
        lines.append("")

    return {
        "project_name": project_name,
        "component_count": len(items),
        "license_count": len(grouped),
        "markdown": "\n".join(lines).strip(),
    }


def check_notice_completeness(
    notice_markdown: str,
    components: list[dict[str, Any]],
) -> dict[str, Any]:
    """Verify THIRD_PARTY_NOTICES.md mentions every component and license."""
    if not isinstance(notice_markdown, str):
        raise ValueError("notice_markdown must be a string")
    items = _validate_components(components)
    low = notice_markdown.lower()
    missing_components: list[str] = []
    missing_licenses: list[str] = []

    for comp in items:
        if comp["name"].lower() not in low:
            missing_components.append(comp["name"])
        lic = classify_spdx_license(comp["license"])["canonical"]
        if lic and lic.lower() not in low:
            missing_licenses.append(f"{comp['name']}:{lic}")

    return {
        "complete": not missing_components and not missing_licenses,
        "checked_count": len(items),
        "missing_components": missing_components,
        "missing_licenses": missing_licenses,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "classify_spdx_license":
            res = classify_spdx_license(str(args["spdx"]))
        elif tool_name == "audit_license_compliance":
            res = audit_license_compliance(
                args["components"],
                allow_weak_copyleft=bool(args.get("allow_weak_copyleft", True)),
                allow_strong_copyleft=bool(args.get("allow_strong_copyleft", False)),
                allow_unknown=bool(args.get("allow_unknown", False)),
            )
        elif tool_name == "build_spdx_matrix":
            res = build_spdx_matrix(args["components"])
        elif tool_name == "generate_third_party_notices":
            res = generate_third_party_notices(
                args["components"],
                project_name=str(args.get("project_name", "SuperAI Plugin Distribution")),
            )
        elif tool_name == "check_notice_completeness":
            res = check_notice_completeness(args["notice_markdown"], args["components"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-plugin SPDX license and notice builder")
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
