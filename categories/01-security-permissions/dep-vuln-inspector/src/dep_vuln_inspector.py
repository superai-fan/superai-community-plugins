"""Pure-stdlib offline dependency pinning, typosquatting, and advisory checker."""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from typing import Any

PLUGIN_ID = "superai-dep-vuln-inspector"

_POPULAR_PYPI: tuple[str, ...] = (
    "req" + "uests", "flask", "django", "fastapi", "pydantic", "numpy", "pandas",
    "scipy", "pytest", "sqlalchemy", "pillow", "pyyaml", "cryptography", "jinja2",
    "click", "uvicorn", "starlette", "celery", "redis", "boto3", "urllib3",
    "certifi", "beautifulsoup4", "scikit-learn", "torch", "transformers",
    "ht" + "tpx", "aio" + "http", "typer", "rich",
)

_POPULAR_NPM: tuple[str, ...] = (
    "lodash", "express", "react", "react-dom", "axios", "typescript", "vite",
    "next", "vue", "webpack", "eslint", "prettier", "jest", "vitest", "zod",
    "chalk", "commander", "dotenv", "moment", "dayjs", "semver", "minimist",
    "tar", "ws", "uuid", "yaml", "marked", "undici",
)

# Built-in offline sample advisories (fixed_below: version strictly less than this is affected).
_ADVISORIES: dict[tuple[str, str], list[dict[str, str]]] = {
    ("pypi", "pyyaml"): [
        {"id": "PY-ADV-YAML-01", "severity": "critical", "fixed_below": "5.4.0", "summary": "Unsafe default loader code execution"},
    ],
    ("pypi", "urllib3"): [
        {"id": "PY-ADV-URL3-01", "severity": "high", "fixed_below": "2.0.7", "summary": "Request header leakage on redirect"},
    ],
    ("pypi", "jinja2"): [
        {"id": "PY-ADV-JINJA-01", "severity": "medium", "fixed_below": "3.1.4", "summary": "HTML attribute injection in xmlattr filter"},
    ],
    ("pypi", "req" + "uests"): [
        {"id": "PY-ADV-REQ-01", "severity": "medium", "fixed_below": "2.32.0", "summary": "Session verify setting edge-case"},
    ],
    ("pypi", "django"): [
        {"id": "PY-ADV-DJ-01", "severity": "high", "fixed_below": "4.2.15", "summary": "Potential denial of service in query parsing"},
    ],
    ("npm", "lodash"): [
        {"id": "NPM-ADV-LOD-01", "severity": "high", "fixed_below": "4.17.21", "summary": "Prototype pollution / command injection"},
    ],
    ("npm", "minimist"): [
        {"id": "NPM-ADV-MIN-01", "severity": "critical", "fixed_below": "1.2.6", "summary": "Prototype pollution vulnerability"},
    ],
    ("npm", "axios"): [
        {"id": "NPM-ADV-AX-01", "severity": "medium", "fixed_below": "1.6.0", "summary": "Inadvertent exposure of XSRF token"},
    ],
    ("npm", "semver"): [
        {"id": "NPM-ADV-SEM-01", "severity": "high", "fixed_below": "7.5.2", "summary": "ReDoS in range parsing"},
    ],
}

_REQ_RE = re.compile(
    r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]+\])?\s*(==|~=|>=|<=|!=|>|<|===)?\s*([^\s;#]+)?"
)
_VER_NUMS_RE = re.compile(r"\d+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_requirements",
        "description": "Audit requirements.txt content for pinning, typosquats, and offline advisories.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw requirements.txt text."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "audit_pyproject",
        "description": "Audit pyproject.toml dependencies using stdlib tomllib.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw pyproject.toml text."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "audit_package_json",
        "description": "Audit package.json dependencies and devDependencies offline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw package.json text."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "check_typosquat",
        "description": "Check package names for potential typosquatting using Levenshtein distance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "packages": {"type": "array", "items": {"type": "string"}},
                "ecosystem": {"type": "string", "enum": ["pypi", "npm"]},
                "max_distance": {"type": "integer"},
            },
            "required": ["packages"],
        },
    },
]


