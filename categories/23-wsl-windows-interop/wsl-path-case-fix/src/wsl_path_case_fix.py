"""Cross-OS Import & Path Case Mismatch QA plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-path-case-fix"

BS = chr(92)
JS_IMPORT_RE = re.compile(
    r"""(?:import\s+(?:[^'"]+?\s+from\s+)?|export\s+[^'"]+?\s+from\s+|require\s*\(\s*)['"](\.\.?/[^'"]+)['"]"""
)
PY_IMPORT_RE = re.compile(r"^\s*from\s+(\.+[A-Za-z0-9_.]*)\s+import\s+", re.MULTILINE)
JS_CAND_EXTS = ("", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", "/index.ts", "/index.tsx", "/index.js")
PY_CAND_EXTS = (".py", "/__init__.py")
LANGS = ("js", "ts", "py")
SEVERITY_PENALTY = {"error": 22, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_import_cases",
        "description": "Audit Python and JS/TS relative import records against repo_files to catch Linux case-sensitivity breakages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Repository-relative file paths.",
                },
                "imports": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of import objects with source, specifier, and optional lang ('js', 'ts', 'py').",
                },
            },
            "required": ["repo_files", "imports"],
        },
    },
    {
        "name": "extract_relative_imports",
        "description": "Extract relative import specifiers from a Python or JS/TS source snippet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {
                    "type": "string",
                    "description": "Source code text.",
                },
                "lang": {
                    "type": "string",
                    "enum": ["js", "ts", "py"],
                    "description": "Language mode (default js).",
                },
            },
            "required": ["source"],
        },
    },
    {
        "name": "find_case_collisions",
        "description": "Detect paths inside repo_files that collide when compared case-insensitively.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Repository-relative file paths.",
                },
            },
            "required": ["repo_files"],
        },
    },
    {
        "name": "generate_case_patch_plan",
        "description": "Generate exact-case replacement plans for case-drifted import specifiers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Repository-relative file paths.",
                },
                "imports": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Import records with source, specifier, and optional lang.",
                },
            },
            "required": ["repo_files", "imports"],
        },
    },
]


def _norm(raw: str) -> str:
    clean = re.sub(r"/+", "/", raw.strip().replace(BS, "/"))
    while clean.startswith("./"):
        clean = clean[2:]
    return clean.strip("/")


def _build_index(repo_files: list[str]) -> tuple[set[str], dict[str, list[str]]]:
    if not isinstance(repo_files, list) or not all(isinstance(f, str) for f in repo_files):
        raise ValueError("repo_files must be a list of strings")
    exact: set[str] = set()
    by_lower: dict[str, list[str]] = {}
    for raw in repo_files:
        norm = _norm(raw)
        if not norm:
            continue
        if norm not in exact:
            exact.add(norm)
            by_lower.setdefault(norm.lower(), []).append(norm)
    for key in by_lower:
        by_lower[key].sort()
    return exact, by_lower


def _candidate_paths(source: str, specifier: str, lang: str) -> list[str]:
    src_dir = posixpath.dirname(_norm(source))
    if lang == "py":
        dots = len(specifier) - len(specifier.lstrip("."))
        mod_part = specifier[dots:].replace(".", "/")
        base_dir = src_dir
        for _ in range(max(0, dots - 1)):
            base_dir = posixpath.dirname(base_dir)
        joined = posixpath.normpath(posixpath.join(base_dir, mod_part)) if mod_part else base_dir
        return [posixpath.normpath(f"{joined}{ext}").lstrip("./") for ext in PY_CAND_EXTS]

    spec_clean = specifier.replace(BS, "/")
    joined = posixpath.normpath(posixpath.join(src_dir, spec_clean)) if src_dir else posixpath.normpath(spec_clean)
    return [posixpath.normpath(f"{joined}{ext}").lstrip("./") for ext in JS_CAND_EXTS]


def _specifier_from_canonical(source: str, canonical_file: str, orig_spec: str, lang: str) -> str:
    src_dir = posixpath.dirname(_norm(source))
    rel = posixpath.relpath(canonical_file, src_dir) if src_dir else canonical_file
    if lang == "py":
        up = 0
        parts = rel.split("/")
        while parts and parts[0] == "..":
            up += 1
            parts.pop(0)
        if parts and parts[-1] == "__init__.py":
            parts.pop()
        elif parts and parts[-1].endswith(".py"):
            parts[-1] = parts[-1][:-3]
        prefix = "." * (up + 1)
        return prefix + ".".join(parts)

    has_ext = bool(posixpath.splitext(orig_spec)[1])
    if not has_ext:
        if rel.endswith(("/index.ts", "/index.tsx", "/index.js")):
            rel = rel.rsplit("/", 1)[0]
        else:
            for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"):
                if rel.endswith(ext):
                    rel = rel[: -len(ext)]
                    break
    if not rel.startswith((".", "/")):
        rel = f"./{rel}"
    return rel


