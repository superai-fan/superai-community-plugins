"""Pure-stdlib unified diff and semantic JSON RFC 6902 diff/patch engine."""

from __future__ import annotations

import argparse
import copy
import difflib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-diff-patch-studio"

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?:\s*(.*))?$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_unified_diff",
        "description": "Generate unified diff, summary stats, and optional side-by-side rows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_text": {"type": "string"},
                "new_text": {"type": "string"},
                "from_file": {"type": "string"},
                "to_file": {"type": "string"},
                "context_lines": {"type": "integer"},
                "include_side_by_side": {"type": "boolean"},
            },
            "required": ["old_text", "new_text"],
        },
    },
    {
        "name": "parse_unified_diff",
        "description": "Parse a unified diff into structured headers, hunks, and summary stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
            },
            "required": ["diff_text"],
        },
    },
    {
        "name": "apply_unified_patch",
        "description": "Safely apply or reverse a unified diff with strict context verification.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_text": {"type": "string"},
                "diff_text": {"type": "string"},
                "reverse": {"type": "boolean"},
                "strict_counts": {"type": "boolean"},
            },
            "required": ["source_text", "diff_text"],
        },
    },
    {
        "name": "json_diff_rfc6902",
        "description": "Compute semantic RFC 6902 JSON Patch operations between two JSON values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old": {"description": "Original JSON value."},
                "new": {"description": "Target JSON value."},
            },
            "required": ["old", "new"],
        },
    },
    {
        "name": "json_patch_rfc6902",
        "description": "Atomically apply RFC 6902 JSON Patch operations to a JSON document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document": {"description": "Original JSON value."},
                "patch": {"type": "array", "items": {"type": "object"}},
                "dry_run": {"type": "boolean"},
            },
            "required": ["document", "patch"],
        },
    },
]


