"""Multi-source plugin index merger, deduplicator, intent search, and ranking engine."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-multi-registry-hub"

_SEMVER_RE = re.compile(
    r"^v?(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<pre>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)
_ASCII_TOKEN_RE = re.compile(r"[a-z0-9]+")
_CJK_SEQ_RE = re.compile(r"[\u4e00-\u9fff]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "merge_registries",
        "description": "Merge multiple plugin registry indexes and deduplicate colliding plugins deterministically.",
        "inputSchema": {
            "type": "object",
            "required": ["registries"],
            "properties": {
                "registries": {
                    "type": "array",
                    "description": "List of registry objects containing name, optional priority/trust_weight, and plugins list.",
                    "items": {"type": "object"},
                },
                "dedupe_by": {
                    "type": "string",
                    "enum": ["auto", "id", "slug"],
                    "default": "auto",
                },
                "prefer_strategy": {
                    "type": "string",
                    "enum": ["trust_then_version", "version_then_trust"],
                    "default": "trust_then_version",
                },
            },
        },
    },
    {
        "name": "search_plugins",
        "description": "Search and rank plugins by bilingual query, category, execution mode, compatibility, and verification.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array", "items": {"type": "object"}},
                "query": {"type": "string", "default": ""},
                "category": {"type": "string"},
                "execution_mode": {"type": "string"},
                "compat": {"type": "array", "items": {"type": "string"}},
                "zero_trust_only": {"type": "boolean", "default": False},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 20},
            },
        },
    },
    {
        "name": "registry_diff",
        "description": "Compare a base registry snapshot against a target registry snapshot.",
        "inputSchema": {
            "type": "object",
            "required": ["base_plugins", "target_plugins"],
            "properties": {
                "base_plugins": {"type": "array", "items": {"type": "object"}},
                "target_plugins": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
]


def _parse_semver(version: str) -> tuple[int, int, int, int, tuple[tuple[int, int | str], ...]] | None:
    match = _SEMVER_RE.match(str(version).strip())
    if not match:
        return None
    major = int(match.group("major"))
    minor = int(match.group("minor"))
    patch = int(match.group("patch"))
    pre = match.group("pre")
    if not pre:
        return (major, minor, patch, 1, ())
    parts: list[tuple[int, int | str]] = []
    for item in pre.split("."):
        if item.isdigit():
            parts.append((0, int(item)))
        else:
            parts.append((1, item))
    return (major, minor, patch, 0, tuple(parts))


def _compare_versions(ver_a: str, ver_b: str) -> int:
    parsed_a = _parse_semver(ver_a)
    parsed_b = _parse_semver(ver_b)
    if parsed_a is not None and parsed_b is not None:
        if parsed_a == parsed_b:
            return 0
        # Compare core release first.
        if parsed_a[:4] != parsed_b[:4]:
            return 1 if parsed_a[:4] > parsed_b[:4] else -1
        # Compare prerelease identifiers per SemVer 2.0.0.
        for part_a, part_b in zip(parsed_a[4], parsed_b[4]):
            if part_a != part_b:
                if part_a[0] != part_b[0]:
                    return 1 if part_a[0] > part_b[0] else -1
                return 1 if part_a[1] > part_b[1] else -1
        if len(parsed_a[4]) != len(parsed_b[4]):
            return 1 if len(parsed_a[4]) > len(parsed_b[4]) else -1
        return 0
    if ver_a == ver_b:
        return 0
    return 1 if str(ver_a) > str(ver_b) else -1


def _completeness_score(plugin: dict[str, Any]) -> int:
    fields = (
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
    )
    score = 0
    for field in fields:
        value = plugin.get(field)
        if isinstance(value, str) and value.strip():
            score += 1
        elif isinstance(value, list) and len(value) > 0:
            score += 1
    return score


def _plugin_key(plugin: dict[str, Any], dedupe_by: str) -> str:
    pid = str(plugin.get("id") or "").strip().lower()
    slug = str(plugin.get("slug") or "").strip().lower()
    if dedupe_by == "id":
        return pid or slug
    if dedupe_by == "slug":
        return slug or pid
    return pid or slug


def _winner_reason(
    existing_meta: dict[str, Any],
    candidate_meta: dict[str, Any],
    prefer_strategy: str,
) -> tuple[bool, str]:
    e_ver = str(existing_meta["plugin"].get("version") or "0.0.0")
    c_ver = str(candidate_meta["plugin"].get("version") or "0.0.0")
    ver_cmp = _compare_versions(c_ver, e_ver)
    e_trust = (existing_meta["priority"], 1 if existing_meta["plugin"].get("zero_trust_verified") else 0)
    c_trust = (candidate_meta["priority"], 1 if candidate_meta["plugin"].get("zero_trust_verified") else 0)

    if prefer_strategy == "version_then_trust":
        if ver_cmp != 0:
            return (ver_cmp > 0, "higher_version")
        if c_trust != e_trust:
            return (c_trust > e_trust, "higher_trust")
    else:
        if c_trust[0] != e_trust[0]:
            return (c_trust[0] > e_trust[0], "higher_priority")
        if c_trust[1] != e_trust[1]:
            return (c_trust[1] > e_trust[1], "zero_trust_verified")
        if ver_cmp != 0:
            return (ver_cmp > 0, "higher_version")

    e_comp = _completeness_score(existing_meta["plugin"])
    c_comp = _completeness_score(candidate_meta["plugin"])
    if c_comp != e_comp:
        return (c_comp > e_comp, "higher_completeness")
    return (False, "keep_existing")


def _tokenize_bilingual(text: str) -> set[str]:
    lowered = text.lower()
    tokens: set[str] = set(_ASCII_TOKEN_RE.findall(lowered))
    for seq in _CJK_SEQ_RE.findall(lowered):
        if len(seq) == 1:
            tokens.add(seq)
        else:
            tokens.update(seq[i : i + 2] for i in range(len(seq) - 1))
            tokens.add(seq)
    return tokens


def merge_registries(
    registries: list[dict[str, Any]],
    dedupe_by: str = "auto",
    prefer_strategy: str = "trust_then_version",
) -> dict[str, Any]:
    if not isinstance(registries, list):
        raise ValueError("registries must be a list")
    if dedupe_by not in {"auto", "id", "slug"}:
        raise ValueError("dedupe_by must be one of: auto, id, slug")
    if prefer_strategy not in {"trust_then_version", "version_then_trust"}:
        raise ValueError("prefer_strategy must be trust_then_version or version_then_trust")

    selected: dict[str, dict[str, Any]] = {}
    conflicts: list[dict[str, Any]] = []
    total_input = 0

    for reg_idx, reg in enumerate(registries):
        if not isinstance(reg, dict):
            raise ValueError(f"registry at index {reg_idx} must be an object")
        source_name = str(reg.get("name") or f"registry-{reg_idx}")
        priority = float(reg.get("priority", reg.get("trust_weight", 0)))
        plugins = reg.get("plugins")
        if not isinstance(plugins, list):
            raise ValueError(f"registry '{source_name}' plugins must be a list")

        for plugin in plugins:
            if not isinstance(plugin, dict):
                raise ValueError(f"plugin entry in '{source_name}' must be an object")
            key = _plugin_key(plugin, dedupe_by)
            if not key:
                raise ValueError(f"plugin entry in '{source_name}' is missing id and slug")
            total_input += 1
            entry_meta = {"plugin": dict(plugin), "source": source_name, "priority": priority}
            if key not in selected:
                selected[key] = entry_meta
                continue

            existing_meta = selected[key]
            replace, reason = _winner_reason(existing_meta, entry_meta, prefer_strategy)
            if replace:
                winner_src, loser_src = source_name, existing_meta["source"]
                winner_ver = entry_meta["plugin"].get("version")
                loser_ver = existing_meta["plugin"].get("version")
                selected[key] = entry_meta
            else:
                winner_src, loser_src = existing_meta["source"], source_name
                winner_ver = existing_meta["plugin"].get("version")
                loser_ver = entry_meta["plugin"].get("version")
            conflicts.append(
                {
                    "key": key,
                    "winner_source": winner_src,
                    "winner_version": winner_ver,
                    "loser_source": loser_src,
                    "loser_version": loser_ver,
                    "reason": reason,
                }
            )

    merged_plugins: list[dict[str, Any]] = []
    category_counts: Counter[str] = Counter()
    for key in sorted(selected):
        meta = selected[key]
        item = dict(meta["plugin"])
        item["_source"] = meta["source"]
        item["_trust_weight"] = meta["priority"]
        merged_plugins.append(item)
        cat = str(item.get("category") or "uncategorized")
        category_counts[cat] += 1

    return {
        "total_sources": len(registries),
        "total_input_plugins": total_input,
        "total_plugins": len(merged_plugins),
        "deduplicated_count": total_input - len(merged_plugins),
        "category_counts": dict(sorted(category_counts.items())),
        "conflicts": conflicts,
        "plugins": merged_plugins,
    }


def search_plugins(
    plugins: list[dict[str, Any]],
    query: str = "",
    category: str | None = None,
    execution_mode: str | None = None,
    compat: list[str] | None = None,
    zero_trust_only: bool = False,
    limit: int = 20,
) -> dict[str, Any]:
    if not isinstance(plugins, list):
        raise ValueError("plugins must be a list")
    if limit < 1 or limit > 200:
        raise ValueError("limit must be between 1 and 200")

    query_clean = str(query or "").strip().lower()
    q_tokens = _tokenize_bilingual(query_clean) if query_clean else set()
    compat_req = {str(c).strip().lower() for c in (compat or []) if str(c).strip()}

    scored: list[tuple[float, str, dict[str, Any]]] = []
    for plugin in plugins:
        if not isinstance(plugin, dict):
            continue
        if category and str(plugin.get("category") or "") != category:
            continue
        if execution_mode and str(plugin.get("execution_mode") or "") != execution_mode:
            continue
        if zero_trust_only and plugin.get("zero_trust_verified") is not True:
            continue
        if compat_req:
            p_compat = {str(c).strip().lower() for c in (plugin.get("compat") or [])}
            if not compat_req.issubset(p_compat):
                continue

        score = 0.0
        matched_terms: set[str] = set()
        if q_tokens:
            slug = str(plugin.get("slug") or "").lower()
            name_en = str(plugin.get("name_en") or "").lower()
            name_zh = str(plugin.get("name_zh") or "").lower()
            tags_text = " ".join(str(t).lower() for t in (plugin.get("intent_tags") or []))
            summary_text = f"{plugin.get('summary_en') or ''} {plugin.get('summary_zh') or ''}".lower()

            if query_clean == slug or query_clean == str(plugin.get("id") or "").lower():
                score += 20.0
            elif query_clean in slug:
                score += 8.0

            field_weights = (
                (slug, 6.0),
                (tags_text, 5.0),
                (name_en, 4.5),
                (name_zh, 4.5),
                (summary_text, 2.0),
            )
            for text, weight in field_weights:
                f_tokens = _tokenize_bilingual(text)
                overlap = q_tokens.intersection(f_tokens)
                if overlap:
                    matched_terms.update(overlap)
                    score += weight * (len(overlap) / len(q_tokens))
            if score == 0.0:
                continue
        else:
            score = 1.0

        if plugin.get("zero_trust_verified") is True:
            score += 0.75
        trust = plugin.get("_trust_weight")
        if isinstance(trust, (int, float)):
            score += min(max(float(trust), -5.0), 20.0) * 0.05

        key = str(plugin.get("id") or plugin.get("slug") or "")
        entry = {
            "id": plugin.get("id"),
            "slug": plugin.get("slug"),
            "name_en": plugin.get("name_en"),
            "name_zh": plugin.get("name_zh"),
            "version": plugin.get("version"),
            "category": plugin.get("category"),
            "execution_mode": plugin.get("execution_mode"),
            "zero_trust_verified": plugin.get("zero_trust_verified"),
            "score": round(score, 4),
            "matched_tokens": sorted(matched_terms),
        }
        scored.append((score, key, entry))

    scored.sort(key=lambda item: (-item[0], item[1]))
    results = [item[2] for item in scored[:limit]]
    return {
        "query": query,
        "total_matched": len(scored),
        "returned": len(results),
        "results": results,
    }


def registry_diff(base_plugins: list[dict[str, Any]], target_plugins: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(base_plugins, list) or not isinstance(target_plugins, list):
        raise ValueError("base_plugins and target_plugins must be lists")

    base_map = {_plugin_key(p, "auto"): p for p in base_plugins if isinstance(p, dict)}
    target_map = {_plugin_key(p, "auto"): p for p in target_plugins if isinstance(p, dict)}

    added = sorted(set(target_map) - set(base_map))
    removed = sorted(set(base_map) - set(target_map))
    upgraded: list[dict[str, str]] = []
    downgraded: list[dict[str, str]] = []
    metadata_changed: list[dict[str, Any]] = []
    unchanged: list[str] = []

    compare_fields = ("name_en", "name_zh", "category", "execution_mode", "license", "summary_en", "summary_zh")
    for key in sorted(set(base_map) & set(target_map)):
        old = base_map[key]
        new = target_map[key]
        old_ver = str(old.get("version") or "0.0.0")
        new_ver = str(new.get("version") or "0.0.0")
        cmp_val = _compare_versions(new_ver, old_ver)
        if cmp_val > 0:
            upgraded.append({"key": key, "from": old_ver, "to": new_ver})
        elif cmp_val < 0:
            downgraded.append({"key": key, "from": old_ver, "to": new_ver})
        else:
            changed = [f for f in compare_fields if old.get(f) != new.get(f)]
            if changed:
                metadata_changed.append({"key": key, "fields": changed})
            else:
                unchanged.append(key)

    return {
        "added": added,
        "removed": removed,
        "upgraded": upgraded,
        "downgraded": downgraded,
        "metadata_changed": metadata_changed,
        "unchanged_count": len(unchanged),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        if tool_name == "merge_registries":
            res = merge_registries(
                registries=args["registries"],
                dedupe_by=args.get("dedupe_by", "auto"),
                prefer_strategy=args.get("prefer_strategy", "trust_then_version"),
            )
            return {"ok": True, "result": res}
        if tool_name == "search_plugins":
            res = search_plugins(
                plugins=args["plugins"],
                query=args.get("query", ""),
                category=args.get("category"),
                execution_mode=args.get("execution_mode"),
                compat=args.get("compat"),
                zero_trust_only=bool(args.get("zero_trust_only", False)),
                limit=int(args.get("limit", 20)),
            )
            return {"ok": True, "result": res}
        if tool_name == "registry_diff":
            res = registry_diff(
                base_plugins=args["base_plugins"],
                target_plugins=args["target_plugins"],
            )
            return {"ok": True, "result": res}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-source SuperAI plugin registry hub")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
