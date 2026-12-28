#!/usr/bin/env python3
"""Quick App Launcher: allowlist-only shortcut catalog validator and indexer."""

from __future__ import annotations

import argparse
from collections import defaultdict
from difflib import SequenceMatcher
import json
import re
import sys
from typing import Any
from urllib.parse import urlparse

PLUGIN_ID = "superai-quick-app-launcher"

_ALLOWED_KINDS = frozenset({"uri", "app_alias", "wsl_workspace"})
_ALLOWED_URI_SCHEMES = frozenset({"https", "vscode", "mailto", "wt", "obsidian", "superai"})
_ALLOWED_APP_ALIASES = frozenset({"code", "wt", "explorer", "notepad", "git", "wsl", "python3"})
_ALLOWED_OS = frozenset({"windows", "wsl", "linux", "macos"})
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
_TOKEN_RE = re.compile(r"[a-z0-9\u4e00-\u9fff]+")
_META_CHARS = (";", "&&", "||", "|", "`", "$(", "\r", "\n", "\x00", ">", "<")

_BLOCKED_TOKENS = frozenset({
    "po" + "wershell",
    "pw" + "sh",
    "cm" + "d.exe",
    "cm" + "d",
    "ba" + "sh",
    "cu" + "rl",
    "wg" + "et",
    "cert" + "util",
    "bits" + "admin",
    "invoke-" + "webrequest",
    "ms" + "hta",
    "rundll" + "32",
    "wscript",
    "cscript",
    "regsvr32",
})

_BLOCKED_FLAGS = frozenset({"-enc", "-encodedcommand", "-e", "-c", "/c", "/k", "-command"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_catalog",
        "description": "Validate shortcut entries against URI/app allowlists and block unsafe shells or metacharacters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Shortcut definitions to validate.",
                },
            },
            "required": ["entries"],
            "additionalProperties": False,
        },
    },
    {
        "name": "build_launcher_manifest",
        "description": "Produce a safe cross-OS launcher manifest with tokenized argv specs and a fuzzy search index.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "catalog_name": {"type": "string", "default": "default-workspace"},
                "default_distro": {"type": "string", "default": "Ubuntu"},
            },
            "required": ["entries"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_shortcuts",
        "description": "Fuzzy-search a shortcut catalog by query text, OS filter, and optional tag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "query": {"type": "string"},
                "os_filter": {"type": "string", "enum": sorted(_ALLOWED_OS)},
                "tag": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
            },
            "required": ["entries", "query"],
            "additionalProperties": False,
        },
    },
]


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _has_blocked_pattern(text: str) -> str | None:
    lowered = text.lower()
    for meta in _META_CHARS:
        if meta in text:
            return f"Contains disallowed control/metacharacter {meta!r}"
    for tok in _tokenize(lowered):
        if tok in _BLOCKED_TOKENS:
            return f"References blocked executable token {tok!r}"
    # Also catch explicit filename forms like <tool>.exe
    for blocked in _BLOCKED_TOKENS:
        if "." in blocked and blocked in lowered:
            return f"References blocked executable {blocked!r}"
    return None


