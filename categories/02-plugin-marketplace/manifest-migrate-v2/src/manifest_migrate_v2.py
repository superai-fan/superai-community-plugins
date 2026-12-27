"""Pure-stdlib plugin manifest migrator converting legacy/MCP/npm manifests to SuperAI v2."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-manifest-migrate-v2"

V2_KEYS: tuple[str, ...] = (
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
)
_V2_KEY_SET = frozenset(V2_KEYS)
_VALID_MODES: frozenset[str] = frozenset({"local_bridge", "cloud_mcp", "hybrid", "skill_md"})
_SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?$")

_MODE_ALIASES: dict[str, str] = {
    "local": "local_bridge",
    "stdio": "local_bridge",
    "offline": "local_bridge",
    "cloud": "cloud_mcp",
    "remote": "cloud_mcp",
    "http": "cloud_mcp",
    "mixed": "hybrid",
    "skill": "skill_md",
    "skill_md": "skill_md",
    "local_bridge": "local_bridge",
    "cloud_mcp": "cloud_mcp",
    "hybrid": "hybrid",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_manifest_dialect",
        "description": "Detect whether a manifest dict is superai_v2, superai_v1, mcp_legacy, npm_package, or custom.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object"},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "migrate_manifest_to_v2",
        "description": "Convert a legacy v1, MCP, npm-style, or custom manifest to the exact 14-key SuperAI v2 schema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object"},
                "default_category": {"type": "string"},
                "default_mode": {"type": "string", "enum": list(_VALID_MODES)},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "validate_v2_manifest",
        "description": "Validate a SuperAI v2 manifest against all 14-key contract invariants.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object"},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "diff_manifest_migration",
        "description": "Diff a source manifest against a migrated v2 manifest key-by-key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_manifest": {"type": "object"},
                "target_manifest": {"type": "object"},
            },
            "required": ["source_manifest", "target_manifest"],
        },
    },
    {
        "name": "batch_migrate_manifests",
        "description": "Batch-migrate a list of manifests to SuperAI v2 with per-item error isolation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifests": {"type": "array", "items": {"type": "object"}},
                "default_category": {"type": "string"},
                "default_mode": {"type": "string", "enum": list(_VALID_MODES)},
            },
            "required": ["manifests"],
        },
    },
]


def _slugify(raw: str) -> str:
    cleaned = re.sub(r"^superai[-_]", "", raw.strip().lower())
    cleaned = re.sub(r"[^a-z0-9]+", "-", cleaned).strip("-")
    return cleaned or "unnamed-plugin"


def _normalize_semver(raw: str) -> tuple[str, bool]:
    text = str(raw or "").strip().lstrip("v")
    if _SEMVER_RE.match(text):
        return text, False
    nums = re.findall(r"\d+", text)
    if not nums:
        return "1.0.0", True
    while len(nums) < 3:
        nums.append("0")
    return f"{int(nums[0])}.{int(nums[1])}.{int(nums[2])}", True


def detect_manifest_dialect(manifest: dict[str, Any]) -> dict[str, Any]:
    """Classify manifest schema dialect."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    keys = set(manifest.keys())
    if keys == _V2_KEY_SET:
        dialect = "superai_v2"
    elif "slug" in keys and ("summary" in keys or "name_en" in keys or "mode" in keys):
        dialect = "superai_v1"
    elif "tools" in keys or "serverInfo" in keys or "mcpVersion" in keys or "inputSchema" in keys:
        dialect = "mcp_legacy"
    elif "name" in keys and ("keywords" in keys or "dependencies" in keys or "main" in keys):
        dialect = "npm_package"
    else:
        dialect = "custom"
    return {
        "dialect": dialect,
        "key_count": len(keys),
        "keys": sorted(keys),
    }


