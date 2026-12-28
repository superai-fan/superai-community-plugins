"""Python AST-to-SuperAI-v2 manifest scaffolder and validator.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-manifest-gen"

_REQUIRED_KEYS = frozenset(
    {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
)
_VALID_MODES = frozenset({"local_bridge", "cloud_mcp", "hybrid", "skill_md"})
_LOCAL_IMPORTS = frozenset({"ast", "pathlib", "os", "hashlib", "sqlite3", "shutil", "tempfile", "zlib", "tarfile", "zipfile"})
_SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_plugin_ast_info",
        "description": "Parse Python plugin source using AST to extract PLUGIN_ID, TOOL_SPEC, imports, and docstring.",
        "inputSchema": {
            "type": "object",
            "required": ["source"],
            "properties": {
                "source": {"type": "string"},
            },
        },
    },
    {
        "name": "infer_execution_mode",
        "description": "Infer recommended SuperAI execution_mode (local_bridge, cloud_mcp, hybrid) from AST cues.",
        "inputSchema": {
            "type": "object",
            "required": ["source"],
            "properties": {
                "source": {"type": "string"},
                "has_skill_md": {"type": "boolean"},
            },
        },
    },
    {
        "name": "scaffold_manifest_v2",
        "description": "Generate an exact 14-key superai-plugin.json manifest draft from Python source.",
        "inputSchema": {
            "type": "object",
            "required": ["source", "slug"],
            "properties": {
                "source": {"type": "string"},
                "slug": {"type": "string"},
                "category": {"type": "string"},
                "name_en": {"type": "string"},
                "name_zh": {"type": "string"},
                "execution_mode": {"type": "string"},
                "extra_tags": {"type": "array"},
            },
        },
    },
    {
        "name": "validate_manifest_v2",
        "description": "Validate a manifest dict against the exact 14-key SuperAI-v2 contract.",
        "inputSchema": {
            "type": "object",
            "required": ["manifest"],
            "properties": {
                "manifest": {"type": "object"},
            },
        },
    },
    {
        "name": "diff_manifest_vs_ast",
        "description": "Compare an existing manifest against extracted Python AST facts for drift.",
        "inputSchema": {
            "type": "object",
            "required": ["manifest", "source"],
            "properties": {
                "manifest": {"type": "object"},
                "source": {"type": "string"},
            },
        },
    },
]


def _extract_info(source: str) -> dict[str, Any]:
    if not isinstance(source, str) or not source.strip():
        raise ValueError("'source' must be a non-empty Python source string.")
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ValueError(f"Python syntax error at line {exc.lineno}: {exc.msg}")

    docstring = (ast.get_docstring(tree) or "").strip()
    plugin_id: str | None = None
    tools: list[dict[str, str]] = []
    imports: set[str] = set()
    exports: list[str] = []
    functions: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
        elif isinstance(node, ast.FunctionDef):
            functions.append(node.name)

    for node in tree.body:
        target_name: str | None = None
        value_node: ast.expr | None = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            target_name = node.targets[0].id
            value_node = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            target_name = node.target.id
            value_node = node.value
        if target_name == "PLUGIN_ID" and value_node is not None:
            try:
                val = ast.literal_eval(value_node)
                if isinstance(val, str):
                    plugin_id = val.strip()
            except (ValueError, TypeError):
                plugin_id = None
        elif target_name == "TOOL_SPEC" and value_node is not None:
            try:
                spec_val = ast.literal_eval(value_node)
                if isinstance(spec_val, list):
                    for item in spec_val:
                        if isinstance(item, dict) and item.get("name"):
                            tools.append(
                                {
                                    "name": str(item["name"]),
                                    "description": str(item.get("description") or "").strip(),
                                }
                            )
            except (ValueError, TypeError):
                tools = []
        elif target_name == "__all__" and value_node is not None:
            try:
                all_val = ast.literal_eval(value_node)
                if isinstance(all_val, (list, tuple)):
                    exports = [str(x) for x in all_val]
            except (ValueError, TypeError):
                exports = []

    effective_loc = sum(
        1 for ln in source.splitlines() if ln.strip() and not ln.strip().startswith("#")
    )
    return {
        "plugin_id": plugin_id,
        "docstring": docstring,
        "tools": tools,
        "tool_count": len(tools),
        "imports": sorted(imports),
        "functions": sorted(set(functions)),
        "exports": exports,
        "has_handle_tool": "handle_tool" in functions,
        "has_main": "main" in functions,
        "effective_loc": effective_loc,
    }


def _infer_mode(info: dict[str, Any], has_skill_md: bool = False) -> dict[str, Any]:
    if has_skill_md:
        return {"execution_mode": "skill_md", "reasons": ["skill_md_present"], "compat": ["superai", "mcp", "dsh", "skill_md"]}
    local_hits = sorted(set(info["imports"]) & _LOCAL_IMPORTS)
    tool_names = " ".join(t["name"] for t in info["tools"]).lower()
    local_kw = any(kw in tool_names for kw in ("ast", "file", "audit", "lint", "scan", "hash", "ledger"))
    cloud_kw = any(kw in tool_names for kw in ("sim", "plan", "calc", "matrix", "report", "score", "model"))
    reasons: list[str] = []
    if local_hits:
        reasons.append(f"local_imports:{','.join(local_hits)}")
    if local_kw:
        reasons.append("local_tool_keywords")
    if cloud_kw:
        reasons.append("cloud_tool_keywords")

    if (local_hits or local_kw) and cloud_kw:
        mode = "hybrid"
    elif local_hits or local_kw:
        mode = "local_bridge"
    else:
        mode = "cloud_mcp"
    if not reasons:
        reasons.append("default_pure_computation")
    return {"execution_mode": mode, "reasons": reasons, "compat": ["superai", "mcp", "dsh"]}


def _validate_manifest(manifest: Any) -> dict[str, Any]:
    if not isinstance(manifest, dict):
        return {"valid": False, "errors": ["Manifest must be a JSON object."], "missing_keys": sorted(_REQUIRED_KEYS), "extra_keys": []}
    keys = set(manifest.keys())
    missing = sorted(_REQUIRED_KEYS - keys)
    extra = sorted(keys - _REQUIRED_KEYS)
    errors: list[str] = []
    if missing:
        errors.append(f"Missing keys: {', '.join(missing)}")
    if extra:
        errors.append(f"Unexpected extra keys: {', '.join(extra)}")

    slug = str(manifest.get("slug") or "")
    pid = str(manifest.get("id") or "")
    if slug and not _SLUG_RE.match(slug):
        errors.append("slug must be lowercase kebab-case.")
    if slug and pid and pid != f"superai-{slug}":
        errors.append(f"id must equal 'superai-{slug}'.")
    if manifest.get("version") and not _SEMVER_RE.match(str(manifest["version"])):
        errors.append("version must be valid SemVer.")
    mode = manifest.get("execution_mode")
    if mode is not None and mode not in _VALID_MODES:
        errors.append(f"Unsupported execution_mode: {mode!r}")
    if manifest.get("license") != "MIT":
        errors.append("license must be 'MIT'.")
    if manifest.get("zero_trust_verified") is not True:
        errors.append("zero_trust_verified must be true.")
    expected_home = f"https://superai.fan/plugins/{slug}" if slug else ""
    if slug and manifest.get("homepage") != expected_home:
        errors.append(f"homepage must equal '{expected_home}'.")

    tags = manifest.get("intent_tags")
    if not isinstance(tags, list) or not (6 <= len(tags) <= 10):
        errors.append("intent_tags must be a list of 6 to 10 strings.")
    else:
        seen_lower: set[str] = set()
        for tag in tags:
            if not isinstance(tag, str) or not tag.strip():
                errors.append("Each intent_tag must be a non-empty string.")
            elif len(tag) > 40:
                errors.append(f"intent_tag too long (>40 chars): {tag!r}")
            elif tag.lower() in seen_lower:
                errors.append(f"Duplicate intent_tag (case-insensitive): {tag!r}")
            else:
                seen_lower.add(tag.lower())

    summary_en = str(manifest.get("summary_en") or "")
    if not (12 <= len(summary_en) <= 280):
        errors.append("summary_en length must be between 12 and 280 characters.")
    summary_zh = str(manifest.get("summary_zh") or "")
    if not (8 <= len(summary_zh) <= 200):
        errors.append("summary_zh length must be between 8 and 200 characters.")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "missing_keys": missing,
        "extra_keys": extra,
        "key_count": len(keys),
    }


def _build_tags(slug: str, tools: list[dict[str, str]], extra_tags: list[str] | None) -> list[str]:
    candidates: list[str] = list(slug.split("-"))
    for tool in tools:
        for tok in tool["name"].split("_"):
            if len(tok) >= 3:
                candidates.append(tok)
    if extra_tags:
        candidates = list(extra_tags) + candidates
    zh_defaults = ["插件工具", "自动化", "标准库", "零信任"]
    selected: list[str] = []
    seen: set[str] = set()
    for raw in candidates:
        tag = str(raw).strip().lower()[:40]
        if len(tag) >= 2 and tag not in seen:
            seen.add(tag)
            selected.append(tag)
        if len(selected) >= 5:
            break
    for zh in zh_defaults:
        if zh.lower() not in seen and len(selected) < 8:
            seen.add(zh.lower())
            selected.append(zh)
    return selected[:8]


def _tool_extract_plugin_ast_info(args: dict[str, Any]) -> dict[str, Any]:
    return _extract_info(args.get("source", ""))


def _tool_infer_execution_mode(args: dict[str, Any]) -> dict[str, Any]:
    info = _extract_info(args.get("source", ""))
    return _infer_mode(info, has_skill_md=bool(args.get("has_skill_md", False)))


def _tool_scaffold_manifest_v2(args: dict[str, Any]) -> dict[str, Any]:
    slug = str(args.get("slug") or "").strip().lower()
    if not _SLUG_RE.match(slug):
        raise ValueError("slug must be lowercase kebab-case.")
    info = _extract_info(args.get("source", ""))
    inferred = _infer_mode(info)
    mode = str(args.get("execution_mode") or inferred["execution_mode"]).strip()
    name_en = str(args.get("name_en") or " ".join(part.title() for part in slug.split("-"))).strip()
    name_zh = str(args.get("name_zh") or f"{name_en} 插件").strip()
    category = str(args.get("category") or "插件市场与管理").strip()
    first_doc = info["docstring"].splitlines()[0].strip() if info["docstring"] else f"Offline utility plugin for {name_en} workflows."
    summary_en = first_doc[:275] if len(first_doc) >= 12 else f"Offline utility plugin for {name_en} workflows."
    summary_zh = f"面向 {name_zh} 场景的纯标准库离线插件工具，提供结构化分析与校验能力。"[:195]
    tags = _build_tags(slug, info["tools"], args.get("extra_tags"))

    manifest = {
        "id": f"superai-{slug}",
        "slug": slug,
        "name_en": name_en,
        "name_zh": name_zh,
        "version": "1.0.0",
        "category": category,
        "execution_mode": mode,
        "compat": inferred["compat"],
        "license": "MIT",
        "intent_tags": tags,
        "summary_en": summary_en,
        "summary_zh": summary_zh,
        "homepage": f"https://superai.fan/plugins/{slug}",
        "zero_trust_verified": True,
    }
    validation = _validate_manifest(manifest)
    return {"manifest": manifest, "validation": validation, "inferred_mode": inferred}


def _tool_validate_manifest_v2(args: dict[str, Any]) -> dict[str, Any]:
    if "manifest" not in args:
        raise ValueError("Missing required argument: 'manifest'.")
    return _validate_manifest(args["manifest"])


def _tool_diff_manifest_vs_ast(args: dict[str, Any]) -> dict[str, Any]:
    if "manifest" not in args or "source" not in args:
        raise ValueError("Missing required arguments: 'manifest' and 'source'.")
    manifest = args["manifest"]
    if not isinstance(manifest, dict):
        raise ValueError("'manifest' must be an object.")
    info = _extract_info(args["source"])
    inferred = _infer_mode(info)
    drifts: list[dict[str, Any]] = []
    if info["plugin_id"] and manifest.get("id") != info["plugin_id"]:
        drifts.append({"field": "id", "manifest": manifest.get("id"), "source": info["plugin_id"]})
    if manifest.get("execution_mode") and manifest.get("execution_mode") != inferred["execution_mode"]:
        drifts.append(
            {
                "field": "execution_mode",
                "manifest": manifest.get("execution_mode"),
                "inferred": inferred["execution_mode"],
            }
        )
    if not info["has_handle_tool"]:
        drifts.append({"field": "handle_tool", "issue": "missing_entrypoint"})
    if not info["has_main"]:
        drifts.append({"field": "main", "issue": "missing_cli_entrypoint"})
    if info["tool_count"] == 0:
        drifts.append({"field": "TOOL_SPEC", "issue": "no_static_tools_detected"})
    return {
        "in_sync": len(drifts) == 0,
        "drifts": drifts,
        "ast_summary": {
            "plugin_id": info["plugin_id"],
            "tool_count": info["tool_count"],
            "inferred_mode": inferred["execution_mode"],
            "effective_loc": info["effective_loc"],
        },
    }


_DISPATCH = {
    "extract_plugin_ast_info": _tool_extract_plugin_ast_info,
    "infer_execution_mode": _tool_infer_execution_mode,
    "scaffold_manifest_v2": _tool_scaffold_manifest_v2,
    "validate_manifest_v2": _tool_validate_manifest_v2,
    "diff_manifest_vs_ast": _tool_diff_manifest_vs_ast,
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
    parser = argparse.ArgumentParser(prog="plugin-manifest-gen")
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
