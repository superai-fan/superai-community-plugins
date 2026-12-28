"""Markdown inline vs reference-style link converter and auditor."""

from __future__ import annotations

import argparse
from collections import OrderedDict, defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-link-ref-norm"

_FENCE_PAT = r"^\s*(```+|~~~+)"
_INLINE_CODE_PAT = r"(`+[^`]*`+)"
_INLINE_LINK_PAT = r"(?<!!)\[([^\[\]]+)\]\(([^)\s]+)(?:\s+\"([^\"]*)\")?\)"
_REF_DEF_PAT = r"^\[([^\[\]]+)\]:[ \t]+(\S+)(?:[ \t]+\"([^\"]*)\")?[ \t]*$"
_REF_USE_PAT = r"(?<!!)\[([^\[\]]+)\]\[([^\[\]]*)\]"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inline_to_reference",
        "description": "Convert inline Markdown links into deduplicated bottom reference definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "label_prefix": {"type": "string"},
                "sort_defs": {"type": "boolean"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "reference_to_inline",
        "description": "Expand Markdown reference-style links into inline [text](url) syntax.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "audit_reference_links",
        "description": "Audit undefined labels, unused definitions, duplicate labels, and duplicate URLs.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "list_link_inventory",
        "description": "List all unique inline and reference links found in a Markdown document.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
]


def _toggle_fence(line: str, state: tuple[bool, str, int]) -> tuple[bool, tuple[bool, str, int]]:
    in_fence, ch, flen = state
    m = re.match(_FENCE_PAT, line)
    if not m:
        return False, state
    mk = m.group(1)
    if not in_fence:
        return True, (True, mk[0], len(mk))
    if mk[0] == ch and len(mk) >= flen:
        return True, (False, "", 0)
    return False, state


def _map_outside_code(line: str, fn: Any) -> str:
    parts = re.split(_INLINE_CODE_PAT, line)
    for idx in range(0, len(parts), 2):
        parts[idx] = fn(parts[idx])
    return "".join(parts)


def inline_to_reference(
    markdown: str,
    label_prefix: str = "ref-",
    sort_defs: bool = False,
) -> dict[str, Any]:
    """Rewrite inline links into deduplicated bottom reference definitions."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    url_to_label: OrderedDict[tuple[str, str], str] = OrderedDict()
    existing_defs: OrderedDict[str, tuple[str, str]] = OrderedDict()
    body_lines: list[str] = []
    state = (False, "", 0)
    converted = 0

    for line in lines:
        toggled, state = _toggle_fence(line, state)
        if toggled or state[0]:
            body_lines.append(line)
            continue
        dm = re.match(_REF_DEF_PAT, line)
        if dm:
            lbl = dm.group(1).strip().lower()
            url = dm.group(2).strip()
            title = dm.group(3) or ""
            existing_defs[lbl] = (url, title)
            url_to_label.setdefault((url, title), lbl)
            continue

        def _rewrite(seg: str) -> str:
            nonlocal converted

            def _repl(m: re.Match[str]) -> str:
                nonlocal converted
                text, url, title = m.group(1), m.group(2).strip(), m.group(3) or ""
                key = (url, title)
                if key not in url_to_label:
                    idx = len(url_to_label) + 1
                    lbl = f"{label_prefix}{idx}"
                    while lbl.lower() in existing_defs:
                        idx += 1
                        lbl = f"{label_prefix}{idx}"
                    url_to_label[key] = lbl
                    existing_defs[lbl.lower()] = key
                lbl_out = url_to_label[key]
                converted += 1
                return f"[{text}][{lbl_out}]"

            return re.sub(_INLINE_LINK_PAT, _repl, seg)

        body_lines.append(_map_outside_code(line, _rewrite))

    while body_lines and not body_lines[-1].strip():
        body_lines.pop()

    def_items = list(existing_defs.items())
    if sort_defs:
        def_items.sort(key=lambda kv: kv[0])
    def_lines = [
        f'[{lbl}]: {url} "{title}"' if title else f"[{lbl}]: {url}"
        for lbl, (url, title) in def_items
    ]
    if def_lines:
        body_lines.append("")
        body_lines.extend(def_lines)

    trailing = "\n" if markdown.endswith("\n") else ""
    return {
        "converted_count": converted,
        "definition_count": len(def_lines),
        "deduplicated_urls": len(url_to_label),
        "markdown": "\n".join(body_lines) + trailing,
    }


def reference_to_inline(markdown: str) -> dict[str, Any]:
    """Expand reference-style links into inline [text](url) syntax."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    defs: dict[str, tuple[str, str]] = {}
    def_idxs: set[int] = set()
    state = (False, "", 0)

    for i, line in enumerate(lines):
        toggled, state = _toggle_fence(line, state)
        if toggled or state[0]:
            continue
        dm = re.match(_REF_DEF_PAT, line)
        if dm:
            defs[dm.group(1).strip().lower()] = (dm.group(2).strip(), dm.group(3) or "")
            def_idxs.add(i)

    expanded = 0
    unresolved: list[str] = []
    used_defs: set[str] = set()
    out_lines: list[str] = []
    state = (False, "", 0)

    for i, line in enumerate(lines):
        if i in def_idxs:
            continue
        toggled, state = _toggle_fence(line, state)
        if toggled or state[0]:
            out_lines.append(line)
            continue

        def _expand(seg: str) -> str:
            nonlocal expanded

            def _repl(m: re.Match[str]) -> str:
                nonlocal expanded
                text = m.group(1)
                lbl = (m.group(2) or text).strip().lower()
                if lbl not in defs:
                    unresolved.append(lbl)
                    return m.group(0)
                url, title = defs[lbl]
                used_defs.add(lbl)
                expanded += 1
                return f'[{text}]({url} "{title}")' if title else f"[{text}]({url})"

            return re.sub(_REF_USE_PAT, _repl, seg)

        out_lines.append(_map_outside_code(line, _expand))

    # Keep any unresolved/unused definitions? No, keep unused ones so data is not silently lost.
    unused_labels = sorted(set(defs) - used_defs)
    while out_lines and not out_lines[-1].strip():
        out_lines.pop()
    if unused_labels:
        out_lines.append("")
        for lbl in unused_labels:
            url, title = defs[lbl]
            out_lines.append(f'[{lbl}]: {url} "{title}"' if title else f"[{lbl}]: {url}")

    trailing = "\n" if markdown.endswith("\n") else ""
    return {
        "expanded_count": expanded,
        "unresolved_labels": sorted(set(unresolved)),
        "preserved_unused_defs": unused_labels,
        "markdown": "\n".join(out_lines) + trailing,
    }