def validate_v2_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    """Validate a SuperAI v2 manifest against all 14-key invariants."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    errors: list[str] = []
    keys = set(manifest.keys())
    if keys != _V2_KEY_SET:
        missing = sorted(_V2_KEY_SET - keys)
        extra = sorted(keys - _V2_KEY_SET)
        if missing:
            errors.append(f"Missing keys: {', '.join(missing)}")
        if extra:
            errors.append(f"Extra keys: {', '.join(extra)}")

    slug = str(manifest.get("slug", ""))
    if not re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", slug):
        errors.append(f"slug must be kebab-case, got {slug!r}")
    if manifest.get("id") != f"superai-{slug}":
        errors.append(f"id must equal 'superai-{slug}'")
    if not _SEMVER_RE.match(str(manifest.get("version", ""))):
        errors.append(f"version must be valid SemVer, got {manifest.get('version')!r}")
    if manifest.get("execution_mode") not in _VALID_MODES:
        errors.append(f"Invalid execution_mode: {manifest.get('execution_mode')!r}")
    if manifest.get("license") != "MIT":
        errors.append("license must be 'MIT'")
    if manifest.get("zero_trust_verified") is not True:
        errors.append("zero_trust_verified must be true")
    tags = manifest.get("intent_tags")
    if not isinstance(tags, list) or not (6 <= len(tags) <= 10) or len(set(tags)) != len(tags):
        errors.append("intent_tags must be 6-10 unique strings")
    s_en = str(manifest.get("summary_en", ""))
    s_zh = str(manifest.get("summary_zh", ""))
    if not (12 <= len(s_en) <= 280):
        errors.append(f"summary_en length {len(s_en)} outside [12, 280]")
    if not (8 <= len(s_zh) <= 200):
        errors.append(f"summary_zh length {len(s_zh)} outside [8, 200]")

    return {"valid": len(errors) == 0, "error_count": len(errors), "errors": errors}


def diff_manifest_migration(
    source_manifest: dict[str, Any],
    target_manifest: dict[str, Any],
) -> dict[str, Any]:
    """Diff source manifest vs migrated v2 target manifest."""
    if not isinstance(source_manifest, dict) or not isinstance(target_manifest, dict):
        raise ValueError("Both manifests must be objects")
    src_keys = set(source_manifest.keys())
    dst_keys = set(target_manifest.keys())
    added = sorted(dst_keys - src_keys)
    dropped = sorted(src_keys - dst_keys)
    changed: list[dict[str, Any]] = []
    for key in sorted(src_keys & dst_keys):
        if source_manifest[key] != target_manifest[key]:
            changed.append({"key": key, "from": source_manifest[key], "to": target_manifest[key]})
    return {
        "added_keys": added,
        "dropped_keys": dropped,
        "changed_keys": changed,
        "unchanged_count": len((src_keys & dst_keys)) - len(changed),
    }


def migrate_manifest_to_v2(
    manifest: dict[str, Any],
    default_category: str = "工具与能力",
    default_mode: str = "local_bridge",
) -> dict[str, Any]:
    """Normalize a legacy/MCP/npm/custom manifest into exact 14-key SuperAI v2 format."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    if default_mode not in _VALID_MODES:
        raise ValueError(f"Unsupported default_mode: {default_mode!r}")

    dialect = detect_manifest_dialect(manifest)["dialect"]
    review_flags: list[str] = []

    raw_slug = str(manifest.get("slug") or manifest.get("id") or manifest.get("name") or manifest.get("name_en") or "")
    if not raw_slug.strip():
        review_flags.append("missing_name_or_slug_defaulted")
    slug = _slugify(raw_slug)
    plugin_id = f"superai-{slug}"

    raw_name_en = str(manifest.get("name_en") or manifest.get("displayName") or manifest.get("name") or slug.replace("-", " ").title()).strip()
    raw_name_zh = str(manifest.get("name_zh") or manifest.get("title_zh") or f"{raw_name_en} 插件").strip()
    if not manifest.get("name_zh") and not manifest.get("title_zh"):
        review_flags.append("name_zh_needs_translation")

    version, ver_coerced = _normalize_semver(manifest.get("version", "1.0.0"))
    if ver_coerced:
        review_flags.append(f"version_normalized_to_{version}")

    category = str(manifest.get("category") or default_category).strip()
    if not manifest.get("category"):
        review_flags.append("category_defaulted")

    raw_mode = str(manifest.get("execution_mode") or manifest.get("mode") or manifest.get("transport") or default_mode).strip().lower()
    exec_mode = _MODE_ALIASES.get(raw_mode, default_mode)
    if raw_mode not in _MODE_ALIASES:
        review_flags.append(f"execution_mode_mapped_to_{exec_mode}")

    raw_compat = manifest.get("compat")
    if isinstance(raw_compat, list) and raw_compat:
        compat = [str(c).strip().lower() for c in raw_compat if str(c).strip()]
    else:
        compat = ["superai", "mcp", "dsh", "skill_md"] if exec_mode == "skill_md" else ["superai", "mcp", "dsh"]

    license_val = str(manifest.get("license") or "MIT").strip()
    if license_val != "MIT":
        review_flags.append(f"non_mit_license_review:{license_val}")
        license_val = "MIT"

    raw_tags = manifest.get("intent_tags") or manifest.get("tags") or manifest.get("keywords") or []
    tags: list[str] = []
    if isinstance(raw_tags, list):
        for item in raw_tags:
            t = str(item).strip()[:40]
            if t and t not in tags:
                tags.append(t)
    fallbacks = [slug, "plugin", "mcp", "automation", "工具插件", "扩展能力", "离线工具"]
    for fb in fallbacks:
        if len(tags) >= 6:
            break
        if fb not in tags:
            tags.append(fb)
    if len(tags) > 10:
        tags = tags[:10]
        review_flags.append("intent_tags_truncated_to_10")

    raw_en = str(manifest.get("summary_en") or manifest.get("description") or manifest.get("summary") or "").strip()
    if len(raw_en) < 12:
        raw_en = f"Offline SuperAI plugin module providing {slug.replace('-', ' ')} utilities."
        review_flags.append("summary_en_synthesized")
    summary_en = raw_en[:280]

    raw_zh = str(manifest.get("summary_zh") or manifest.get("description_zh") or "").strip()
    if len(raw_zh) < 8:
        raw_zh = f"SuperAI 插件模块，提供 {raw_name_en} 离线工具能力。"
        review_flags.append("summary_zh_synthesized")
    summary_zh = raw_zh[:200]

    migrated = {
        "id": plugin_id,
        "slug": slug,
        "name_en": raw_name_en,
        "name_zh": raw_name_zh,
        "version": version,
        "category": category,
        "execution_mode": exec_mode,
        "compat": compat,
        "license": license_val,
        "intent_tags": tags,
        "summary_en": summary_en,
        "summary_zh": summary_zh,
        "homepage": f"https://superai.fan/plugins/{slug}",
        "zero_trust_verified": bool(manifest.get("zero_trust_verified", True)),
    }
    validation = validate_v2_manifest(migrated)
    diff = diff_manifest_migration(manifest, migrated)
    return {
        "source_dialect": dialect,
        "valid_v2": validation["valid"],
        "requires_manual_review": len(review_flags) > 0,
        "review_flags": review_flags,
        "validation_errors": validation["errors"],
        "diff": diff,
        "migrated": migrated,
    }


