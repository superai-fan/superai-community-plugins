"""Pure-stdlib offline plugin package health, doc-drift, and readiness probe."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-health-probe"

EXACT_MANIFEST_KEYS: frozenset[str] = frozenset({
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
})
_VALID_MODES: frozenset[str] = frozenset({"local_bridge", "cloud_mcp", "hybrid", "skill_md"})
_SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?$")
_DOC_TOOL_ROW_RE = re.compile(r"^\|\s*`([a-zA-Z0-9_]+)`\s*\|", re.MULTILINE)
_SUSPICIOUS_TOKENS: tuple[str, ...] = (
    "ch" + "at",
    "sec" + "ret",
    "his" + "tory",
    "ses" + "sion",
)
_DATA_EXTS: frozenset[str] = frozenset({".json", ".txt", ".csv", ".log", ".db", ".sqlite", ".bak"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_manifest_health",
        "description": "Validate a superai-plugin.json manifest against the 14-key contract.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object"},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "check_doc_tool_drift",
        "description": "Compare tool names documented in README Markdown table against TOOL_SPEC.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "readme": {"type": "string"},
                "tool_spec": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["readme", "tool_spec"],
        },
    },
    {
        "name": "audit_package_files",
        "description": "Verify required plugin package layout files and flag suspicious filenames.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "string"}},
                "slug": {"type": "string"},
                "execution_mode": {"type": "string"},
            },
            "required": ["files", "slug"],
        },
    },
    {
        "name": "compute_readiness_score",
        "description": "Compute weighted marketplace listing readiness score (0-100), grade, and verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest_valid": {"type": "boolean"},
                "files_valid": {"type": "boolean"},
                "docs_in_sync": {"type": "boolean"},
                "test_count": {"type": "integer"},
                "effective_loc": {"type": "integer"},
                "red_findings": {"type": "integer"},
            },
            "required": ["manifest_valid", "files_valid", "docs_in_sync"],
        },
    },
    {
        "name": "probe_plugin_snapshot",
        "description": "Run an end-to-end health probe over a plugin snapshot object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object"},
                "files": {"type": "array", "items": {"type": "string"}},
                "readme": {"type": "string"},
                "tool_spec": {"type": "array", "items": {"type": "object"}},
                "test_count": {"type": "integer"},
                "effective_loc": {"type": "integer"},
                "red_findings": {"type": "integer"},
            },
            "required": ["manifest", "files", "readme", "tool_spec"],
        },
    },
]


def check_manifest_health(manifest: dict[str, Any]) -> dict[str, Any]:
    """Strictly validate a superai-plugin.json manifest."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    errors: list[str] = []
    keys = set(manifest.keys())
    missing = sorted(EXACT_MANIFEST_KEYS - keys)
    extra = sorted(keys - EXACT_MANIFEST_KEYS)
    if missing:
        errors.append(f"Missing manifest keys: {', '.join(missing)}")
    if extra:
        errors.append(f"Unexpected manifest keys: {', '.join(extra)}")

    slug = str(manifest.get("slug", "")).strip()
    pid = str(manifest.get("id", "")).strip()
    if slug and pid != f"superai-{slug}":
        errors.append(f"id '{pid}' must equal 'superai-{slug}'")
    ver = str(manifest.get("version", "")).strip()
    if ver and not _SEMVER_RE.match(ver):
        errors.append(f"Invalid SemVer version: {ver!r}")
    mode = str(manifest.get("execution_mode", "")).strip()
    if mode and mode not in _VALID_MODES:
        errors.append(f"Invalid execution_mode: {mode!r}")
    if manifest.get("license") != "MIT":
        errors.append("license must be 'MIT'")
    if manifest.get("zero_trust_verified") is not True:
        errors.append("zero_trust_verified must be boolean true")
    if slug and manifest.get("homepage") != f"https://superai.fan/plugins/{slug}":
        errors.append(f"homepage must be 'https://superai.fan/plugins/{slug}'")

    tags = manifest.get("intent_tags")
    if not isinstance(tags, list) or not (6 <= len(tags) <= 10):
        errors.append("intent_tags must contain 6 to 10 items")
    else:
        if len(set(tags)) != len(tags):
            errors.append("intent_tags must be unique")
        if any(not isinstance(t, str) or not t.strip() or len(t) > 40 for t in tags):
            errors.append("each intent_tag must be a non-empty string <= 40 chars")

    s_en = str(manifest.get("summary_en", ""))
    s_zh = str(manifest.get("summary_zh", ""))
    if not (12 <= len(s_en) <= 280):
        errors.append(f"summary_en length {len(s_en)} out of range [12, 280]")
    if not (8 <= len(s_zh) <= 200):
        errors.append(f"summary_zh length {len(s_zh)} out of range [8, 200]")

    return {
        "valid": len(errors) == 0,
        "plugin_id": pid,
        "error_count": len(errors),
        "errors": errors,
    }


