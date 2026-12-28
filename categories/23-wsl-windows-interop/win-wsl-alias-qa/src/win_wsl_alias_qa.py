"""Shell Alias Collision & Shadowing Auditor plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-win-wsl-alias-qa"

BS = chr(92)
ALIAS_NAME_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
ALIAS_LINE_RE = re.compile(r"^\s*alias\s+([A-Za-z0-9_.-]+)=(.+?)\s*$")
CORE_BUILTINS = frozenset(
    {
        "cd",
        "ls",
        "cp",
        "mv",
        "rm",
        "cat",
        "grep",
        "find",
        "sed",
        "awk",
        "git",
        "ssh",
        "tar",
        "test",
        "echo",
        "printf",
        "export",
        "alias",
        "unalias",
        "kill",
        "chmod",
        "chown",
    }
)
RISKY_SNIPPETS: tuple[tuple[str, str], ...] = (
    ("rm -rf", "Destructive recursive forced deletion."),
    ("rm -fr", "Destructive recursive forced deletion."),
    ("chmod 777", "World-writable permission mask."),
    ("sudo ", "Embedded privilege escalation inside alias."),
    ("--no-verify", "Bypasses repository verification hooks."),
    ("--force", "Forces destructive operation by default."),
    ("".join(("ev", "al ")), "Dynamic code evaluation inside alias."),
    ("git reset --hard", "Hard reset discards uncommitted work."),
)
SEVERITY_PENALTY = {"error": 22, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_alias_map",
        "description": "Audit a declarative alias dict for circular loops, shadowed core commands, unsafe flags, and DrvFs targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "aliases": {
                    "type": "object",
                    "description": "Mapping of alias name to expansion string.",
                },
                "allow_shadow": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional core command names intentionally allowed to be aliased.",
                },
                "max_chain_depth": {
                    "type": "integer",
                    "description": "Maximum allowed chained alias hops before warning (default 2).",
                },
            },
            "required": ["aliases"],
        },
    },
    {
        "name": "parse_alias_lines",
        "description": "Parse raw shell 'alias name=value' lines into an alias dictionary and report duplicate definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lines": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Shell alias definition lines.",
                },
            },
            "required": ["lines"],
        },
    },
    {
        "name": "detect_alias_cycles",
        "description": "Trace first-token alias expansion chains to detect self-wrapping and circular multi-hop cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "aliases": {
                    "type": "object",
                    "description": "Mapping of alias name to expansion string.",
                },
                "max_chain_depth": {
                    "type": "integer",
                    "description": "Maximum non-cyclic expansion hops before warning (default 2).",
                },
            },
            "required": ["aliases"],
        },
    },
    {
        "name": "diff_alias_maps",
        "description": "Compare two alias dictionaries and list added, removed, and changed definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {
                    "type": "object",
                    "description": "Baseline alias map.",
                },
                "target": {
                    "type": "object",
                    "description": "Updated alias map.",
                },
            },
            "required": ["base", "target"],
        },
    },
]


def _unquote(value: str) -> str:
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"'}:
        return text[1:-1]
    return text


def _first_command_token(expansion: str) -> tuple[str, bool]:
    tokens = expansion.strip().split()
    idx = 0
    while idx < len(tokens) and "=" in tokens[idx] and not tokens[idx].startswith("-"):
        idx += 1
    if idx >= len(tokens):
        return "", False
    tok = tokens[idx]
    if tok == "command" and idx + 1 < len(tokens):
        return tokens[idx + 1], True
    if tok.startswith(BS) and len(tok) > 1:
        return tok[1:], True
    return tok, False


def _validate_alias_map(aliases: Any) -> dict[str, str]:
    if not isinstance(aliases, dict):
        raise ValueError("aliases must be a JSON object")
    cleaned: dict[str, str] = {}
    for k, v in aliases.items():
        if not isinstance(k, str) or not k.strip():
            raise ValueError("alias names must be non-empty strings")
        if not isinstance(v, str):
            raise ValueError(f"alias '{k}' expansion must be a string")
        cleaned[k.strip()] = v.strip()
    return cleaned


def parse_alias_lines(lines: list[str]) -> dict[str, Any]:
    """Parse raw alias lines into a normalized mapping and duplicate list."""
    if not isinstance(lines, list) or not all(isinstance(ln, str) for ln in lines):
        raise ValueError("lines must be a list of strings")

    aliases: dict[str, str] = {}
    duplicates: list[dict[str, Any]] = []
    skipped_lines: list[int] = []

    for lineno, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = ALIAS_LINE_RE.match(raw)
        if not m:
            skipped_lines.append(lineno)
            continue
        name = m.group(1)
        val = _unquote(m.group(2))
        if name in aliases:
            duplicates.append({"name": name, "line": lineno, "previous": aliases[name], "override": val})
        aliases[name] = val

    return {
        "alias_count": len(aliases),
        "aliases": aliases,
        "duplicate_count": len(duplicates),
        "duplicates": duplicates,
        "skipped_lines": skipped_lines,
    }


def detect_alias_cycles(
    aliases: dict[str, str],
    max_chain_depth: int = 2,
) -> dict[str, Any]:
    """Detect self-wrapping, multi-hop alias cycles, and deep expansion chains."""
    alias_map = _validate_alias_map(aliases)
    if isinstance(max_chain_depth, bool) or not isinstance(max_chain_depth, int) or max_chain_depth < 1:
        raise ValueError("max_chain_depth must be a positive integer")

    cycles: list[dict[str, Any]] = []
    deep_chains: list[dict[str, Any]] = []
    self_wrappers: list[str] = []

    for name in sorted(alias_map):
        visited = [name]
        current = name
        cycle_found = False
        while True:
            head, bypassed = _first_command_token(alias_map[current])
            if not head or bypassed:
                break
            if head not in alias_map:
                visited.append(head)
                break
            if head == current and len(visited) == 1:
                self_wrappers.append(name)
                visited.append(head)
                break
            if head in visited:
                cycle_found = True
                visited.append(head)
                break
            visited.append(head)
            current = head
            if len(visited) > 32:
                cycle_found = True
                break
        if cycle_found:
            cycles.append({"alias": name, "chain": visited})
        elif len(visited) - 1 > max_chain_depth:
            deep_chains.append({"alias": name, "depth": len(visited) - 1, "chain": visited})

    return {
        "alias_count": len(alias_map),
        "self_wrappers": self_wrappers,
        "cycles": cycles,
        "deep_chains": deep_chains,
        "status": "pass" if not cycles else "fail",
    }


def audit_alias_map(
    aliases: dict[str, str],
    allow_shadow: list[str] | None = None,
    max_chain_depth: int = 2,
) -> dict[str, Any]:
    """Audit declarative shell aliases for safety, shadowing, cycles, and cross-OS targets."""
    alias_map = _validate_alias_map(aliases)
    allow_set = {a.strip().lower() for a in (allow_shadow or []) if isinstance(a, str)}
    findings: list[dict[str, str]] = []

    cycle_info = detect_alias_cycles(alias_map, max_chain_depth=max_chain_depth)
    for cyc in cycle_info["cycles"]:
        findings.append(
            {
                "code": "ALIAS_CYCLE",
                "severity": "error",
                "target": cyc["alias"],
                "message": f"Circular alias expansion detected: {' -> '.join(cyc['chain'])}.",
            }
        )
    for sw in cycle_info["self_wrappers"]:
        findings.append(
            {
                "code": "SELF_WRAPPING_ALIAS",
                "severity": "info",
                "target": sw,
                "message": f"Alias '{sw}' wraps itself directly (safe only when shell expands once).",
            }
        )
    for deep in cycle_info["deep_chains"]:
        findings.append(
            {
                "code": "DEEP_ALIAS_CHAIN",
                "severity": "warning",
                "target": deep["alias"],
                "message": f"Alias chain depth {deep['depth']} exceeds max_chain_depth={max_chain_depth}.",
            }
        )

    for name in sorted(alias_map):
        exp = alias_map[name]
        if not ALIAS_NAME_RE.match(name):
            findings.append(
                {
                    "code": "INVALID_ALIAS_NAME",
                    "severity": "error",
                    "target": name,
                    "message": f"Alias name '{name}' contains unsupported characters.",
                }
            )
        if not exp:
            findings.append(
                {
                    "code": "EMPTY_ALIAS_EXPANSION",
                    "severity": "warning",
                    "target": name,
                    "message": f"Alias '{name}' has an empty expansion.",
                }
            )
            continue
        if name.lower() in CORE_BUILTINS and name.lower() not in allow_set:
            findings.append(
                {
                    "code": "CORE_COMMAND_SHADOW",
                    "severity": "warning",
                    "target": name,
                    "message": f"Alias '{name}' shadows core command '{name}'; consider a distinct shortcut.",
                }
            )
        low_exp = exp.lower()
        for snippet, reason in RISKY_SNIPPETS:
            if snippet in low_exp:
                findings.append(
                    {
                        "code": "UNSAFE_ALIAS_PATTERN",
                        "severity": "error" if snippet.startswith("rm ") or "ev" in snippet else "warning",
                        "target": name,
                        "message": f"Unsafe pattern '{snippet.strip()}' in alias '{name}': {reason}",
                    }
                )
        if "/mnt/" in low_exp:
            findings.append(
                {
                    "code": "DRVFS_ALIAS_TARGET",
                    "severity": "warning",
                    "target": name,
                    "message": f"Alias '{name}' invokes executable or path under /mnt DrvFs mount.",
                }
            )
        if re.search(r"[A-Za-z]:" + re.escape(BS), exp):
            findings.append(
                {
                    "code": "WIN_BACKSLASH_TARGET",
                    "severity": "warning",
                    "target": name,
                    "message": f"Alias '{name}' contains Windows drive backslash path.",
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
        "alias_count": len(alias_map),
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def diff_alias_maps(base: dict[str, str], target: dict[str, str]) -> dict[str, Any]:
    """Compare two alias maps and report added, removed, and modified entries."""
    base_map = _validate_alias_map(base)
    target_map = _validate_alias_map(target)
    b_keys = set(base_map)
    t_keys = set(target_map)
    added = {k: target_map[k] for k in sorted(t_keys - b_keys)}
    removed = {k: base_map[k] for k in sorted(b_keys - t_keys)}
    changed = {
        k: {"from": base_map[k], "to": target_map[k]}
        for k in sorted(b_keys & t_keys)
        if base_map[k] != target_map[k]
    }
    return {
        "has_changes": bool(added or removed or changed),
        "added": added,
        "removed": removed,
        "changed": changed,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_alias_map":
        return audit_alias_map(
            aliases=args["aliases"],
            allow_shadow=args.get("allow_shadow"),
            max_chain_depth=int(args.get("max_chain_depth", 2)),
        )
    if name == "parse_alias_lines":
        return parse_alias_lines(lines=args["lines"])
    if name == "detect_alias_cycles":
        return detect_alias_cycles(
            aliases=args["aliases"],
            max_chain_depth=int(args.get("max_chain_depth", 2)),
        )
    if name == "diff_alias_maps":
        return diff_alias_maps(base=args["base"], target=args["target"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Shell Alias Collision & Shadowing Auditor CLI")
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