def batch_migrate_manifests(
    manifests: list[dict[str, Any]],
    default_category: str = "工具与能力",
    default_mode: str = "local_bridge",
) -> dict[str, Any]:
    """Batch-migrate manifests with per-item error isolation."""
    if not isinstance(manifests, list):
        raise ValueError("manifests must be a list of objects")
    results: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    review_needed = 0
    for idx, item in enumerate(manifests):
        try:
            res = migrate_manifest_to_v2(item, default_category=default_category, default_mode=default_mode)
            if res["requires_manual_review"]:
                review_needed += 1
            results.append(res["migrated"])
        except (KeyError, TypeError, ValueError) as exc:
            errors.append({"index": idx, "error": str(exc)})
    return {
        "total": len(manifests),
        "succeeded": len(results),
        "failed": len(errors),
        "review_needed": review_needed,
        "migrated": results,
        "errors": errors,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "detect_manifest_dialect":
            res = detect_manifest_dialect(args["manifest"])
        elif tool_name == "migrate_manifest_to_v2":
            res = migrate_manifest_to_v2(
                args["manifest"],
                default_category=str(args.get("default_category", "工具与能力")),
                default_mode=str(args.get("default_mode", "local_bridge")),
            )
        elif tool_name == "validate_v2_manifest":
            res = validate_v2_manifest(args["manifest"])
        elif tool_name == "diff_manifest_migration":
            res = diff_manifest_migration(args["source_manifest"], args["target_manifest"])
        elif tool_name == "batch_migrate_manifests":
            res = batch_migrate_manifests(
                args["manifests"],
                default_category=str(args.get("default_category", "工具与能力")),
                default_mode=str(args.get("default_mode", "local_bridge")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Plugin manifest migrator to SuperAI v2")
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
