"""Anchored Markdown code-excerpt drift checker and auto-synchronizer."""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-code-excerpt"

_ANCHOR_PAT = r"<!--\s*excerpt\s*:\s*([^#\s>]+)(?:#([^\s>]+))?\s*-->"
_LINE_RANGE_PAT = r"^L(\d+)(?:-L?(\d+))?$"
_FENCE_OPEN_PAT = r"^(\s*)(```+|~~~+)([A-Za-z0-9_+-]*)[ \t]*$"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_code_excerpts",
        "description": "Extract <!-- excerpt: source#L1-L5 --> anchored fenced code blocks from Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "verify_code_excerpts",
        "description": "Compare Markdown code excerpts against canonical source strings and emit unified diffs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "sources": {"type": "object"},
            },
            "required": ["markdown", "sources"],
        },
    },
    {
        "name": "sync_code_excerpts",
        "description": "Rewrite drifted Markdown code excerpts using canonical source slices.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "sources": {"type": "object"},
            },
            "required": ["markdown", "sources"],
        },
    },
    {
        "name": "render_excerpt_report",
        "description": "Render a Markdown report summarizing excerpt sync status and unified diffs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "sources": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["markdown", "sources"],
        },
    },
]


def _slice_source(source_text: str, spec: str) -> tuple[str | None, str | None]:
    lines = source_text.splitlines()
    if not spec:
        return "\n".join(lines), None
    rm = re.match(_LINE_RANGE_PAT, spec)
    if rm:
        start = int(rm.group(1))
        end = int(rm.group(2)) if rm.group(2) else start
        if start < 1 or end < start or end > len(lines):
            return None, f"Line range {spec} out of bounds (1..{len(lines)})"
        return "\n".join(lines[start - 1 : end]), None
    # Named region markers: "# region <name>" ... "# endregion" or "// region <name>"
    start_idx: int | None = None
    for idx, ln in enumerate(lines):
        if start_idx is None:
            if re.search(rf"\bregion\s+{re.escape(spec)}\b", ln):
                start_idx = idx + 1
        elif re.search(r"\bendregion\b", ln):
            return "\n".join(lines[start_idx:idx]), None
    return None, f"Named region '{spec}' not found"


def _scan_excerpts(markdown: str) -> tuple[list[str], list[dict[str, Any]]]:
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    excerpts: list[dict[str, Any]] = []
    i = 0
    while i < len(lines):
        am = re.search(_ANCHOR_PAT, lines[i], flags=re.IGNORECASE)
        if not am:
            i += 1
            continue
        source_id = am.group(1).strip()
        anchor_spec = (am.group(2) or "").strip()
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j < len(lines):
            fm = re.match(_FENCE_OPEN_PAT, lines[j])
            if fm:
                fence_tok = fm.group(2)
                lang = fm.group(3)
                k = j + 1
                while k < len(lines):
                    if lines[k].strip().startswith(fence_tok[0] * len(fence_tok)) and lines[k].strip() == fence_tok[0] * len(lines[k].strip()):
                        break
                    k += 1
                if k < len(lines):
                    excerpts.append(
                        {
                            "comment_line": i + 1,
                            "fence_start_idx": j,
                            "fence_end_idx": k,
                            "fence_token": fence_tok,
                            "lang": lang or "text",
                            "source": source_id,
                            "anchor": anchor_spec,
                            "code": "\n".join(lines[j + 1 : k]),
                        }
                    )
                    i = k + 1
                    continue
        i += 1
    return lines, excerpts


def extract_code_excerpts(markdown: str) -> dict[str, Any]:
    """Extract anchored code excerpts from Markdown."""
    _, excerpts = _scan_excerpts(markdown)
    public = [
        {
            "line": e["comment_line"],
            "source": e["source"],
            "anchor": e["anchor"],
            "lang": e["lang"],
            "line_count": len(e["code"].splitlines()) if e["code"] else 0,
        }
        for e in excerpts
    ]
    return {"excerpt_count": len(public), "excerpts": public}