def extract_relative_imports(source: str, lang: str = "js") -> dict[str, Any]:
    """Extract relative import specifiers from a source code string."""
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    mode = lang.strip().lower() if isinstance(lang, str) else ""
    if mode not in LANGS:
        raise ValueError(f"lang must be one of {LANGS}")

    hits = PY_IMPORT_RE.findall(source) if mode == "py" else JS_IMPORT_RE.findall(source)
    unique = list(dict.fromkeys(hits))
    return {"lang": mode, "count": len(unique), "specifiers": unique}


def find_case_collisions(repo_files: list[str]) -> dict[str, Any]:
    """Identify groups of repository paths differing only by case."""
    _exact, by_lower = _build_index(repo_files)
    collisions = [
        {"lower_key": key, "paths": paths}
        for key, paths in sorted(by_lower.items())
        if len(paths) > 1
    ]
    return {
        "file_count": len(_exact),
        "collision_count": len(collisions),
        "collisions": collisions,
        "status": "pass" if not collisions else "fail",
    }


def audit_import_cases(
    repo_files: list[str],
    imports: list[dict[str, str]],
) -> dict[str, Any]:
    """Audit import records against repo_files for case mismatches and missing targets."""
    exact, by_lower = _build_index(repo_files)
    if not isinstance(imports, list):
        raise ValueError("imports must be a list of objects")

    findings: list[dict[str, str]] = []
    matched_count = 0

    for idx, raw in enumerate(imports):
        if not isinstance(raw, dict):
            raise ValueError(f"import at index {idx} must be an object")
        source = str(raw.get("source", "")).strip()
        spec = str(raw.get("specifier", "")).strip()
        lang = str(raw.get("lang", "py" if source.endswith(".py") else "js")).strip().lower()
        if lang not in LANGS:
            raise ValueError(f"unsupported lang '{lang}' at index {idx}")
        if not source or not spec:
            raise ValueError(f"import at index {idx} requires non-empty source and specifier")

        label = f"{_norm(source)} :: {spec}"
        if BS in spec:
            findings.append(
                {
                    "code": "BACKSLASH_IN_IMPORT",
                    "severity": "warning",
                    "target": label,
                    "message": "Import specifier uses backslash separator.",
                }
            )
        cands = _candidate_paths(source, spec, lang)
        exact_hit = next((c for c in cands if c in exact), None)
        if exact_hit:
            matched_count += 1
            continue
        case_hit = next((by_lower[c.lower()][0] for c in cands if c.lower() in by_lower), None)
        if case_hit:
            suggested = _specifier_from_canonical(source, case_hit, spec, lang)
            findings.append(
                {
                    "code": "IMPORT_CASE_MISMATCH",
                    "severity": "error",
                    "target": label,
                    "canonical": case_hit,
                    "suggested": suggested,
                    "message": f"Import '{spec}' matches '{case_hit}' only case-insensitively; use '{suggested}'.",
                }
            )
            continue
        findings.append(
            {
                "code": "IMPORT_TARGET_MISSING",
                "severity": "error",
                "target": label,
                "message": f"Import '{spec}' from '{_norm(source)}' did not match any file in repo_files.",
            }
        )

    counts = {"error": 0, "warning": 0, "info": 0}
    score = 100
    for item in findings:
        sev = item["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        score -= SEVERITY_PENALTY.get(sev, 0)
    score = max(0, score)

    return {
        "import_count": len(imports),
        "exact_match_count": matched_count,
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def generate_case_patch_plan(
    repo_files: list[str],
    imports: list[dict[str, str]],
) -> dict[str, Any]:
    """Emit structured replacement patches for case-mismatched imports."""
    audit = audit_import_cases(repo_files, imports)
    patches = [
        {
            "target": f["target"],
            "canonical_file": f["canonical"],
            "replacement": f["suggested"],
        }
        for f in audit["findings"]
        if f["code"] == "IMPORT_CASE_MISMATCH"
    ]
    return {"patch_count": len(patches), "patches": patches}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_import_cases":
        return audit_import_cases(repo_files=args["repo_files"], imports=args["imports"])
    if name == "extract_relative_imports":
        return extract_relative_imports(source=args["source"], lang=args.get("lang", "js"))
    if name == "find_case_collisions":
        return find_case_collisions(repo_files=args["repo_files"])
    if name == "generate_case_patch_plan":
        return generate_case_patch_plan(repo_files=args["repo_files"], imports=args["imports"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Import & Path Case Mismatch QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to execute")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        parsed = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
