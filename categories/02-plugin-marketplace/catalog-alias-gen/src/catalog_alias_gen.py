"""Marketplace synonym, fuzzy-redirect, and legacy-slug-alias builder/validator.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
from difflib import SequenceMatcher
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-catalog-alias-gen"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_alias_table",
        "description": "Build a legacy-slug alias table using explicit renames and fuzzy matching.",
        "inputSchema": {
            "type": "object",
            "required": ["canonical_slugs", "legacy_slugs"],
            "properties": {
                "canonical_slugs": {"type": "array"},
                "legacy_slugs": {"type": "array"},
                "explicit_map": {"type": "object"},
                "min_similarity": {"type": "number"},
            },
        },
    },
    {
        "name": "validate_alias_table",
        "description": "Detect redirect loops, self-redirects, multi-hop chains, and dead targets.",
        "inputSchema": {
            "type": "object",
            "required": ["aliases", "canonical_slugs"],
            "properties": {
                "aliases": {"type": "object"},
                "canonical_slugs": {"type": "array"},
            },
        },
    },
    {
        "name": "resolve_slug_alias",
        "description": "Resolve an incoming slug via exact match, alias chain, or fuzzy fallback.",
        "inputSchema": {
            "type": "object",
            "required": ["slug", "canonical_slugs"],
            "properties": {
                "slug": {"type": "string"},
                "canonical_slugs": {"type": "array"},
                "aliases": {"type": "object"},
                "min_similarity": {"type": "number"},
            },
        },
    },
    {
        "name": "flatten_redirect_chains",
        "description": "Flatten multi-hop alias chains into single-hop redirects while isolating loops.",
        "inputSchema": {
            "type": "object",
            "required": ["aliases"],
            "properties": {
                "aliases": {"type": "object"},
                "canonical_slugs": {"type": "array"},
            },
        },
    },
    {
        "name": "render_alias_report",
        "description": "Render a Markdown alias validation and redirect-flattening summary.",
        "inputSchema": {
            "type": "object",
            "required": ["aliases", "canonical_slugs"],
            "properties": {
                "aliases": {"type": "object"},
                "canonical_slugs": {"type": "array"},
                "title": {"type": "string"},
            },
        },
    },
]


def _norm_slug(raw: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", str(raw).strip().lower()).strip("-")


def _clean_aliases(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        raise ValueError("'aliases' must be an object mapping old_slug -> target_slug.")
    out: dict[str, str] = {}
    for key, val in raw.items():
        src = _norm_slug(str(key))
        dst = _norm_slug(str(val))
        if src and dst:
            out[src] = dst
    return out


def _clean_slug_list(raw: Any, name: str) -> list[str]:
    if not isinstance(raw, list):
        raise ValueError(f"'{name}' must be a list of slug strings.")
    return sorted({_norm_slug(str(x)) for x in raw if _norm_slug(str(x))})


def _best_fuzzy(target: str, canonical: list[str]) -> tuple[str | None, float]:
    best_slug: str | None = None
    best_score = 0.0
    t_flat = target.replace("-", "")
    for cand in canonical:
        score = SequenceMatcher(None, t_flat, cand.replace("-", "")).ratio()
        if score > best_score:
            best_score = score
            best_slug = cand
    return best_slug, round(best_score, 4)


def _trace_chain(start: str, aliases: dict[str, str]) -> tuple[str, list[str], bool]:
    path = [start]
    seen = {start}
    curr = start
    while curr in aliases:
        nxt = aliases[curr]
        if nxt in seen:
            path.append(nxt)
            return nxt, path, True
        seen.add(nxt)
        path.append(nxt)
        curr = nxt
    return curr, path, False


def _tool_build_alias_table(args: dict[str, Any]) -> dict[str, Any]:
    canonical = _clean_slug_list(args.get("canonical_slugs"), "canonical_slugs")
    canonical_set = set(canonical)
    legacy = _clean_slug_list(args.get("legacy_slugs"), "legacy_slugs")
    explicit = _clean_aliases(args.get("explicit_map") or {})
    min_sim = float(args.get("min_similarity", 0.65))

    aliases: dict[str, str] = {}
    details: list[dict[str, Any]] = []
    unmatched: list[str] = []

    for old in legacy:
        if old in canonical_set:
            continue
        if old in explicit and explicit[old] in canonical_set:
            aliases[old] = explicit[old]
            details.append({"from": old, "to": explicit[old], "source": "explicit", "confidence": 1.0})
            continue
        cand, score = _best_fuzzy(old, canonical)
        if cand is not None and score >= min_sim:
            aliases[old] = cand
            details.append({"from": old, "to": cand, "source": "fuzzy", "confidence": score})
        else:
            unmatched.append(old)

    return {
        "aliases": aliases,
        "details": details,
        "unmatched": unmatched,
        "summary": {
            "mapped_count": len(aliases),
            "unmatched_count": len(unmatched),
        },
    }


def _tool_validate_alias_table(args: dict[str, Any]) -> dict[str, Any]:
    aliases = _clean_aliases(args.get("aliases"))
    canonical = set(_clean_slug_list(args.get("canonical_slugs"), "canonical_slugs"))
    self_redirects: list[str] = []
    loops: list[list[str]] = []
    chains: list[dict[str, Any]] = []
    dead_targets: list[dict[str, str]] = []
    shadows_canonical: list[str] = []

    for src, dst in sorted(aliases.items()):
        if src in canonical:
            shadows_canonical.append(src)
        if src == dst:
            self_redirects.append(src)
            continue
        final, path, has_loop = _trace_chain(src, aliases)
        if has_loop:
            loops.append(path)
        else:
            if len(path) > 2:
                chains.append({"from": src, "final": final, "hops": len(path) - 1, "path": path})
            if final not in canonical:
                dead_targets.append({"from": src, "target": final})

    valid = not (self_redirects or loops or dead_targets or shadows_canonical)
    return {
        "valid": valid,
        "self_redirects": self_redirects,
        "loops": loops,
        "multi_hop_chains": chains,
        "dead_targets": dead_targets,
        "shadows_canonical": shadows_canonical,
        "summary": {
            "alias_count": len(aliases),
            "loop_count": len(loops),
            "chain_count": len(chains),
            "dead_count": len(dead_targets),
            "self_redirect_count": len(self_redirects),
        },
    }


def _tool_resolve_slug_alias(args: dict[str, Any]) -> dict[str, Any]:
    raw_slug = _norm_slug(str(args.get("slug") or ""))
    if not raw_slug:
        raise ValueError("Missing non-empty 'slug'.")
    canonical = _clean_slug_list(args.get("canonical_slugs"), "canonical_slugs")
    canonical_set = set(canonical)
    aliases = _clean_aliases(args.get("aliases") or {})
    min_sim = float(args.get("min_similarity", 0.65))

    if raw_slug in canonical_set:
        return {"input": raw_slug, "resolved": raw_slug, "method": "exact", "confidence": 1.0, "path": [raw_slug]}
    if raw_slug in aliases:
        final, path, has_loop = _trace_chain(raw_slug, aliases)
        if not has_loop and final in canonical_set:
            return {"input": raw_slug, "resolved": final, "method": "alias", "confidence": 0.99, "path": path}
        return {"input": raw_slug, "resolved": None, "method": "broken_alias", "confidence": 0.0, "path": path}

    cand, score = _best_fuzzy(raw_slug, canonical)
    if cand is not None and score >= min_sim:
        return {"input": raw_slug, "resolved": cand, "method": "fuzzy", "confidence": score, "path": [raw_slug, cand]}
    return {"input": raw_slug, "resolved": None, "method": "not_found", "confidence": 0.0, "path": [raw_slug]}


def _tool_flatten_redirect_chains(args: dict[str, Any]) -> dict[str, Any]:
    aliases = _clean_aliases(args.get("aliases"))
    canonical = set(_clean_slug_list(args.get("canonical_slugs"), "canonical_slugs")) if args.get("canonical_slugs") else None
    flattened: dict[str, str] = {}
    dropped_loops: list[str] = []
    dropped_dead: list[str] = []
    collapsed_count = 0

    for src in sorted(aliases.keys()):
        final, path, has_loop = _trace_chain(src, aliases)
        if has_loop:
            dropped_loops.append(src)
            continue
        if canonical is not None and final not in canonical:
            dropped_dead.append(src)
            continue
        if len(path) > 2:
            collapsed_count += 1
        flattened[src] = final

    return {
        "flattened": flattened,
        "dropped_loops": dropped_loops,
        "dropped_dead": dropped_dead,
        "summary": {
            "input_count": len(aliases),
            "output_count": len(flattened),
            "collapsed_chains": collapsed_count,
            "dropped_loop_count": len(dropped_loops),
            "dropped_dead_count": len(dropped_dead),
        },
    }


def _tool_render_alias_report(args: dict[str, Any]) -> dict[str, Any]:
    val = _tool_validate_alias_table(args)
    flat = _tool_flatten_redirect_chains(args)
    title = str(args.get("title") or "Catalog Alias & Redirect Report").strip()
    lines = [
        f"# {title}",
        "",
        f"- Alias status: **{'VALID' if val['valid'] else 'ISSUES_FOUND'}** ({val['summary']['alias_count']} entries)",
        f"- Loops: `{val['summary']['loop_count']}` | Dead targets: `{val['summary']['dead_count']}` | Multi-hop chains: `{val['summary']['chain_count']}`",
        f"- Flattened single-hop entries: **{flat['summary']['output_count']}** (collapsed `{flat['summary']['collapsed_chains']}`)",
    ]
    if val["dead_targets"]:
        lines.extend(["", "## Dead Targets", ""])
        for item in val["dead_targets"]:
            lines.append(f"- `{item['from']}` -> `{item['target']}`")
    return {"markdown": "\n".join(lines) + "\n", "valid": val["valid"], "summary": val["summary"]}


_DISPATCH = {
    "build_alias_table": _tool_build_alias_table,
    "validate_alias_table": _tool_validate_alias_table,
    "resolve_slug_alias": _tool_resolve_slug_alias,
    "flatten_redirect_chains": _tool_flatten_redirect_chains,
    "render_alias_report": _tool_render_alias_report,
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
    parser = argparse.ArgumentParser(prog="catalog-alias-gen")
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
