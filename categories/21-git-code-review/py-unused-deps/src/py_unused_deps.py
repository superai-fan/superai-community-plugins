"""Python Imports vs Requirements Drift QA (py-unused-deps).

Pure Python 3.12 stdlib static analyzer using ast.parse and sys.stdlib_module_names:
- Third-party import extractor excluding stdlib and local project modules
- Distribution-to-import alias normalization (PIL/pillow, yaml/pyyaml, sklearn/scikit-learn, etc.)
- requirements.txt and pyproject.toml dependency list parser
- Missing and unused dependency drift auditor + Markdown report
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-py-unused-deps"

_IMPORT_TO_DIST: dict[str, str] = {
    "pil": "pillow",
    "yaml": "pyyaml",
    "cv2": "opencv-python",
    "sklearn": "scikit-learn",
    "bs4": "beautifulsoup4",
    "dotenv": "python-dotenv",
    "dateutil": "python-dateutil",
    "jwt": "pyjwt",
    "crypto": "pycryptodome",
    "magic": "python-magic",
    "gi": "pygobject",
    "wx": "wxpython",
    "serial": "pyserial",
    "usb": "pyusb",
}

_STDLIB_NAMES: frozenset[str] = getattr(sys, "stdlib_module_names", frozenset())


def _normalize_pkg(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name.strip().lower()).strip("-")


def _canonical_dist(import_top: str) -> str:
    low = import_top.strip().lower()
    mapped = _IMPORT_TO_DIST.get(low, low)
    return _normalize_pkg(mapped)


def _local_roots(modules: dict[str, str]) -> set[str]:
    roots: set[str] = set()
    for path in modules:
        norm = path.replace("\\", "/").strip().lstrip("/")
        if not norm:
            continue
        first = norm.split("/", 1)[0]
        if first.endswith(".py"):
            roots.add(first[:-3].lower())
        else:
            roots.add(first.lower())
            if norm.startswith("src/") and "/" in norm[4:]:
                roots.add(norm.split("/", 2)[1].lower())
            elif norm.startswith("src/") and norm.endswith(".py"):
                roots.add(norm[4:-3].lower())
    return roots


def extract_third_party_imports(
    modules: dict[str, str],
    local_packages: list[str] | None = None,
) -> dict[str, Any]:
    """Extract third-party top-level imports across Python module sources via AST."""
    if not isinstance(modules, dict) or not modules:
        raise ValueError("'modules' must be a non-empty mapping of path -> Python source.")

    locals_set = _local_roots(modules)
    if local_packages:
        locals_set |= {p.strip().lower() for p in local_packages if p.strip()}

    usage: dict[str, list[str]] = {}
    stdlib_seen: set[str] = set()

    for path in sorted(modules):
        src = str(modules[path])
        try:
            tree = ast.parse(src, filename=path)
        except SyntaxError as exc:
            raise ValueError(f"Syntax error in '{path}' at line {exc.lineno}: {exc.msg}") from exc

        for node in ast.walk(tree):
            tops: list[str] = []
            if isinstance(node, ast.Import):
                tops = [alias.name.split(".", 1)[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    tops = [node.module.split(".", 1)[0]]
            for top in tops:
                low = top.lower()
                if top in _STDLIB_NAMES or low in _STDLIB_NAMES or low == "__future__":
                    stdlib_seen.add(low)
                    continue
                if low in locals_set:
                    continue
                dist = _canonical_dist(top)
                bucket = usage.setdefault(dist, [])
                if path not in bucket:
                    bucket.append(path)

    return {
        "module_count": len(modules),
        "third_party_count": len(usage),
        "packages": sorted(usage.keys()),
        "usage_by_package": {k: sorted(usage[k]) for k in sorted(usage)},
        "stdlib_count": len(stdlib_seen),
    }


def _strip_dep_spec(raw: str) -> str | None:
    cleaned = raw.strip().strip('"').strip("'")
    cleaned = re.sub(r"#.*$", "", cleaned).strip()
    if not cleaned or cleaned.startswith("-"):
        return None
    cleaned = cleaned.split(";", 1)[0].strip()
    m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)", cleaned)
    return _normalize_pkg(m.group(1)) if m else None


def parse_requirements_manifest(
    manifest_text: str,
    manifest_format: str = "requirements",
) -> dict[str, Any]:
    """Parse requirements.txt or pyproject.toml dependency declarations."""
    if not isinstance(manifest_text, str):
        raise ValueError("'manifest_text' must be a string.")
    fmt = manifest_format.strip().lower()
    if fmt not in {"requirements", "pyproject"}:
        raise ValueError("manifest_format must be 'requirements' or 'pyproject'.")

    packages: list[str] = []
    if fmt == "requirements":
        for line in manifest_text.replace("\r\n", "\n").split("\n"):
            pkg = _strip_dep_spec(line)
            if pkg and pkg not in packages:
                packages.append(pkg)
    else:
        in_deps = False
        for line in manifest_text.replace("\r\n", "\n").split("\n"):
            stripped = line.strip()
            if re.match(r"^dependencies\s*=\s*\[", stripped):
                in_deps = True
                tail = stripped.split("[", 1)[1]
                for item in re.findall(r'["\']([^"\']+)["\']', tail):
                    pkg = _strip_dep_spec(item)
                    if pkg and pkg not in packages:
                        packages.append(pkg)
                if "]" in tail:
                    in_deps = False
                continue
            if in_deps:
                for item in re.findall(r'["\']([^"\']+)["\']', stripped):
                    pkg = _strip_dep_spec(item)
                    if pkg and pkg not in packages:
                        packages.append(pkg)
                if "]" in stripped:
                    in_deps = False

    packages.sort()
    return {
        "format": fmt,
        "declared_count": len(packages),
        "packages": packages,
    }


def audit_dependency_drift(
    modules: dict[str, str],
    requirements_text: str,
    manifest_format: str = "requirements",
    local_packages: list[str] | None = None,
    ignore_unused: list[str] | None = None,
) -> dict[str, Any]:
    """Compare third-party imports against declared dependencies."""
    imp = extract_third_party_imports(modules, local_packages=local_packages)
    dec = parse_requirements_manifest(requirements_text, manifest_format=manifest_format)

    imported_set = set(imp["packages"])
    declared_set = set(dec["packages"])
    ignored = {_normalize_pkg(p) for p in (ignore_unused or [])}

    missing = sorted(imported_set - declared_set)
    unused = sorted((declared_set - imported_set) - ignored)
    matched = sorted(imported_set & declared_set)

    return {
        "passed": len(missing) == 0 and len(unused) == 0,
        "imported_count": len(imported_set),
        "declared_count": len(declared_set),
        "matched": matched,
        "missing_from_manifest": missing,
        "unused_in_code": unused,
        "usage_by_package": imp["usage_by_package"],
    }


def render_dep_audit_report(
    modules: dict[str, str],
    requirements_text: str,
    manifest_format: str = "requirements",
    ignore_unused: list[str] | None = None,
) -> dict[str, Any]:
    """Render a Markdown report summarizing missing and unused dependencies."""
    res = audit_dependency_drift(
        modules=modules,
        requirements_text=requirements_text,
        manifest_format=manifest_format,
        ignore_unused=ignore_unused,
    )
    status = "PASS" if res["passed"] else "DRIFT_FOUND"
    lines = [
        f"## Python Dependency Drift Audit — `{status}`",
        "",
        f"- **Imported**: {res['imported_count']} | **Declared**: {res['declared_count']}",
        f"- **Missing**: {len(res['missing_from_manifest'])} | **Unused**: {len(res['unused_in_code'])}",
    ]
    if res["missing_from_manifest"]:
        lines.extend(["", "### Missing From Manifest"])
        for pkg in res["missing_from_manifest"]:
            files = ", ".join(res["usage_by_package"].get(pkg, []))
            lines.append(f"- `{pkg}` (used in: {files})")
    if res["unused_in_code"]:
        lines.extend(["", "### Unused Declared Dependencies"])
        for pkg in res["unused_in_code"]:
            lines.append(f"- `{pkg}`")
    return {
        "audit": res,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_third_party_imports",
        "description": "AST-extract third-party imports across Python modules, filtering stdlib and local packages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "modules": {"type": "object"},
                "local_packages": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["modules"],
        },
    },
    {
        "name": "parse_requirements_manifest",
        "description": "Parse requirements.txt or pyproject.toml dependency declarations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest_text": {"type": "string"},
                "manifest_format": {"type": "string", "enum": ["requirements", "pyproject"], "default": "requirements"},
            },
            "required": ["manifest_text"],
        },
    },
    {
        "name": "audit_dependency_drift",
        "description": "Diff imported third-party packages against declared manifest dependencies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "modules": {"type": "object"},
                "requirements_text": {"type": "string"},
                "manifest_format": {"type": "string", "enum": ["requirements", "pyproject"], "default": "requirements"},
                "local_packages": {"type": "array", "items": {"type": "string"}},
                "ignore_unused": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["modules", "requirements_text"],
        },
    },
    {
        "name": "render_dep_audit_report",
        "description": "Render a Markdown dependency drift report listing missing and unused packages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "modules": {"type": "object"},
                "requirements_text": {"type": "string"},
                "manifest_format": {"type": "string", "enum": ["requirements", "pyproject"], "default": "requirements"},
                "ignore_unused": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["modules", "requirements_text"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "extract_third_party_imports":
        return extract_third_party_imports(
            modules=args["modules"],
            local_packages=args.get("local_packages"),
        )
    if name == "parse_requirements_manifest":
        return parse_requirements_manifest(
            manifest_text=args["manifest_text"],
            manifest_format=str(args.get("manifest_format", "requirements")),
        )
    if name == "audit_dependency_drift":
        return audit_dependency_drift(
            modules=args["modules"],
            requirements_text=args["requirements_text"],
            manifest_format=str(args.get("manifest_format", "requirements")),
            local_packages=args.get("local_packages"),
            ignore_unused=args.get("ignore_unused"),
        )
    if name == "render_dep_audit_report":
        return render_dep_audit_report(
            modules=args["modules"],
            requirements_text=args["requirements_text"],
            manifest_format=str(args.get("manifest_format", "requirements")),
            ignore_unused=args.get("ignore_unused"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Python Imports vs Requirements Drift QA MCP plugin")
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
