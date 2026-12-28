"""Pure-stdlib edit-script, Damerau/Levenshtein, LCS, word diff, and similarity matrix toolkit."""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-levenshtein-diff-op"

_WORD_TOK_RE = re.compile(r"\w+|\s+|[^\w\s]", re.UNICODE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "edit_script",
        "description": "Compute minimal Wagner-Fischer/Damerau edit script (equal/insert/delete/replace/swap).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "target": {"type": "string"},
                "allow_swap": {"type": "boolean"},
            },
            "required": ["source", "target"],
        },
    },
    {
        "name": "apply_edit_script",
        "description": "Replay an edit script onto source text with strict character verification.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "ops": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["source", "ops"],
        },
    },
    {
        "name": "lcs_alignment",
        "description": "Compute Longest Common Subsequence (LCS), coverage ratios, and inline markup.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "target": {"type": "string"},
            },
            "required": ["source", "target"],
        },
    },
    {
        "name": "word_level_diff",
        "description": "Compute word-level diff preserving whitespace and punctuation with markup and stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "target": {"type": "string"},
            },
            "required": ["source", "target"],
        },
    },
    {
        "name": "similarity_matrix",
        "description": "Compute pairwise normalized edit similarity and distance matrix for strings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "string"}},
                "allow_swap": {"type": "boolean"},
                "case_sensitive": {"type": "boolean"},
            },
            "required": ["items"],
        },
    },
]


def _dp_table(src: str, tgt: str, allow_swap: bool) -> list[list[int]]:
    m, n = len(src), len(tgt)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1):
        dp[i][0] = i
    for j in range(n + 1):
        dp[0][j] = j
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            cost = 0 if src[i - 1] == tgt[j - 1] else 1
            best = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
            if allow_swap and i > 1 and j > 1 and src[i - 1] == tgt[j - 2] and src[i - 2] == tgt[j - 1]:
                best = min(best, dp[i - 2][j - 2] + 1)
            dp[i][j] = best
    return dp


def edit_script(source: str, target: str, allow_swap: bool = True) -> dict[str, Any]:
    """Compute minimal edit distance and full replayable edit script."""
    if not isinstance(source, str) or not isinstance(target, str):
        raise ValueError("source and target must be strings")
    dp = _dp_table(source, target, allow_swap=allow_swap)
    i, j = len(source), len(target)
    ops_rev: list[dict[str, Any]] = []

    while i > 0 or j > 0:
        if allow_swap and i > 1 and j > 1 and source[i - 1] == target[j - 2] and source[i - 2] == target[j - 1] and dp[i][j] == dp[i - 2][j - 2] + 1:
            ops_rev.append({"op": "swap", "old": source[i - 2 : i], "new": target[j - 2 : j]})
            i -= 2
            j -= 2
        elif i > 0 and j > 0 and source[i - 1] == target[j - 1] and dp[i][j] == dp[i - 1][j - 1]:
            ops_rev.append({"op": "equal", "old": source[i - 1], "new": target[j - 1]})
            i -= 1
            j -= 1
        elif i > 0 and j > 0 and dp[i][j] == dp[i - 1][j - 1] + 1:
            ops_rev.append({"op": "replace", "old": source[i - 1], "new": target[j - 1]})
            i -= 1
            j -= 1
        elif j > 0 and dp[i][j] == dp[i][j - 1] + 1:
            ops_rev.append({"op": "insert", "old": "", "new": target[j - 1]})
            j -= 1
        else:
            ops_rev.append({"op": "delete", "old": source[i - 1], "new": ""})
            i -= 1

    ops_rev.reverse()
    dist = dp[len(source)][len(target)]
    denom = max(len(source), len(target))
    similarity = round(1.0 - dist / denom, 4) if denom else 1.0
    counts: dict[str, int] = {}
    for entry in ops_rev:
        counts[entry["op"]] = counts.get(entry["op"], 0) + 1
    return {
        "distance": dist,
        "similarity": similarity,
        "allow_swap": allow_swap,
        "counts": counts,
        "ops": ops_rev,
    }


def apply_edit_script(source: str, ops: list[dict[str, Any]]) -> dict[str, Any]:
    """Replay an edit script onto source text with strict verification."""
    if not isinstance(source, str) or not isinstance(ops, list):
        raise ValueError("source must be a string and ops must be a list")
    cursor = 0
    out: list[str] = []
    for idx, step in enumerate(ops):
        if not isinstance(step, dict) or "op" not in step:
            raise ValueError(f"Invalid op entry at index {idx}")
        kind = step["op"]
        old = str(step.get("old", ""))
        new = str(step.get("new", ""))
        if kind == "insert":
            out.append(new)
        elif kind in ("equal", "delete", "replace", "swap"):
            actual = source[cursor : cursor + len(old)]
            if actual != old:
                raise ValueError(f"Op {idx} ({kind}) mismatch at offset {cursor}: expected {old!r}, got {actual!r}")
            cursor += len(old)
            if kind == "equal":
                out.append(old)
            elif kind in ("replace", "swap"):
                out.append(new)
        else:
            raise ValueError(f"Unsupported edit op: {kind!r}")
    if cursor != len(source):
        raise ValueError(f"Edit script did not consume entire source ({cursor}/{len(source)})")
    return {"applied_ops": len(ops), "result": "".join(out)}