def verify_code_excerpts(markdown: str, sources: dict[str, str]) -> dict[str, Any]:
    """Compare Markdown excerpts against canonical source strings."""
    if not isinstance(sources, dict):
        raise ValueError("sources must be a dict")
    _, excerpts = _scan_excerpts(markdown)
    results: list[dict[str, Any]] = []
    drifted = 0
    missing = 0

    for e in excerpts:
        src_key = e["source"]
        anchor = e["anchor"]
        label = f"{src_key}#{anchor}" if anchor else src_key
        if src_key not in sources:
            missing += 1
            results.append({"line": e["comment_line"], "ref": label, "status": "missing_source", "diff": ""})
            continue
        expected, err = _slice_source(str(sources[src_key]), anchor)
        if err is not None or expected is None:
            missing += 1
            results.append({"line": e["comment_line"], "ref": label, "status": "invalid_anchor", "message": err or "error", "diff": ""})
            continue
        if e["code"].strip("\n") == expected.strip("\n"):
            results.append({"line": e["comment_line"], "ref": label, "status": "in_sync", "diff": ""})
        else:
            drifted += 1
            udiff = "\n".join(
                difflib.unified_diff(
                    e["code"].splitlines(),
                    expected.splitlines(),
                    fromfile=f"doc:{label}",
                    tofile=f"src:{label}",
                    lineterm="",
                )
            )
            results.append({"line": e["comment_line"], "ref": label, "status": "drifted", "diff": udiff})

    return {
        "in_sync": drifted == 0 and missing == 0,
        "excerpt_count": len(excerpts),
        "drifted_count": drifted,
        "missing_count": missing,
        "results": results,
    }


def sync_code_excerpts(markdown: str, sources: dict[str, str]) -> dict[str, Any]:
    """Replace drifted Markdown code excerpts with canonical source slices."""
    if not isinstance(sources, dict):
        raise ValueError("sources must be a dict")
    lines, excerpts = _scan_excerpts(markdown)
    updated = 0
    skipped = 0
    out_lines: list[str] = []
    cursor = 0

    for e in excerpts:
        src_key = e["source"]
        if src_key not in sources:
            skipped += 1
            continue
        expected, err = _slice_source(str(sources[src_key]), e["anchor"])
        if err is not None or expected is None:
            skipped += 1
            continue
        if e["code"].strip("\n") == expected.strip("\n"):
            continue
        out_lines.extend(lines[cursor : e["fence_start_idx"] + 1])
        out_lines.extend(expected.splitlines())
        cursor = e["fence_end_idx"]
        updated += 1

    out_lines.extend(lines[cursor:])
    trailing = "\n" if markdown.endswith("\n") else ""
    return {
        "updated_count": updated,
        "skipped_count": skipped,
        "markdown": "\n".join(out_lines) + trailing,
    }


def render_excerpt_report(
    markdown: str,
    sources: dict[str, str],
    title: str = "Code Excerpt Sync Report",
) -> dict[str, Any]:
    """Format excerpt verification results and diffs as Markdown."""
    res = verify_code_excerpts(markdown, sources)
    verdict = "IN SYNC" if res["in_sync"] else "DRIFT DETECTED"
    lines = [
        f"# {title}",
        "",
        f"- **Status:** {verdict} | **Excerpts:** {res['excerpt_count']} | **Drifted:** {res['drifted_count']} | **Missing:** {res['missing_count']}",
    ]
    for item in res["results"]:
        lines.append(f"\n- Line {item['line']} `{item['ref']}`: **{item['status']}**")
        if item.get("diff"):
            lines.extend(["", "```diff", item["diff"], "```"])
    return {"in_sync": res["in_sync"], "markdown": "\n".join(lines) + "\n"}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "extract_code_excerpts":
        return extract_code_excerpts(args.get("markdown", ""))
    if name == "verify_code_excerpts":
        return verify_code_excerpts(args.get("markdown", ""), args.get("sources", {}))
    if name == "sync_code_excerpts":
        return sync_code_excerpts(args.get("markdown", ""), args.get("sources", {}))
    if name == "render_excerpt_report":
        return render_excerpt_report(
            args.get("markdown", ""),
            args.get("sources", {}),
            title=str(args.get("title", "Code Excerpt Sync Report")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Markdown code excerpt sync CLI")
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