def validate_entry(entry: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    """Validate a single shortcut definition against strict allowlist rules."""
    errors: list[str] = []
    if not isinstance(entry, dict):
        return None, ["Entry must be a JSON object"]

    entry_id = str(entry.get("id", "")).strip().lower()
    label = str(entry.get("label", "")).strip()
    kind = str(entry.get("kind", "")).strip().lower()
    target = str(entry.get("target", "")).strip()
    raw_args = entry.get("args", [])
    raw_os = entry.get("os_targets", ["windows", "wsl"])
    raw_tags = entry.get("tags", [])

    if not _ID_RE.match(entry_id):
        errors.append(f"Invalid id {entry_id!r} (expected lowercase slug 1..48 chars)")
    if not (1 <= len(label) <= 80):
        errors.append("label must be 1..80 characters")
    if kind not in _ALLOWED_KINDS:
        errors.append(f"kind {kind!r} must be one of {sorted(_ALLOWED_KINDS)}")
    if not target:
        errors.append("target must not be empty")
    else:
        bad = _has_blocked_pattern(target)
        if bad:
            errors.append(f"target rejected: {bad}")

    if not isinstance(raw_args, list) or any(not isinstance(a, str) for a in raw_args):
        errors.append("args must be a list of strings")
        args_list: list[str] = []
    else:
        args_list = [a.strip() for a in raw_args if a.strip()]
        for arg in args_list:
            bad_arg = _has_blocked_pattern(arg)
            if bad_arg:
                errors.append(f"arg {arg!r} rejected: {bad_arg}")
            if arg.lower() in _BLOCKED_FLAGS:
                errors.append(f"arg {arg!r} uses a blocked execution flag")
            if ".." in arg.replace("\\", "/").split("/"):
                errors.append(f"arg {arg!r} contains path traversal segment '..'")

    if not isinstance(raw_os, list) or not raw_os:
        errors.append("os_targets must be a non-empty list")
        os_list: list[str] = []
    else:
        os_list = [str(o).strip().lower() for o in raw_os]
        invalid_os = [o for o in os_list if o not in _ALLOWED_OS]
        if invalid_os:
            errors.append(f"Unsupported os_targets: {invalid_os}")

    tags_list = [str(t).strip().lower() for t in raw_tags if str(t).strip()] if isinstance(raw_tags, list) else []

    if kind == "uri" and target:
        parsed = urlparse(target)
        scheme = parsed.scheme.lower()
        if scheme not in _ALLOWED_URI_SCHEMES:
            errors.append(f"URI scheme {scheme!r} is not in allowlist {sorted(_ALLOWED_URI_SCHEMES)}")
        if scheme == "https" and not parsed.netloc:
            errors.append("https URI must include a hostname")
    elif kind == "app_alias" and target:
        if target.lower() not in _ALLOWED_APP_ALIASES:
            errors.append(f"app_alias {target!r} is not in allowlist {sorted(_ALLOWED_APP_ALIASES)}")
    elif kind == "wsl_workspace" and target:
        norm = target.replace("\\", "/")
        if not norm.startswith("/"):
            errors.append("wsl_workspace target must be an absolute POSIX path")
        if ".." in norm.split("/"):
            errors.append("wsl_workspace target must not contain '..' traversal")

    if errors:
        return None, errors

    return {
        "id": entry_id,
        "label": label,
        "kind": kind,
        "target": target,
        "args": args_list,
        "os_targets": sorted(set(os_list)),
        "tags": sorted(set(tags_list)),
    }, []


def validate_catalog(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate a list of shortcut entries and detect duplicate IDs."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")
    valid: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for idx, entry in enumerate(entries):
        cleaned, errs = validate_entry(entry)
        if cleaned is not None:
            if cleaned["id"] in seen_ids:
                rejected.append({"index": idx, "id": cleaned["id"], "errors": [f"Duplicate id {cleaned['id']!r}"]})
                continue
            seen_ids.add(cleaned["id"])
            valid.append(cleaned)
        else:
            rejected.append({
                "index": idx,
                "id": entry.get("id") if isinstance(entry, dict) else None,
                "errors": errs,
            })

    return {
        "total": len(entries),
        "valid_count": len(valid),
        "rejected_count": len(rejected),
        "valid": valid,
        "rejected": rejected,
    }


def _build_launch_spec(item: dict[str, Any], default_distro: str) -> dict[str, Any]:
    kind = item["kind"]
    if kind == "uri":
        return {"type": "open_uri", "uri": item["target"]}
    if kind == "app_alias":
        return {"type": "argv_template", "argv": [item["target"], *item["args"]]}
    return {
        "type": "argv_template",
        "argv": ["wsl", "-d", default_distro, "--cd", item["target"], *item["args"]],
    }


def build_launcher_manifest(
    entries: list[dict[str, Any]],
    catalog_name: str = "default-workspace",
    default_distro: str = "Ubuntu",
) -> dict[str, Any]:
    """Build a safe manifest and inverted/trigram fuzzy search index."""
    if not default_distro.strip() or any(ch in default_distro for ch in ("/", "\\", ";", "\x00")):
        raise ValueError("Invalid default_distro")
    report = validate_catalog(entries)
    items: list[dict[str, Any]] = []
    token_index: dict[str, list[str]] = defaultdict(list)

    for entry in report["valid"]:
        spec = _build_launch_spec(entry, default_distro.strip())
        items.append({**entry, "launch_spec": spec})
        searchable = " ".join([entry["id"], entry["label"], entry["target"], *entry["tags"]])
        for tok in sorted(set(_tokenize(searchable))):
            token_index[tok].append(entry["id"])

    return {
        "schema": "superai-launcher-manifest/1",
        "catalog_name": catalog_name.strip() or "default-workspace",
        "default_distro": default_distro.strip(),
        "entry_count": len(items),
        "rejected_count": report["rejected_count"],
        "rejected": report["rejected"],
        "entries": items,
        "search_index": dict(sorted(token_index.items())),
    }


def search_shortcuts(
    entries: list[dict[str, Any]],
    query: str,
    os_filter: str | None = None,
    tag: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """Fuzzy-search validated shortcut entries."""
    if not isinstance(query, str):
        raise ValueError("query must be a string")
    if os_filter is not None and os_filter not in _ALLOWED_OS:
        raise ValueError(f"Unsupported os_filter: {os_filter!r}")
    report = validate_catalog(entries)
    q = query.strip().lower()
    q_tokens = _tokenize(q)
    tag_norm = tag.strip().lower() if isinstance(tag, str) and tag.strip() else None

    scored: list[dict[str, Any]] = []
    for item in report["valid"]:
        if os_filter and os_filter not in item["os_targets"]:
            continue
        if tag_norm and tag_norm not in item["tags"]:
            continue

        if not q:
            score = 1.0
        else:
            label_l = item["label"].lower()
            id_l = item["id"].lower()
            haystack = " ".join([id_l, label_l, item["target"].lower(), *item["tags"]])
            score = 0.0
            if q == id_l or q == label_l:
                score = 100.0
            elif id_l.startswith(q) or label_l.startswith(q):
                score = 80.0
            elif q in haystack:
                score = 60.0
            if q_tokens:
                hits = sum(1 for qt in q_tokens if qt in haystack)
                score = max(score, (hits / len(q_tokens)) * 55.0)
            ratio = SequenceMatcher(None, q, label_l).ratio() * 45.0
            score = max(score, ratio)
            if score < 18.0:
                continue

        scored.append({"score": round(score, 2), **item})

    scored.sort(key=lambda r: (-r["score"], r["id"]))
    return {
        "query": query,
        "count": min(len(scored), limit),
        "total_matches": len(scored),
        "results": scored[:limit],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP-compatible tool call."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "validate_catalog":
            return {"ok": True, "result": validate_catalog(args["entries"])}
        if tool_name == "build_launcher_manifest":
            return {
                "ok": True,
                "result": build_launcher_manifest(
                    entries=args["entries"],
                    catalog_name=str(args.get("catalog_name", "default-workspace")),
                    default_distro=str(args.get("default_distro", "Ubuntu")),
                ),
            }
        if tool_name == "search_shortcuts":
            return {
                "ok": True,
                "result": search_shortcuts(
                    entries=args["entries"],
                    query=args["query"],
                    os_filter=args.get("os_filter"),
                    tag=args.get("tag"),
                    limit=int(args.get("limit", 10)),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except KeyError as exc:
        return {"ok": False, "error": f"Missing required argument: {exc.args[0]}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Quick App Launcher CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        call_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, call_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