def lcs_alignment(source: str, target: str) -> dict[str, Any]:
    """Compute Longest Common Subsequence (LCS) and inline diff markup."""
    if not isinstance(source, str) or not isinstance(target, str):
        raise ValueError("source and target must be strings")
    m, n = len(source), len(target)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m - 1, -1, -1):
        for j in range(n - 1, -1, -1):
            if source[i] == target[j]:
                dp[i][j] = 1 + dp[i + 1][j + 1]
            else:
                dp[i][j] = max(dp[i + 1][j], dp[i][j + 1])

    lcs_chars: list[str] = []
    markup: list[str] = []
    i = j = 0
    while i < m and j < n:
        if source[i] == target[j]:
            lcs_chars.append(source[i])
            markup.append(source[i])
            i += 1
            j += 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            markup.append(f"[-{source[i]}-]")
            i += 1
        else:
            markup.append(f"{{+{target[j]}+}}")
            j += 1
    while i < m:
        markup.append(f"[-{source[i]}-]")
        i += 1
    while j < n:
        markup.append(f"{{+{target[j]}+}}")
        j += 1

    lcs_str = "".join(lcs_chars)
    return {
        "lcs": lcs_str,
        "lcs_length": len(lcs_str),
        "source_coverage": round(len(lcs_str) / m, 4) if m else 1.0,
        "target_coverage": round(len(lcs_str) / n, 4) if n else 1.0,
        "inline_markup": "".join(markup),
    }


def word_level_diff(source: str, target: str) -> dict[str, Any]:
    """Compute token-aware word-level diff preserving whitespace and punctuation."""
    if not isinstance(source, str) or not isinstance(target, str):
        raise ValueError("source and target must be strings")
    a_toks = _WORD_TOK_RE.findall(source)
    b_toks = _WORD_TOK_RE.findall(target)
    matcher = difflib.SequenceMatcher(a=a_toks, b=b_toks)
    spans: list[dict[str, str]] = []
    inline_parts: list[str] = []
    counts = {"equal": 0, "insert": 0, "delete": 0, "replace": 0}

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        old_seg = "".join(a_toks[i1:i2])
        new_seg = "".join(b_toks[j1:j2])
        spans.append({"op": tag, "old": old_seg, "new": new_seg})
        counts[tag] = counts.get(tag, 0) + 1
        if tag == "equal":
            inline_parts.append(old_seg)
        elif tag == "delete":
            inline_parts.append(f"[-{old_seg}-]")
        elif tag == "insert":
            inline_parts.append(f"{{+{new_seg}+}}")
        else:
            inline_parts.append(f"[-{old_seg}-]{{+{new_seg}+}}")

    return {
        "equal": source == target,
        "similarity": round(matcher.ratio(), 4),
        "counts": counts,
        "inline_markup": "".join(inline_parts),
        "spans": spans,
    }


def similarity_matrix(
    items: list[str],
    allow_swap: bool = True,
    case_sensitive: bool = False,
) -> dict[str, Any]:
    """Compute pairwise normalized similarity and edit-distance matrices."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list of strings")
    norm = [str(x) if case_sensitive else str(x).lower() for x in items]
    k = len(norm)
    sim_mat = [[1.0] * k for _ in range(k)]
    dist_mat = [[0] * k for _ in range(k)]
    closest: dict[str, Any] | None = None
    farthest: dict[str, Any] | None = None

    for i in range(k):
        for j in range(i + 1, k):
            dp = _dp_table(norm[i], norm[j], allow_swap=allow_swap)
            d = dp[len(norm[i])][len(norm[j])]
            denom = max(len(norm[i]), len(norm[j]))
            s = round(1.0 - d / denom, 4) if denom else 1.0
            dist_mat[i][j] = dist_mat[j][i] = d
            sim_mat[i][j] = sim_mat[j][i] = s
            pair = {"a": items[i], "b": items[j], "similarity": s, "distance": d}
            if closest is None or s > closest["similarity"]:
                closest = pair
            if farthest is None or s < farthest["similarity"]:
                farthest = pair

    return {
        "count": k,
        "items": items,
        "similarity_matrix": sim_mat,
        "distance_matrix": dist_mat,
        "closest_pair": closest,
        "farthest_pair": farthest,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "edit_script":
            res = edit_script(source=args["source"], target=args["target"], allow_swap=bool(args.get("allow_swap", True)))
        elif tool_name == "apply_edit_script":
            res = apply_edit_script(source=args["source"], ops=args["ops"])
        elif tool_name == "lcs_alignment":
            res = lcs_alignment(source=args["source"], target=args["target"])
        elif tool_name == "word_level_diff":
            res = word_level_diff(source=args["source"], target=args["target"])
        elif tool_name == "similarity_matrix":
            res = similarity_matrix(
                items=args["items"],
                allow_swap=bool(args.get("allow_swap", True)),
                case_sensitive=bool(args.get("case_sensitive", False)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Edit script & sequence alignment toolkit")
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
