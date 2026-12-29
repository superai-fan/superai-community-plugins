"""PATH Binary Shadowing & Shim Order Audit plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-tool-shim-qa"

BS = chr(92)
WIN_DRIVE_PREFIX_RE = re.compile(r"^([A-Za-z]):/(.*)$")
WSL_MNT_RE = re.compile(r"^/mnt/([a-zA-Z])(?:/(.*))?$")
SHIM_HINT_RE = re.compile(
    r"(?:^|/)(?:shims?|mise/shims|asdf/shims|pyenv/shims|nodenv/shims|rbenv/shims|volta/bin|proto/shims)(?:/|$)",
    re.IGNORECASE,
)
EXE_EXTS = (".exe", ".bat", ".com", ".ps1")
DEFAULT_CROSS_OS_COMMANDS = ("python", "python3", "node", "npm", "git", "code", "rg", "jq")
LAYER_PRIORITY = {
    "shim_dir": 0,
    "native_ext4": 1,
    "wsl_mnt_drvfs": 2,
    "win_host": 3,
    "unknown": 4,
}
SEVERITY_PENALTY = {"error": 20, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "resolve_command_winners",
        "description": "Resolve winning executable path, layer classification, and shadowed chain for each command across ordered search_dirs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "search_dirs": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ordered PATH-like search directories.",
                },
                "commands": {
                    "type": "object",
                    "description": "Mapping of command name to list of candidate executable paths.",
                },
                "prefer_exact_name": {
                    "type": "boolean",
                    "description": "Require exact basename match before matching host extensions like .exe.",
                },
            },
            "required": ["search_dirs", "commands"],
        },
    },
    {
        "name": "audit_shim_order",
        "description": "Audit ordered search_dirs and command manifests for cross-OS shadowing, duplicates, invalid entries, and expected-layer violations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "search_dirs": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ordered PATH-like search directories.",
                },
                "commands": {
                    "type": "object",
                    "description": "Mapping of command name to list of candidate executable paths.",
                },
                "expected_layers": {
                    "type": "object",
                    "description": "Optional mapping of command name to expected winning layer (shim_dir, native_ext4, wsl_mnt_drvfs, win_host).",
                },
                "allow_host_commands": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional command names intentionally allowed to resolve from host or DrvFs layers.",
                },
            },
            "required": ["search_dirs", "commands"],
        },
    },
    {
        "name": "detect_shim_issues",
        "description": "Inspect shim wrapper records for self-wrapping loops, multi-hop cycles, broken targets, and cross-OS hops.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shims": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of shim records with name, source, target, and optional exists boolean.",
                },
                "known_targets": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional allowlist of existing executable target paths.",
                },
                "max_hops": {
                    "type": "integer",
                    "description": "Maximum allowed wrapper hops before flagging a warning (default 2).",
                },
            },
            "required": ["shims"],
        },
    },
    {
        "name": "suggest_path_reorder",
        "description": "Suggest a reordered search_dirs list placing shim and native ext4 dirs ahead of DrvFs host mounts and report shadow reduction.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "search_dirs": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ordered PATH-like search directories.",
                },
                "commands": {
                    "type": "object",
                    "description": "Mapping of command name to list of candidate executable paths.",
                },
                "keep_shim_first": {
                    "type": "boolean",
                    "description": "Place shim directories ahead of native ext4 directories (default true).",
                },
                "deduplicate": {
                    "type": "boolean",
                    "description": "Drop duplicate normalized entries from suggested ordering (default true).",
                },
            },
            "required": ["search_dirs"],
        },
    },
]


def _normalize_path(raw: str) -> str:
    """Normalize slash style and trailing slashes without altering semantic roots."""
    if not isinstance(raw, str):
        raise ValueError("path must be a string")
    text = raw.strip().replace(BS, "/")
    if not text:
        return ""
    drive_match = WIN_DRIVE_PREFIX_RE.match(text)
    if drive_match:
        letter = drive_match.group(1).lower()
        rest = re.sub(r"/+", "/", drive_match.group(2)).rstrip("/")
        return f"{letter}:/{rest}" if rest else f"{letter}:/"
    collapsed = re.sub(r"/+", "/", text)
    if collapsed != "/":
        collapsed = collapsed.rstrip("/")
    return collapsed


def _dirname(path: str) -> str:
    norm = _normalize_path(path)
    if not norm or norm == "/":
        return norm
    drive_root = WIN_DRIVE_PREFIX_RE.match(norm)
    if drive_root and not drive_root.group(2):
        return norm
    idx = norm.rfind("/")
    if idx < 0:
        return ""
    if idx == 0:
        return "/"
    prefix = norm[:idx]
    if re.fullmatch(r"[A-Za-z]:", prefix):
        return f"{prefix}/"
    return prefix


def _basename(path: str) -> str:
    norm = _normalize_path(path)
    if not norm or norm == "/":
        return ""
    idx = norm.rfind("/")
    return norm[idx + 1 :] if idx >= 0 else norm


def _classify_layer(path: str) -> str:
    norm = _normalize_path(path)
    if not norm:
        return "unknown"
    if WIN_DRIVE_PREFIX_RE.match(norm):
        return "win_host"
    if WSL_MNT_RE.match(norm):
        return "wsl_mnt_drvfs"
    if SHIM_HINT_RE.search(norm):
        return "shim_dir"
    if norm.startswith("/"):
        return "native_ext4"
    return "unknown"


def _is_host_layer(layer: str) -> bool:
    return layer in {"wsl_mnt_drvfs", "win_host"}


def _canonical_key(path: str) -> str:
    norm = _normalize_path(path)
    layer = _classify_layer(norm)
    if layer in {"win_host", "wsl_mnt_drvfs"}:
        return norm.lower()
    return norm


def _stem_matches_command(filename: str, command: str, prefer_exact_name: bool) -> bool:
    low_file = filename.lower()
    low_cmd = command.lower()
    if low_file == low_cmd:
        return True
    if prefer_exact_name:
        return False
    for ext in EXE_EXTS:
        if low_file == f"{low_cmd}{ext}":
            return True
    return False


def _validate_search_dirs(search_dirs: Any) -> list[str]:
    if not isinstance(search_dirs, list) or not all(isinstance(item, str) for item in search_dirs):
        raise ValueError("search_dirs must be a list of strings")
    return [_normalize_path(item) for item in search_dirs]


def _validate_commands(commands: Any) -> dict[str, list[str]]:
    if not isinstance(commands, dict):
        raise ValueError("commands must be an object mapping command names to path lists")
    cleaned: dict[str, list[str]] = {}
    for cmd, paths in commands.items():
        if not isinstance(cmd, str) or not cmd.strip():
            raise ValueError("command names must be non-empty strings")
        if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
            raise ValueError(f"candidate paths for '{cmd}' must be a list of strings")
        cleaned[cmd.strip()] = [_normalize_path(p) for p in paths if _normalize_path(p)]
    return cleaned


def _match_candidates_for_dir(
    search_dir: str,
    command: str,
    candidates: list[str],
    prefer_exact_name: bool,
) -> list[str]:
    dir_key = _canonical_key(search_dir)
    if not dir_key:
        return []
    exact_hits: list[str] = []
    ext_hits: list[str] = []
    for cand in candidates:
        if _canonical_key(_dirname(cand)) != dir_key:
            continue
        base = _basename(cand)
        if base.lower() == command.lower():
            exact_hits.append(cand)
        elif not prefer_exact_name and _stem_matches_command(base, command, False):
            ext_hits.append(cand)
    return exact_hits + ext_hits


def resolve_command_winners(
    search_dirs: list[str],
    commands: dict[str, list[str]],
    prefer_exact_name: bool = False,
) -> dict[str, Any]:
    """Resolve winning executable and shadowed candidates for each command."""
    norm_dirs = _validate_search_dirs(search_dirs)
    norm_cmds = _validate_commands(commands)
    results: dict[str, dict[str, Any]] = {}
    unresolved: list[str] = []
    cross_os_shadowed: list[str] = []

    for cmd in sorted(norm_cmds):
        candidates = norm_cmds[cmd]
        ordered_hits: list[dict[str, Any]] = []
        seen_keys: set[str] = set()
        for index, sdir in enumerate(norm_dirs):
            if not sdir:
                continue
            for hit in _match_candidates_for_dir(sdir, cmd, candidates, prefer_exact_name):
                key = _canonical_key(hit)
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                ordered_hits.append(
                    {
                        "path": hit,
                        "dir": sdir,
                        "dir_index": index,
                        "layer": _classify_layer(hit),
                    }
                )
        if not ordered_hits:
            unresolved.append(cmd)
            results[cmd] = {
                "winner": None,
                "winner_layer": "unresolved",
                "shadowed": [],
                "cross_os_shadow": False,
                "candidate_count": 0,
            }
            continue

        winner = ordered_hits[0]
        shadowed = ordered_hits[1:]
        has_native_shadow = any(not _is_host_layer(item["layer"]) for item in shadowed)
        cross_shadow = _is_host_layer(winner["layer"]) and has_native_shadow
        if cross_shadow:
            cross_os_shadowed.append(cmd)
        results[cmd] = {
            "winner": winner["path"],
            "winner_dir": winner["dir"],
            "winner_dir_index": winner["dir_index"],
            "winner_layer": winner["layer"],
            "shadowed": shadowed,
            "cross_os_shadow": cross_shadow,
            "candidate_count": len(ordered_hits),
        }

    return {
        "commands": results,
        "resolved_count": len(norm_cmds) - len(unresolved),
        "unresolved": unresolved,
        "cross_os_shadowed": cross_os_shadowed,
        "search_dir_count": len(norm_dirs),
    }


def audit_shim_order(
    search_dirs: list[str],
    commands: dict[str, list[str]],
    expected_layers: dict[str, str] | None = None,
    allow_host_commands: list[str] | None = None,
) -> dict[str, Any]:
    """Audit search_dirs ordering and cross-OS command shadowing."""
    norm_dirs = _validate_search_dirs(search_dirs)
    norm_cmds = _validate_commands(commands)
    expected = expected_layers if isinstance(expected_layers, dict) else {}
    allow_host = {c.strip().lower() for c in (allow_host_commands or []) if isinstance(c, str)}

    findings: list[dict[str, Any]] = []
    seen_dirs: dict[str, int] = {}
    first_host_idx: int | None = None
    for idx, sdir in enumerate(norm_dirs):
        if not sdir:
            findings.append(
                {
                    "code": "EMPTY_PATH_ENTRY",
                    "severity": "warning",
                    "target": f"index:{idx}",
                    "message": "Empty search_dirs entry behaves like current working directory.",
                }
            )
            continue
        if sdir == "." or not (sdir.startswith("/") or WIN_DRIVE_PREFIX_RE.match(sdir)):
            findings.append(
                {
                    "code": "RELATIVE_PATH_ENTRY",
                    "severity": "warning",
                    "target": sdir,
                    "message": "Relative directory in PATH can hijack command resolution.",
                }
            )
        key = _canonical_key(sdir)
        if key in seen_dirs:
            findings.append(
                {
                    "code": "DUPLICATE_PATH_ENTRY",
                    "severity": "info",
                    "target": sdir,
                    "message": f"Duplicate search_dirs entry already seen at index {seen_dirs[key]}.",
                }
            )
        else:
            seen_dirs[key] = idx
        layer = _classify_layer(sdir)
        if _is_host_layer(layer) and first_host_idx is None:
            first_host_idx = idx
        elif not _is_host_layer(layer) and first_host_idx is not None and layer in {"shim_dir", "native_ext4"}:
            findings.append(
                {
                    "code": "NATIVE_AFTER_HOST_DIR",
                    "severity": "warning",
                    "target": sdir,
                    "message": f"{layer} directory appears after DrvFs/host entry at index {first_host_idx}.",
                }
            )

    resolution = resolve_command_winners(norm_dirs, norm_cmds)
    for cmd, info in resolution["commands"].items():
        winner_layer = info["winner_layer"]
        if winner_layer == "unresolved":
            findings.append(
                {
                    "code": "COMMAND_UNRESOLVED",
                    "severity": "info",
                    "target": cmd,
                    "message": f"Command '{cmd}' did not match any candidate inside search_dirs.",
                }
            )
            continue
        if info["cross_os_shadow"] and cmd.lower() not in allow_host:
            findings.append(
                {
                    "code": "CROSS_OS_BINARY_SHADOW",
                    "severity": "error",
                    "target": cmd,
                    "message": (
                        f"Host/DrvFs '{info['winner']}' shadows native binary "
                        f"'{info['shadowed'][0]['path']}'."
                    ),
                }
            )
        elif cmd.lower() in DEFAULT_CROSS_OS_COMMANDS and _is_host_layer(winner_layer) and cmd.lower() not in allow_host:
            findings.append(
                {
                    "code": "HOST_ONLY_CORE_COMMAND",
                    "severity": "warning",
                    "target": cmd,
                    "message": f"Core toolchain command '{cmd}' resolves only to {winner_layer} layer.",
                }
            )
        elif info["shadowed"] and cmd.lower() not in allow_host:
            findings.append(
                {
                    "code": "SAME_LAYER_SHADOW",
                    "severity": "info",
                    "target": cmd,
                    "message": f"Command '{cmd}' has {len(info['shadowed'])} shadowed candidate(s).",
                }
            )
        if cmd in expected and expected[cmd] != winner_layer:
            findings.append(
                {
                    "code": "EXPECTED_LAYER_MISMATCH",
                    "severity": "error",
                    "target": cmd,
                    "message": f"Expected '{cmd}' on layer '{expected[cmd]}' but resolved to '{winner_layer}'.",
                }
            )

    score = 100
    counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        sev = item["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        score -= SEVERITY_PENALTY.get(sev, 0)
    score = max(0, score)

    return {
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
        "resolution": resolution,
    }


def detect_shim_issues(
    shims: list[dict[str, Any]],
    known_targets: list[str] | None = None,
    max_hops: int = 2,
) -> dict[str, Any]:
    """Validate shim wrapper records for loops, long chains, missing targets, and cross-OS hops."""
    if not isinstance(shims, list):
        raise ValueError("shims must be a list of objects")
    if not isinstance(max_hops, int) or max_hops < 1:
        raise ValueError("max_hops must be a positive integer")

    known_set = {_canonical_key(t) for t in (known_targets or []) if isinstance(t, str) and t.strip()}
    source_map: dict[str, dict[str, Any]] = {}
    findings: list[dict[str, Any]] = []
    chains: list[dict[str, Any]] = []

    for idx, raw in enumerate(shims):
        if not isinstance(raw, dict):
            raise ValueError(f"shim entry at index {idx} must be an object")
        name = str(raw.get("name", "")).strip() or f"shim_{idx}"
        source = _normalize_path(str(raw.get("source", "")))
        target = _normalize_path(str(raw.get("target", "")))
        exists_flag = raw.get("exists")
        if not source or not target:
            findings.append(
                {
                    "code": "INVALID_SHIM_RECORD",
                    "severity": "error",
                    "target": name,
                    "message": "Shim record must include non-empty source and target paths.",
                }
            )
            continue
        src_key = _canonical_key(source)
        tgt_key = _canonical_key(target)
        record = {
            "name": name,
            "source": source,
            "target": target,
            "source_key": src_key,
            "target_key": tgt_key,
            "exists": exists_flag,
        }
        source_map[src_key] = record
        if src_key == tgt_key:
            findings.append(
                {
                    "code": "SELF_SHIM_LOOP",
                    "severity": "error",
                    "target": name,
                    "message": f"Shim '{source}' wraps itself directly.",
                }
            )
        if exists_flag is False or (known_set and tgt_key not in known_set and tgt_key not in source_map):
            pass
        src_layer = _classify_layer(source)
        tgt_layer = _classify_layer(target)
        if src_layer in {"shim_dir", "native_ext4"} and _is_host_layer(tgt_layer):
            findings.append(
                {
                    "code": "CROSS_OS_SHIM_HOP",
                    "severity": "warning",
                    "target": name,
                    "message": f"Native/shim '{source}' forwards into host layer target '{target}'.",
                }
            )

    for src_key, start in source_map.items():
        if start["exists"] is False:
            findings.append(
                {
                    "code": "BROKEN_SHIM_TARGET",
                    "severity": "error",
                    "target": start["name"],
                    "message": f"Shim target '{start['target']}' is marked missing.",
                }
            )
        elif known_set and start["target_key"] not in known_set and start["target_key"] not in source_map:
            findings.append(
                {
                    "code": "UNKNOWN_SHIM_TARGET",
                    "severity": "warning",
                    "target": start["name"],
                    "message": f"Shim target '{start['target']}' is not listed in known_targets.",
                }
            )

        visited = [src_key]
        current_key = start["target_key"]
        cycle_detected = current_key == src_key
        hops = 1
        while not cycle_detected and current_key in source_map:
            if current_key in visited:
                cycle_detected = True
                break
            visited.append(current_key)
            current_key = source_map[current_key]["target_key"]
            hops += 1
            if hops > 32:
                cycle_detected = True
                break
        chains.append(
            {
                "name": start["name"],
                "source": start["source"],
                "final_target": current_key,
                "hops": hops,
                "cycle": cycle_detected,
            }
        )
        if cycle_detected and start["target_key"] != src_key:
            findings.append(
                {
                    "code": "MULTI_HOP_SHIM_CYCLE",
                    "severity": "error",
                    "target": start["name"],
                    "message": f"Multi-hop shim cycle detected starting at '{start['source']}'.",
                }
            )
        elif not cycle_detected and hops > max_hops:
            findings.append(
                {
                    "code": "EXCESSIVE_SHIM_HOPS",
                    "severity": "warning",
                    "target": start["name"],
                    "message": f"Shim chain has {hops} hops, exceeding max_hops={max_hops}.",
                }
            )

    errors = sum(1 for f in findings if f["severity"] == "error")
    return {
        "shim_count": len(source_map),
        "chain_count": len(chains),
        "chains": chains,
        "findings": findings,
        "status": "pass" if errors == 0 else "fail",
    }


def suggest_path_reorder(
    search_dirs: list[str],
    commands: dict[str, list[str]] | None = None,
    keep_shim_first: bool = True,
    deduplicate: bool = True,
) -> dict[str, Any]:
    """Reorder search_dirs so shim/native dirs precede DrvFs host entries."""
    norm_dirs = _validate_search_dirs(search_dirs)
    seen: set[str] = set()
    kept: list[tuple[int, int, str]] = []
    removed_entries: list[str] = []

    for idx, sdir in enumerate(norm_dirs):
        if not sdir or sdir == ".":
            removed_entries.append(sdir or "<empty>")
            continue
        key = _canonical_key(sdir)
        if deduplicate and key in seen:
            removed_entries.append(sdir)
            continue
        seen.add(key)
        layer = _classify_layer(sdir)
        priority = LAYER_PRIORITY.get(layer, 4)
        if not keep_shim_first and layer == "shim_dir":
            priority = 1
        elif not keep_shim_first and layer == "native_ext4":
            priority = 0
        kept.append((priority, idx, sdir))

    kept.sort(key=lambda item: (item[0], item[1]))
    suggested = [item[2] for item in kept]

    summary: dict[str, Any] = {
        "original_search_dirs": norm_dirs,
        "suggested_search_dirs": suggested,
        "removed_entries": removed_entries,
        "changed": suggested != norm_dirs,
        "export_line": f"PATH=\"{':'.join(suggested)}\"",
    }
    if commands is not None:
        before = resolve_command_winners(norm_dirs, commands)
        after = resolve_command_winners(suggested, commands)
        summary["cross_os_shadows_before"] = len(before["cross_os_shadowed"])
        summary["cross_os_shadows_after"] = len(after["cross_os_shadowed"])
        summary["shadowed_commands_before"] = before["cross_os_shadowed"]
        summary["shadowed_commands_after"] = after["cross_os_shadowed"]
    return summary


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "resolve_command_winners":
        return resolve_command_winners(
            search_dirs=args["search_dirs"],
            commands=args["commands"],
            prefer_exact_name=bool(args.get("prefer_exact_name", False)),
        )
    if name == "audit_shim_order":
        return audit_shim_order(
            search_dirs=args["search_dirs"],
            commands=args["commands"],
            expected_layers=args.get("expected_layers"),
            allow_host_commands=args.get("allow_host_commands"),
        )
    if name == "detect_shim_issues":
        return detect_shim_issues(
            shims=args["shims"],
            known_targets=args.get("known_targets"),
            max_hops=int(args.get("max_hops", 2)),
        )
    if name == "suggest_path_reorder":
        return suggest_path_reorder(
            search_dirs=args["search_dirs"],
            commands=args.get("commands"),
            keep_shim_first=bool(args.get("keep_shim_first", True)),
            deduplicate=bool(args.get("deduplicate", True)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PATH Binary Shadowing & Shim Order Audit CLI")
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