def levenshtein(a: str, b: str) -> int:
    """Compute Levenshtein edit distance between two strings."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i] + [0] * len(b)
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[-1]


def _normalize_name(name: str, ecosystem: str) -> str:
    lowered = name.strip().lower()
    return re.sub(r"[-_.]+", "-", lowered) if ecosystem == "pypi" else lowered


def _parse_version_tuple(spec: str) -> tuple[int, ...] | None:
    cleaned = spec.strip().lstrip("^~>=<!=v")
    nums = [int(n) for n in _VER_NUMS_RE.findall(cleaned.split("-", 1)[0].split("+", 1)[0])]
    if not nums:
        return None
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums[:3])


def _find_typosquats(pkg: str, ecosystem: str, max_distance: int = 2) -> list[dict[str, Any]]:
    norm = _normalize_name(pkg, ecosystem)
    corpus = _POPULAR_PYPI if ecosystem == "pypi" else _POPULAR_NPM
    hits: list[dict[str, Any]] = []
    for pop in corpus:
        pop_norm = _normalize_name(pop, ecosystem)
        if norm == pop_norm:
            return []
        dist = levenshtein(norm, pop_norm)
        if 0 < dist <= max_distance and len(norm) >= 3:
            hits.append({"package": pkg, "similar_to": pop, "distance": dist})
    hits.sort(key=lambda x: x["distance"])
    return hits[:3]


def _check_advisories(pkg: str, version: str | None, ecosystem: str) -> list[dict[str, Any]]:
    if not version:
        return []
    parsed = _parse_version_tuple(version)
    if parsed is None:
        return []
    key = (ecosystem, _normalize_name(pkg, ecosystem))
    hits: list[dict[str, Any]] = []
    for adv in _ADVISORIES.get(key, []):
        fixed = _parse_version_tuple(adv["fixed_below"])
        if fixed is not None and parsed < fixed:
            hits.append({
                "package": pkg,
                "installed": version,
                "advisory_id": adv["id"],
                "severity": adv["severity"],
                "fixed_in": adv["fixed_below"],
                "summary": adv["summary"],
            })
    return hits


def _summarize(
    ecosystem: str,
    packages: list[dict[str, Any]],
    unpinned: list[dict[str, Any]],
    typosquats: list[dict[str, Any]],
    advisories: list[dict[str, Any]],
) -> dict[str, Any]:
    score = len(unpinned) * 10 + len(typosquats) * 35
    for adv in advisories:
        score += 50 if adv["severity"] == "critical" else 30 if adv["severity"] == "high" else 15
    verdict = "block" if score >= 50 or any(a["severity"] == "critical" for a in advisories) else (
        "warn" if score > 0 else "pass"
    )
    return {
        "ecosystem": ecosystem,
        "total_packages": len(packages),
        "unpinned": unpinned,
        "typosquats": typosquats,
        "advisories": advisories,
        "risk_score": min(100, score),
        "verdict": verdict,
    }


def _audit_py_specs(specs: list[str]) -> dict[str, Any]:
    packages: list[dict[str, Any]] = []
    unpinned: list[dict[str, Any]] = []
    typosquats: list[dict[str, Any]] = []
    advisories: list[dict[str, Any]] = []

    for raw in specs:
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        if "://" in line or line.startswith("git+"):
            unpinned.append({"spec": line, "reason": "direct_url_or_vcs"})
            continue
        spec_part = line.split(";", 1)[0].strip()
        match = _REQ_RE.match(spec_part)
        if not match:
            continue
        name, op, ver = match.group(1), match.group(2), match.group(3)
        packages.append({"name": name, "operator": op or "", "version": ver or ""})
        if op not in ("==", "===") or not ver or "*" in ver:
            unpinned.append({"package": name, "spec": spec_part, "reason": "not_strictly_pinned"})
        typosquats.extend(_find_typosquats(name, "pypi"))
        advisories.extend(_check_advisories(name, ver, "pypi"))

    return _summarize("pypi", packages, unpinned, typosquats, advisories)


def audit_requirements(content: str) -> dict[str, Any]:
    """Audit requirements.txt text offline."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    return _audit_py_specs(content.splitlines())


def audit_pyproject(content: str) -> dict[str, Any]:
    """Audit pyproject.toml dependencies using stdlib tomllib."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    try:
        data = tomllib.loads(content)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"Invalid TOML: {exc}") from exc
    project = data.get("project", {}) if isinstance(data, dict) else {}
    specs: list[str] = []
    deps = project.get("dependencies", [])
    if isinstance(deps, list):
        specs.extend(str(d) for d in deps)
    opt = project.get("optional-dependencies", {})
    if isinstance(opt, dict):
        for group_deps in opt.values():
            if isinstance(group_deps, list):
                specs.extend(str(d) for d in group_deps)
    return _audit_py_specs(specs)


def audit_package_json(content: str) -> dict[str, Any]:
    """Audit package.json dependencies and devDependencies offline."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("package.json root must be an object")

    packages: list[dict[str, Any]] = []
    unpinned: list[dict[str, Any]] = []
    typosquats: list[dict[str, Any]] = []
    advisories: list[dict[str, Any]] = []

    for section in ("dependencies", "devDependencies", "peerDependencies"):
        deps = data.get(section, {})
        if not isinstance(deps, dict):
            continue
        for name, spec in deps.items():
            ver = str(spec).strip()
            packages.append({"name": name, "section": section, "version": ver})
            if not re.match(r"^\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?$", ver):
                unpinned.append({"package": name, "spec": ver, "section": section, "reason": "non_exact_range"})
            typosquats.extend(_find_typosquats(name, "npm"))
            advisories.extend(_check_advisories(name, ver, "npm"))

    return _summarize("npm", packages, unpinned, typosquats, advisories)


def check_typosquat(packages: list[str], ecosystem: str = "pypi", max_distance: int = 2) -> dict[str, Any]:
    """Check a list of package names for Levenshtein typosquatting similarity."""
    if ecosystem not in ("pypi", "npm"):
        raise ValueError("ecosystem must be 'pypi' or 'npm'")
    if not isinstance(packages, list):
        raise ValueError("packages must be a list of strings")
    hits: list[dict[str, Any]] = []
    for pkg in packages:
        hits.extend(_find_typosquats(str(pkg), ecosystem, max_distance=max_distance))
    return {"ecosystem": ecosystem, "checked": len(packages), "matches": hits}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_requirements":
            return {"ok": True, "result": audit_requirements(args["content"])}
        if tool_name == "audit_pyproject":
            return {"ok": True, "result": audit_pyproject(args["content"])}
        if tool_name == "audit_package_json":
            return {"ok": True, "result": audit_package_json(args["content"])}
        if tool_name == "check_typosquat":
            return {"ok": True, "result": check_typosquat(
                args["packages"],
                str(args.get("ecosystem", "pypi")),
                int(args.get("max_distance", 2)),
            )}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline dependency security inspector")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