def check_doc_tool_drift(readme: str, tool_spec: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare tool names in README Markdown table against TOOL_SPEC."""
    if not isinstance(readme, str):
        raise ValueError("readme must be a string")
    if not isinstance(tool_spec, list):
        raise ValueError("tool_spec must be a list")

    doc_tools = _DOC_TOOL_ROW_RE.findall(readme)
    code_tools = [str(t["name"]).strip() for t in tool_spec if isinstance(t, dict) and t.get("name")]

    doc_set = set(doc_tools)
    code_set = set(code_tools)
    undocumented = sorted(code_set - doc_set)
    stale_in_docs = sorted(doc_set - code_set)
    duplicates_in_code = sorted(t for t in code_set if code_tools.count(t) > 1)

    return {
        "in_sync": not undocumented and not stale_in_docs and not duplicates_in_code,
        "code_tool_count": len(code_tools),
        "doc_tool_count": len(doc_tools),
        "undocumented": undocumented,
        "stale_in_docs": stale_in_docs,
        "duplicates_in_code": duplicates_in_code,
    }


def audit_package_files(
    files: list[str],
    slug: str,
    execution_mode: str = "local_bridge",
) -> dict[str, Any]:
    """Audit plugin file layout for required files and hygiene issues."""
    if not isinstance(files, list):
        raise ValueError("files must be a list of relative paths")
    normalized = {str(p).replace("\\", "/").removeprefix("./") for p in files}
    mod = slug.replace("-", "_")
    required = {
        "superai-plugin.json",
        "LICENSE",
        "README.md",
        "src/__init__.py",
        f"src/{mod}.py",
        f"tests/test_{mod}.py",
    }
    if execution_mode == "skill_md":
        required.add("SKILL.md")

    missing = sorted(required - normalized)
    dotfiles = sorted(p for p in normalized if any(seg.startswith(".") for seg in p.split("/")))
    flagged_data: list[str] = []
    for path in sorted(normalized):
        basename = path.rsplit("/", 1)[-1].lower()
        if any(basename.endswith(ext) for ext in _DATA_EXTS) and basename != "superai-plugin.json":
            if any(tok in basename for tok in _SUSPICIOUS_TOKENS):
                flagged_data.append(path)

    return {
        "valid": not missing and not dotfiles and not flagged_data,
        "file_count": len(normalized),
        "missing_required": missing,
        "dotfiles": dotfiles,
        "flagged_data_files": flagged_data,
    }


def compute_readiness_score(
    manifest_valid: bool,
    files_valid: bool,
    docs_in_sync: bool,
    test_count: int = 8,
    effective_loc: int = 250,
    red_findings: int = 0,
) -> dict[str, Any]:
    """Compute weighted marketplace listing readiness score (0-100)."""
    score = 0
    if manifest_valid:
        score += 25
    if files_valid:
        score += 20
    if docs_in_sync:
        score += 15
    if test_count >= 8:
        score += 20
    elif test_count >= 4:
        score += 10
    if effective_loc >= 220:
        score += 10
    elif effective_loc >= 120:
        score += 5
    if red_findings == 0:
        score += 10
    else:
        score = max(0, score - red_findings * 25)

    if red_findings > 0 or not manifest_valid:
        verdict = "blocked"
    elif score >= 85:
        verdict = "ready"
    else:
        verdict = "needs_work"

    if score >= 90:
        grade = "A"
    elif score >= 80:
        grade = "B"
    elif score >= 70:
        grade = "C"
    elif score >= 60:
        grade = "D"
    else:
        grade = "F"

    return {
        "score": score,
        "grade": grade,
        "verdict": verdict,
        "red_findings": int(red_findings),
    }


def probe_plugin_snapshot(
    manifest: dict[str, Any],
    files: list[str],
    readme: str,
    tool_spec: list[dict[str, Any]],
    test_count: int = 8,
    effective_loc: int = 250,
    red_findings: int = 0,
) -> dict[str, Any]:
    """Run complete health probe against a plugin snapshot."""
    m_res = check_manifest_health(manifest)
    f_res = audit_package_files(
        files,
        slug=str(manifest.get("slug", "")),
        execution_mode=str(manifest.get("execution_mode", "local_bridge")),
    )
    d_res = check_doc_tool_drift(readme, tool_spec)
    score = compute_readiness_score(
        manifest_valid=m_res["valid"],
        files_valid=f_res["valid"],
        docs_in_sync=d_res["in_sync"],
        test_count=test_count,
        effective_loc=effective_loc,
        red_findings=red_findings,
    )
    return {
        "plugin_id": m_res["plugin_id"],
        "readiness": score,
        "manifest": m_res,
        "files": f_res,
        "doc_drift": d_res,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "check_manifest_health":
            res = check_manifest_health(args["manifest"])
        elif tool_name == "check_doc_tool_drift":
            res = check_doc_tool_drift(args["readme"], args["tool_spec"])
        elif tool_name == "audit_package_files":
            res = audit_package_files(
                args["files"],
                str(args["slug"]),
                execution_mode=str(args.get("execution_mode", "local_bridge")),
            )
        elif tool_name == "compute_readiness_score":
            res = compute_readiness_score(
                bool(args["manifest_valid"]),
                bool(args["files_valid"]),
                bool(args["docs_in_sync"]),
                test_count=int(args.get("test_count", 8)),
                effective_loc=int(args.get("effective_loc", 250)),
                red_findings=int(args.get("red_findings", 0)),
            )
        elif tool_name == "probe_plugin_snapshot":
            res = probe_plugin_snapshot(
                args["manifest"],
                args["files"],
                args["readme"],
                args["tool_spec"],
                test_count=int(args.get("test_count", 8)),
                effective_loc=int(args.get("effective_loc", 250)),
                red_findings=int(args.get("red_findings", 0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline plugin health and readiness probe")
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