def _escape_pointer(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


def _unescape_pointer(token: str) -> str:
    return token.replace("~1", "/").replace("~0", "~")


def _split_pointer(pointer: str) -> list[str]:
    if pointer == "":
        return []
    if not pointer.startswith("/"):
        raise ValueError(f"Invalid JSON Pointer (must start with '/'): {pointer!r}")
    return [_unescape_pointer(part) for part in pointer[1:].split("/")]


def _join_pointer(parts: list[str]) -> str:
    if not parts:
        return ""
    return "/" + "/".join(_escape_pointer(p) for p in parts)


def _split_lines_keep_newline(text: str) -> tuple[list[str], bool]:
    if text == "":
        return [], False
    ends_with_nl = text.endswith("\n")
    lines = text.splitlines(keepends=False)
    return lines, ends_with_nl


def _build_side_by_side(old_lines: list[str], new_lines: list[str]) -> list[dict[str, Any]]:
    matcher = difflib.SequenceMatcher(a=old_lines, b=new_lines)
    rows: list[dict[str, Any]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                rows.append({
                    "kind": "equal",
                    "old_line": i1 + offset + 1,
                    "new_line": j1 + offset + 1,
                    "old_text": old_lines[i1 + offset],
                    "new_text": new_lines[j1 + offset],
                })
        elif tag == "delete":
            for idx in range(i1, i2):
                rows.append({"kind": "delete", "old_line": idx + 1, "new_line": None, "old_text": old_lines[idx], "new_text": None})
        elif tag == "insert":
            for idx in range(j1, j2):
                rows.append({"kind": "insert", "old_line": None, "new_line": idx + 1, "old_text": None, "new_text": new_lines[idx]})
        elif tag == "replace":
            span = max(i2 - i1, j2 - j1)
            for offset in range(span):
                has_old = i1 + offset < i2
                has_new = j1 + offset < j2
                rows.append({
                    "kind": "replace",
                    "old_line": (i1 + offset + 1) if has_old else None,
                    "new_line": (j1 + offset + 1) if has_new else None,
                    "old_text": old_lines[i1 + offset] if has_old else None,
                    "new_text": new_lines[j1 + offset] if has_new else None,
                })
    return rows


def generate_unified_diff(
    old_text: str,
    new_text: str,
    from_file: str = "a/file.txt",
    to_file: str = "b/file.txt",
    context_lines: int = 3,
    include_side_by_side: bool = False,
) -> dict[str, Any]:
    """Generate a unified diff and summary stats between two text strings."""
    if not isinstance(old_text, str) or not isinstance(new_text, str):
        raise ValueError("old_text and new_text must be strings")
    if context_lines < 0 or context_lines > 50:
        raise ValueError("context_lines must be between 0 and 50")

    old_lines_nl = old_text.splitlines(keepends=True)
    new_lines_nl = new_text.splitlines(keepends=True)
    diff_lines = list(
        difflib.unified_diff(old_lines_nl, new_lines_nl, fromfile=from_file, tofile=to_file, n=context_lines)
    )
    rendered_lines: list[str] = []
    for line in diff_lines:
        if line.endswith("\n"):
            rendered_lines.append(line)
        else:
            rendered_lines.append(line + "\n\\ No newline at end of file\n")
    diff_text = "".join(rendered_lines)
    parsed = parse_unified_diff(diff_text) if diff_text else {
        "from_file": from_file,
        "to_file": to_file,
        "hunks": [],
        "stats": {"hunks": 0, "insertions": 0, "deletions": 0, "context": 0, "changed_lines": 0},
    }
    result: dict[str, Any] = {
        "identical": old_text == new_text,
        "from_file": from_file,
        "to_file": to_file,
        "diff": diff_text,
        "stats": parsed["stats"],
        "hunks": parsed["hunks"],
    }
    if include_side_by_side:
        old_raw, _ = _split_lines_keep_newline(old_text)
        new_raw, _ = _split_lines_keep_newline(new_text)
        result["side_by_side"] = _build_side_by_side(old_raw, new_raw)
    return result


def parse_unified_diff(diff_text: str) -> dict[str, Any]:
    """Parse a single-file unified diff into structured headers, hunks, and stats."""
    if not isinstance(diff_text, str):
        raise ValueError("diff_text must be a string")
    raw_lines = diff_text.splitlines()
    from_file: str | None = None
    to_file: str | None = None
    hunks: list[dict[str, Any]] = []
    current_hunk: dict[str, Any] | None = None

    total_ins = 0
    total_del = 0
    total_ctx = 0

    for line in raw_lines:
        if current_hunk is None and line.startswith("--- "):
            from_file = line[4:].split("\t", 1)[0].strip()
            continue
        if current_hunk is None and line.startswith("+++ "):
            to_file = line[4:].split("\t", 1)[0].strip()
            continue
        match = _HUNK_RE.match(line)
        if match:
            current_hunk = {
                "header": line,
                "old_start": int(match.group(1)),
                "old_count": int(match.group(2)) if match.group(2) is not None else 1,
                "new_start": int(match.group(3)),
                "new_count": int(match.group(4)) if match.group(4) is not None else 1,
                "section": match.group(5) or "",
                "lines": [],
                "insertions": 0,
                "deletions": 0,
                "context": 0,
                "old_no_newline": False,
                "new_no_newline": False,
            }
            hunks.append(current_hunk)
            continue
        if current_hunk is not None:
            if line.startswith("\\ No newline at end of file"):
                if current_hunk["lines"]:
                    last_op = current_hunk["lines"][-1]["op"]
                    if last_op == "delete":
                        current_hunk["old_no_newline"] = True
                    elif last_op == "insert":
                        current_hunk["new_no_newline"] = True
                    else:
                        current_hunk["old_no_newline"] = True
                        current_hunk["new_no_newline"] = True
                continue
            if line.startswith("+"):
                current_hunk["lines"].append({"op": "insert", "text": line[1:]})
                current_hunk["insertions"] += 1
                total_ins += 1
            elif line.startswith("-"):
                current_hunk["lines"].append({"op": "delete", "text": line[1:]})
                current_hunk["deletions"] += 1
                total_del += 1
            elif line.startswith(" ") or line == "":
                current_hunk["lines"].append({"op": "context", "text": line[1:] if line.startswith(" ") else ""})
                current_hunk["context"] += 1
                total_ctx += 1
            elif line.startswith(("--- ", "+++ ", "diff --git")):
                current_hunk = None
                if line.startswith("--- "):
                    from_file = line[4:].split("\t", 1)[0].strip()
                elif line.startswith("+++ "):
                    to_file = line[4:].split("\t", 1)[0].strip()
            else:
                raise ValueError(f"Unexpected diff line inside hunk: {line!r}")

    for idx, hunk in enumerate(hunks, start=1):
        obs_old = hunk["context"] + hunk["deletions"]
        obs_new = hunk["context"] + hunk["insertions"]
        if obs_old != hunk["old_count"] or obs_new != hunk["new_count"]:
            raise ValueError(
                f"Hunk {idx} count mismatch: header -{hunk['old_count']}/+{hunk['new_count']} "
                f"vs body -{obs_old}/+{obs_new}"
            )

    return {
        "from_file": from_file,
        "to_file": to_file,
        "hunks": hunks,
        "stats": {
            "hunks": len(hunks),
            "insertions": total_ins,
            "deletions": total_del,
            "context": total_ctx,
            "changed_lines": total_ins + total_del,
        },
    }


def apply_unified_patch(
    source_text: str,
    diff_text: str,
    reverse: bool = False,
    strict_counts: bool = True,
) -> dict[str, Any]:
    """Apply or reverse a unified diff against source_text with strict context checking."""
    if not isinstance(source_text, str) or not isinstance(diff_text, str):
        raise ValueError("source_text and diff_text must be strings")
    if not diff_text.strip():
        return {"patched_text": source_text, "hunks_applied": 0, "reverse": reverse, "stats": {"insertions": 0, "deletions": 0}}

    parsed = parse_unified_diff(diff_text)
    hunks = parsed["hunks"]
    if not hunks:
        raise ValueError("No hunks found in unified diff")

    src_lines, src_ends_nl = _split_lines_keep_newline(source_text)
    out_lines: list[str] = []
    cursor = 0
    out_ends_nl = src_ends_nl

    for hunk_idx, hunk in enumerate(hunks, start=1):
        start_line = hunk["new_start"] if reverse else hunk["old_start"]
        expected_count = hunk["new_count"] if reverse else hunk["old_count"]
        target_pos = max(0, start_line - 1) if expected_count > 0 else max(0, start_line)
        if target_pos < cursor or target_pos > len(src_lines):
            raise ValueError(
                f"Hunk {hunk_idx} offset out of range: line {start_line} (source has {len(src_lines)} lines)"
            )
        out_lines.extend(src_lines[cursor:target_pos])
        cursor = target_pos

        for line_entry in hunk["lines"]:
            op = line_entry["op"]
            text = line_entry["text"]
            if reverse:
                if op == "insert":
                    op = "delete"
                elif op == "delete":
                    op = "insert"

            if op == "context":
                if cursor >= len(src_lines) or src_lines[cursor] != text:
                    actual = src_lines[cursor] if cursor < len(src_lines) else "<EOF>"
                    raise ValueError(
                        f"Hunk {hunk_idx} context mismatch at line {cursor + 1}: "
                        f"expected {text!r}, got {actual!r}"
                    )
                out_lines.append(src_lines[cursor])
                cursor += 1
            elif op == "delete":
                if cursor >= len(src_lines) or src_lines[cursor] != text:
                    actual = src_lines[cursor] if cursor < len(src_lines) else "<EOF>"
                    raise ValueError(
                        f"Hunk {hunk_idx} delete mismatch at line {cursor + 1}: "
                        f"expected {text!r}, got {actual!r}"
                    )
                cursor += 1
            elif op == "insert":
                out_lines.append(text)

        if cursor == len(src_lines):
            if reverse:
                if hunk["old_no_newline"]:
                    out_ends_nl = False
                elif hunk["new_no_newline"] and not hunk["old_no_newline"]:
                    out_ends_nl = True
            else:
                if hunk["new_no_newline"]:
                    out_ends_nl = False
                elif hunk["old_no_newline"] and not hunk["new_no_newline"]:
                    out_ends_nl = True

    if strict_counts and cursor > len(src_lines):
        raise ValueError("Patch exceeded source line count")
    out_lines.extend(src_lines[cursor:])

    if not out_lines:
        patched = ""
    else:
        patched = "\n".join(out_lines) + ("\n" if out_ends_nl else "")
    ins = parsed["stats"]["deletions"] if reverse else parsed["stats"]["insertions"]
    dels = parsed["stats"]["insertions"] if reverse else parsed["stats"]["deletions"]
    return {
        "patched_text": patched,
        "hunks_applied": len(hunks),
        "reverse": reverse,
        "stats": {"insertions": ins, "deletions": dels},
    }


def _values_equal(a: Any, b: Any) -> bool:
    if type(a) is bool or type(b) is bool:
        return type(a) is type(b) and a == b
    return a == b


def _compute_json_diff(old: Any, new: Any, path_parts: list[str], ops: list[dict[str, Any]]) -> None:
    if _values_equal(old, new):
        return
    if isinstance(old, dict) and isinstance(new, dict):
        for key in sorted(old.keys()):
            if key not in new:
                ops.append({"op": "remove", "path": _join_pointer(path_parts + [key])})
        for key in sorted(new.keys()):
            if key not in old:
                ops.append({"op": "add", "path": _join_pointer(path_parts + [key]), "value": copy.deepcopy(new[key])})
            else:
                _compute_json_diff(old[key], new[key], path_parts + [key], ops)
        return
    if isinstance(old, list) and isinstance(new, list):
        common = min(len(old), len(new))
        for idx in range(common):
            _compute_json_diff(old[idx], new[idx], path_parts + [str(idx)], ops)
        if len(new) > len(old):
            for idx in range(common, len(new)):
                ops.append({"op": "add", "path": _join_pointer(path_parts + ["-"]), "value": copy.deepcopy(new[idx])})
        elif len(old) > len(new):
            for idx in range(len(old) - 1, common - 1, -1):
                ops.append({"op": "remove", "path": _join_pointer(path_parts + [str(idx)])})
        return
    ops.append({"op": "replace", "path": _join_pointer(path_parts), "value": copy.deepcopy(new)})


def json_diff_rfc6902(old: Any, new: Any) -> dict[str, Any]:
    """Compute RFC 6902 JSON Patch operations between two JSON values."""
    ops: list[dict[str, Any]] = []
    _compute_json_diff(old, new, [], ops)
    counts: dict[str, int] = {}
    for op in ops:
        counts[op["op"]] = counts.get(op["op"], 0) + 1
    return {"equal": len(ops) == 0, "op_count": len(ops), "counts": counts, "patch": ops}


def _resolve_parent(root: Any, parts: list[str]) -> tuple[Any, str]:
    cur = root
    for seg in parts[:-1]:
        if isinstance(cur, dict):
            if seg not in cur:
                raise ValueError(f"Path segment {seg!r} does not exist")
            cur = cur[seg]
        elif isinstance(cur, list):
            if not seg.isdigit() and seg != "0":
                raise ValueError(f"Invalid array index {seg!r}")
            idx = int(seg)
            if idx < 0 or idx >= len(cur):
                raise ValueError(f"Array index {idx} out of range")
            cur = cur[idx]
        else:
            raise ValueError(f"Cannot traverse into non-container at {seg!r}")
    return cur, parts[-1]


def _get_at_pointer(root: Any, pointer: str) -> Any:
    parts = _split_pointer(pointer)
    cur = root
    for seg in parts:
        if isinstance(cur, dict):
            if seg not in cur:
                raise ValueError(f"Missing object key {seg!r} in pointer {pointer!r}")
            cur = cur[seg]
        elif isinstance(cur, list):
            if not seg.isdigit():
                raise ValueError(f"Invalid array index {seg!r} in pointer {pointer!r}")
            idx = int(seg)
            if idx < 0 or idx >= len(cur):
                raise ValueError(f"Array index {idx} out of range in pointer {pointer!r}")
            cur = cur[idx]
        else:
            raise ValueError(f"Cannot traverse into scalar at {seg!r}")
    return cur


def _apply_one_rfc6902(root: Any, entry: dict[str, Any]) -> Any:
    if not isinstance(entry, dict) or "op" not in entry or "path" not in entry:
        raise ValueError("Each RFC 6902 operation must be an object with 'op' and 'path'")
    op = entry["op"]
    path = str(entry["path"])
    parts = _split_pointer(path)

    if op == "test":
        if "value" not in entry:
            raise ValueError("'test' operation requires 'value'")
        actual = _get_at_pointer(root, path)
        if not _values_equal(actual, entry["value"]):
            raise ValueError(f"RFC 6902 test failed at {path!r}: expected {entry['value']!r}, got {actual!r}")
        return root

    if op in ("copy", "move"):
        if "from" not in entry:
            raise ValueError(f"'{op}' operation requires 'from'")
        from_ptr = str(entry["from"])
        val = copy.deepcopy(_get_at_pointer(root, from_ptr))
        if op == "move":
            if path.startswith(from_ptr + "/"):
                raise ValueError("Cannot move a value into its own child path")
            root = _apply_one_rfc6902(root, {"op": "remove", "path": from_ptr})
        return _apply_one_rfc6902(root, {"op": "add", "path": path, "value": val})

    if not parts:
        if op in ("add", "replace"):
            if "value" not in entry:
                raise ValueError(f"'{op}' operation requires 'value'")
            return copy.deepcopy(entry["value"])
        if op == "remove":
            raise ValueError("Cannot remove root document")
        raise ValueError(f"Unsupported RFC 6902 op: {op!r}")

    parent, key = _resolve_parent(root, parts)
    if op == "add":
        if "value" not in entry:
            raise ValueError("'add' operation requires 'value'")
        val = copy.deepcopy(entry["value"])
        if isinstance(parent, dict):
            parent[key] = val
        elif isinstance(parent, list):
            if key == "-":
                parent.append(val)
            elif key.isdigit():
                idx = int(key)
                if idx < 0 or idx > len(parent):
                    raise ValueError(f"Add index {idx} out of range for {path!r}")
                parent.insert(idx, val)
            else:
                raise ValueError(f"Invalid array index {key!r} for {path!r}")
        else:
            raise ValueError(f"Parent is not a container for {path!r}")
    elif op == "remove":
        if isinstance(parent, dict):
            if key not in parent:
                raise ValueError(f"Missing key {key!r} for remove at {path!r}")
            del parent[key]
        elif isinstance(parent, list) and key.isdigit():
            idx = int(key)
            if idx < 0 or idx >= len(parent):
                raise ValueError(f"Remove index {idx} out of range for {path!r}")
            del parent[idx]
        else:
            raise ValueError(f"Cannot remove {key!r} at {path!r}")
    elif op == "replace":
        if "value" not in entry:
            raise ValueError("'replace' operation requires 'value'")
        val = copy.deepcopy(entry["value"])
        if isinstance(parent, dict):
            if key not in parent:
                raise ValueError(f"Missing key {key!r} for replace at {path!r}")
            parent[key] = val
        elif isinstance(parent, list) and key.isdigit():
            idx = int(key)
            if idx < 0 or idx >= len(parent):
                raise ValueError(f"Replace index {idx} out of range for {path!r}")
            parent[idx] = val
        else:
            raise ValueError(f"Cannot replace {key!r} at {path!r}")
    else:
        raise ValueError(f"Unsupported RFC 6902 op: {op!r}")
    return root


def json_patch_rfc6902(document: Any, patch: list[dict[str, Any]], dry_run: bool = False) -> dict[str, Any]:
    """Atomically apply a list of RFC 6902 patch operations to a JSON document."""
    if not isinstance(patch, list):
        raise ValueError("patch must be a list of RFC 6902 operation objects")
    working = copy.deepcopy(document)
    for idx, entry in enumerate(patch):
        try:
            working = _apply_one_rfc6902(working, entry)
        except ValueError as exc:
            raise ValueError(f"Patch op {idx} failed: {exc}") from exc
    return {
        "applied_count": len(patch),
        "dry_run": dry_run,
        "document": copy.deepcopy(document) if dry_run else working,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "generate_unified_diff":
            res = generate_unified_diff(
                old_text=args["old_text"],
                new_text=args["new_text"],
                from_file=str(args.get("from_file", "a/file.txt")),
                to_file=str(args.get("to_file", "b/file.txt")),
                context_lines=int(args.get("context_lines", 3)),
                include_side_by_side=bool(args.get("include_side_by_side", False)),
            )
        elif tool_name == "parse_unified_diff":
            res = parse_unified_diff(diff_text=args["diff_text"])
        elif tool_name == "apply_unified_patch":
            res = apply_unified_patch(
                source_text=args["source_text"],
                diff_text=args["diff_text"],
                reverse=bool(args.get("reverse", False)),
                strict_counts=bool(args.get("strict_counts", True)),
            )
        elif tool_name == "json_diff_rfc6902":
            res = json_diff_rfc6902(old=args["old"], new=args["new"])
        elif tool_name == "json_patch_rfc6902":
            res = json_patch_rfc6902(
                document=args["document"],
                patch=args["patch"],
                dry_run=bool(args.get("dry_run", False)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Unified diff & JSON RFC 6902 patch engine")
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