def audit_reference_links(markdown: str) -> dict[str, Any]:
    """Audit reference link labels for missing targets, unused defs, and duplicates."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    defs: dict[str, str] = {}
    dup_labels: list[str] = []
    url_labels: dict[str, list[str]] = defaultdict(list)
    used_labels: set[str] = set()
    state = (False, "", 0)

    for line in lines:
        toggled, state = _toggle_fence(line, state)
        if toggled or state[0]:
            continue
        dm = re.match(_REF_DEF_PAT, line)
        if dm:
            lbl = dm.group(1).strip().lower()
            url = dm.group(2).strip()
            if lbl in defs:
                dup_labels.append(lbl)
            defs[lbl] = url
            url_labels[url].append(lbl)
            continue

        def _scan(seg: str) -> str:
            for m in re.finditer(_REF_USE_PAT, seg):
                lbl = (m.group(2) or m.group(1)).strip().lower()
                used_labels.add(lbl)
            return seg

        _map_outside_code(line, _scan)

    undefined = sorted(used_labels - set(defs))
    unused = sorted(set(defs) - used_labels)
    dup_urls = [{"url": u, "labels": sorted(set(ls))} for u, ls in sorted(url_labels.items()) if len(set(ls)) > 1]

    issues: list[dict[str, str]] = []
    for u in undefined:
        issues.append({"severity": "error", "code": "undefined_ref", "message": f"Undefined reference label: [{u}]"})
    for d in sorted(set(dup_labels)):
        issues.append({"severity": "error", "code": "duplicate_label", "message": f"Duplicate reference definition: [{d}]"})
    for u in unused:
        issues.append({"severity": "warning", "code": "unused_def", "message": f"Unused reference definition: [{u}]"})
    for du in dup_urls:
        issues.append({"severity": "warning", "code": "duplicate_url", "message": f"URL '{du['url']}' defined under multiple labels: {', '.join(du['labels'])}"})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "definition_count": len(defs),
        "used_count": len(used_labels),
        "undefined_labels": undefined,
        "unused_defs": unused,
        "duplicate_labels": sorted(set(dup_labels)),
        "duplicate_urls": dup_urls,
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def list_link_inventory(markdown: str) -> dict[str, Any]:
    """Return all unique inline and reference links in document order."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    inline_urls: list[str] = []
    ref_defs: list[dict[str, str]] = []
    state = (False, "", 0)

    for line in markdown.splitlines():
        toggled, state = _toggle_fence(line, state)
        if toggled or state[0]:
            continue
        dm = re.match(_REF_DEF_PAT, line)
        if dm:
            ref_defs.append({"label": dm.group(1).strip(), "url": dm.group(2).strip()})
            continue

        def _collect(seg: str) -> str:
            for m in re.finditer(_INLINE_LINK_PAT, seg):
                inline_urls.append(m.group(2).strip())
            return seg

        _map_outside_code(line, _collect)

    unique = sorted(set(inline_urls) | {d["url"] for d in ref_defs})
    return {
        "inline_count": len(inline_urls),
        "reference_def_count": len(ref_defs),
        "unique_url_count": len(unique),
        "unique_urls": unique,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "inline_to_reference":
        return inline_to_reference(
            args.get("markdown", ""),
            label_prefix=str(args.get("label_prefix", "ref-")),
            sort_defs=bool(args.get("sort_defs", False)),
        )
    if name == "reference_to_inline":
        return reference_to_inline(args.get("markdown", ""))
    if name == "audit_reference_links":
        return audit_reference_links(args.get("markdown", ""))
    if name == "list_link_inventory":
        return list_link_inventory(args.get("markdown", ""))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Markdown link ref tidier CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
