"""Pure-stdlib offline plugin registry INDEX.json validator, differ, and sync planner."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-registry-diff-sync"

_SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
_VALID_MODES: frozenset[str] = frozenset({"local_bridge", "cloud_mcp", "hybrid", "skill_md"})
_REQUIRED_KEYS: tuple[str, ...] = ("id", "slug", "version", "category")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_registry_index",
        "description": "Validate a plugin registry INDEX.json snapshot for schema invariants and category distribution.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "index": {"description": "Registry index object with 'plugins' list, or a plain list of entries."},
            },
            "required": ["index"],
        },
    },
    {
        "name": "detect_slug_collisions",
        "description": "Detect exact duplicate, normalized separator, and near-duplicate typo slugs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slugs": {"type": "array", "items": {"type": "string"}},
                "max_distance": {"type": "integer", "minimum": 1, "maximum": 2},
            },
            "required": ["slugs"],
        },
    },
    {
        "name": "diff_registry_indexes",
        "description": "Compare two registry snapshots for added, removed, upgraded, moved, and tag-drifted plugins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_index": {},
                "new_index": {},
            },
            "required": ["old_index", "new_index"],
        },
    },
    {
        "name": "build_registry_changelog",
        "description": "Render bilingual EN/ZH Markdown changelog from two registry index snapshots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_index": {},
                "new_index": {},
                "release_label": {"type": "string"},
            },
            "required": ["old_index", "new_index"],
        },
    },
    {
        "name": "compute_sync_plan",
        "description": "Generate an ordered dry-run sync plan (insert, update, deprecate, reindex) with risk flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_index": {},
                "new_index": {},
            },
            "required": ["old_index", "new_index"],
        },
    },
]


def _extract_entries(index: Any) -> list[dict[str, Any]]:
    if isinstance(index, list):
        entries = index
    elif isinstance(index, dict) and isinstance(index.get("plugins"), list):
        entries = index["plugins"]
    else:
        raise ValueError("index must be a list of plugin dicts or an object with a 'plugins' list")
    out: list[dict[str, Any]] = []
    for item in entries:
        if not isinstance(item, dict):
            raise ValueError("Each registry entry must be an object")
        out.append(item)
    return out


def _ver_tuple(ver: str) -> tuple[int, int, int, str]:
    match = _SEMVER_RE.match(str(ver).strip())
    if not match:
        raise ValueError(f"Invalid SemVer: {ver!r}")
    pre = ver.split("-", 1)[1].split("+", 1)[0] if "-" in ver else ""
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)), pre)


def _cmp_ver(a: str, b: str) -> int:
    ta, tb = _ver_tuple(a), _ver_tuple(b)
    if ta[:3] != tb[:3]:
        return -1 if ta[:3] < tb[:3] else 1
    if ta[3] == tb[3]:
        return 0
    if not ta[3]:
        return 1
    if not tb[3]:
        return -1
    return -1 if ta[3] < tb[3] else 1


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def detect_slug_collisions(slugs: list[str], max_distance: int = 1) -> dict[str, Any]:
    """Detect exact, separator-normalized, and near-duplicate typo slugs."""
    if not isinstance(slugs, list):
        raise ValueError("slugs must be a list of strings")
    dist_limit = max(1, min(2, int(max_distance)))
    cleaned = [str(s).strip() for s in slugs if str(s).strip()]

    counts: dict[str, int] = {}
    by_norm: dict[str, list[str]] = {}
    for slug in cleaned:
        counts[slug] = counts.get(slug, 0) + 1
        norm = re.sub(r"[-_.]+", "-", slug.lower())
        by_norm.setdefault(norm, []).append(slug)

    exact_dupes = sorted(s for s, c in counts.items() if c > 1)
    norm_collisions = [
        {"normalized": k, "slugs": sorted(set(v))}
        for k, v in sorted(by_norm.items())
        if len(set(v)) > 1
    ]

    unique = sorted(set(cleaned))
    near_matches: list[dict[str, Any]] = []
    for i in range(len(unique)):
        for j in range(i + 1, len(unique)):
            a, b = unique[i], unique[j]
            if abs(len(a) - len(b)) > dist_limit:
                continue
            d = _levenshtein(a.lower(), b.lower())
            if 0 < d <= dist_limit:
                near_matches.append({"a": a, "b": b, "distance": d})

    return {
        "total_slugs": len(cleaned),
        "unique_slugs": len(unique),
        "has_collisions": bool(exact_dupes or norm_collisions),
        "exact_duplicates": exact_dupes,
        "normalized_collisions": norm_collisions,
        "near_duplicates": near_matches,
    }


def validate_registry_index(index: Any) -> dict[str, Any]:
    """Validate registry index schema invariants and summarize categories."""
    entries = _extract_entries(index)
    errors: list[str] = []
    seen_ids: set[str] = set()
    categories: dict[str, int] = {}
    modes: dict[str, int] = {}
    slugs: list[str] = []

    for idx, entry in enumerate(entries):
        for key in _REQUIRED_KEYS:
            if not entry.get(key):
                errors.append(f"[{idx}]: missing required key '{key}'")
        pid = str(entry.get("id", "")).strip()
        slug = str(entry.get("slug", "")).strip()
        if pid:
            if pid in seen_ids:
                errors.append(f"[{idx}]: duplicate id '{pid}'")
            seen_ids.add(pid)
        if slug:
            slugs.append(slug)
        ver = entry.get("version")
        if ver and not _SEMVER_RE.match(str(ver).strip()):
            errors.append(f"[{idx}] ({pid or slug}): invalid SemVer '{ver}'")
        mode = entry.get("execution_mode")
        if mode is not None:
            mode_str = str(mode).strip()
            if mode_str not in _VALID_MODES:
                errors.append(f"[{idx}] ({pid or slug}): invalid execution_mode '{mode_str}'")
            modes[mode_str] = modes.get(mode_str, 0) + 1
        cat = str(entry.get("category", "uncategorized"))
        categories[cat] = categories.get(cat, 0) + 1

    collisions = detect_slug_collisions(slugs, max_distance=1)
    if collisions["exact_duplicates"]:
        errors.append(f"duplicate slugs: {', '.join(collisions['exact_duplicates'])}")

    return {
        "valid": len(errors) == 0,
        "plugin_count": len(entries),
        "error_count": len(errors),
        "errors": errors,
        "categories": dict(sorted(categories.items())),
        "execution_modes": dict(sorted(modes.items())),
        "slug_collisions": collisions,
    }


def diff_registry_indexes(old_index: Any, new_index: Any) -> dict[str, Any]:
    """Compare two registry index snapshots."""
    old_map = {str(e["slug"]): e for e in _extract_entries(old_index) if e.get("slug")}
    new_map = {str(e["slug"]): e for e in _extract_entries(new_index) if e.get("slug")}

    added = sorted(set(new_map) - set(old_map))
    removed = sorted(set(old_map) - set(new_map))
    upgraded: list[dict[str, str]] = []
    downgraded: list[dict[str, str]] = []
    category_moved: list[dict[str, str]] = []
    mode_changed: list[dict[str, str]] = []
    tag_drift: list[dict[str, Any]] = []

    for slug in sorted(set(old_map) & set(new_map)):
        o, n = old_map[slug], new_map[slug]
        ov, nv = str(o.get("version", "0.0.0")), str(n.get("version", "0.0.0"))
        if ov != nv:
            try:
                cv = _cmp_ver(ov, nv)
            except ValueError:
                cv = 0
            rec = {"slug": slug, "from": ov, "to": nv}
            if cv < 0:
                upgraded.append(rec)
            elif cv > 0:
                downgraded.append(rec)
        oc, nc = str(o.get("category", "")), str(n.get("category", ""))
        if oc != nc:
            category_moved.append({"slug": slug, "from": oc, "to": nc})
        om, nm = str(o.get("execution_mode", "")), str(n.get("execution_mode", ""))
        if om != nm:
            mode_changed.append({"slug": slug, "from": om, "to": nm})
        ot = set(str(t) for t in (o.get("intent_tags") or []))
        nt = set(str(t) for t in (n.get("intent_tags") or []))
        if ot != nt:
            tag_drift.append({
                "slug": slug,
                "added_tags": sorted(nt - ot),
                "removed_tags": sorted(ot - nt),
            })

    return {
        "old_count": len(old_map),
        "new_count": len(new_map),
        "has_changes": bool(added or removed or upgraded or downgraded or category_moved or mode_changed or tag_drift),
        "added": added,
        "removed": removed,
        "upgraded": upgraded,
        "downgraded": downgraded,
        "category_moved": category_moved,
        "mode_changed": mode_changed,
        "tag_drift": tag_drift,
    }


def build_registry_changelog(
    old_index: Any,
    new_index: Any,
    release_label: str = "Registry Update",
) -> dict[str, Any]:
    """Build bilingual EN/ZH Markdown changelog from two index snapshots."""
    diff = diff_registry_indexes(old_index, new_index)
    lines = [
        f"## {release_label}",
        f"- Total plugins / 插件总数: {diff['old_count']} -> {diff['new_count']}",
        f"- Added / 新增: {len(diff['added'])} | Removed / 下架: {len(diff['removed'])} | Upgraded / 升级: {len(diff['upgraded'])}",
        "",
    ]
    if diff["added"]:
        lines.append("### Added / 新增插件")
        lines.extend(f"- `{slug}`" for slug in diff["added"])
        lines.append("")
    if diff["upgraded"]:
        lines.append("### Upgraded / 版本升级")
        lines.extend(f"- `{item['slug']}`: {item['from']} -> {item['to']}" for item in diff["upgraded"])
        lines.append("")
    if diff["downgraded"]:
        lines.append("### Downgraded / 版本回退")
        lines.extend(f"- `{item['slug']}`: {item['from']} -> {item['to']}" for item in diff["downgraded"])
        lines.append("")
    if diff["category_moved"]:
        lines.append("### Category Moved / 分类迁移")
        lines.extend(f"- `{item['slug']}`: {item['from']} -> {item['to']}" for item in diff["category_moved"])
        lines.append("")
    if diff["removed"]:
        lines.append("### Removed / 已移除插件")
        lines.extend(f"- `{slug}`" for slug in diff["removed"])
        lines.append("")

    return {
        "release_label": release_label,
        "diff": diff,
        "markdown": "\n".join(lines).strip(),
    }


def compute_sync_plan(old_index: Any, new_index: Any) -> dict[str, Any]:
    """Generate an ordered dry-run sync plan with risk classification."""
    diff = diff_registry_indexes(old_index, new_index)
    operations: list[dict[str, str]] = []
    for slug in diff["added"]:
        operations.append({"op": "insert", "slug": slug, "risk": "low"})
    for item in diff["upgraded"]:
        old_maj = _ver_tuple(item["from"])[0]
        new_maj = _ver_tuple(item["to"])[0]
        risk = "high" if new_maj > old_maj else "low"
        operations.append({"op": "update", "slug": item["slug"], "risk": risk, "detail": f"{item['from']}->{item['to']}"})
    for item in diff["downgraded"]:
        operations.append({"op": "update", "slug": item["slug"], "risk": "high", "detail": f"downgrade {item['from']}->{item['to']}"})
    for item in diff["category_moved"]:
        operations.append({"op": "reindex", "slug": item["slug"], "risk": "medium", "detail": f"{item['from']}->{item['to']}"})
    for item in diff["mode_changed"]:
        operations.append({"op": "update", "slug": item["slug"], "risk": "high", "detail": f"mode {item['from']}->{item['to']}"})
    for slug in diff["removed"]:
        operations.append({"op": "deprecate", "slug": slug, "risk": "high"})

    high_risk_count = sum(1 for op in operations if op["risk"] == "high")
    return {
        "operation_count": len(operations),
        "high_risk_count": high_risk_count,
        "requires_manual_review": high_risk_count > 0,
        "operations": operations,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_registry_index":
            res = validate_registry_index(args["index"])
        elif tool_name == "detect_slug_collisions":
            res = detect_slug_collisions(args["slugs"], max_distance=int(args.get("max_distance", 1)))
        elif tool_name == "diff_registry_indexes":
            res = diff_registry_indexes(args["old_index"], args["new_index"])
        elif tool_name == "build_registry_changelog":
            res = build_registry_changelog(
                args["old_index"],
                args["new_index"],
                release_label=str(args.get("release_label", "Registry Update")),
            )
        elif tool_name == "compute_sync_plan":
            res = compute_sync_plan(args["old_index"], args["new_index"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline registry index differ and sync planner")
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
