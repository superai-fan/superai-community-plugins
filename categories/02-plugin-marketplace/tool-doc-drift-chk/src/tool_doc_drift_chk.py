"""Pure-stdlib TOOL_SPEC vs README/SKILL Markdown documentation drift detector."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-tool-doc-drift-chk"

_TABLE_ROW_RE = re.compile(r"^\|\s*`([a-zA-Z0-9_-]+)`\s*\|\s*(.*?)\s*\|\s*$", re.MULTILINE)
_CLI_EXAMPLE_RE = re.compile(r"--tool\s+([a-zA-Z0-9_-]+)(?:\s+--args\s+'([^']*)')?")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_doc_tool_mentions",
        "description": "Extract Markdown tool table rows and CLI --tool invocations from documentation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "diff_spec_vs_docs",
        "description": "Compare TOOL_SPEC entries against documented tool names in Markdown tables and CLI examples.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool_spec": {"type": "array", "items": {"type": "object"}},
                "markdown": {"type": "string"},
            },
            "required": ["tool_spec", "markdown"],
        },
    },
    {
        "name": "check_example_param_drift",
        "description": "Validate JSON payloads in documented CLI --tool --args examples against inputSchema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool_spec": {"type": "array", "items": {"type": "object"}},
                "markdown": {"type": "string"},
            },
            "required": ["tool_spec", "markdown"],
        },
    },
    {
        "name": "compute_doc_sync_score",
        "description": "Compute a 0-100 documentation synchronization score and grade (A-F).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool_spec": {"type": "array", "items": {"type": "object"}},
                "markdown": {"type": "string"},
            },
            "required": ["tool_spec", "markdown"],
        },
    },
    {
        "name": "generate_tool_table_markdown",
        "description": "Render a canonical Markdown tool table straight from a plugin TOOL_SPEC list.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool_spec": {"type": "array", "items": {"type": "object"}},
                "include_required": {"type": "boolean"},
            },
            "required": ["tool_spec"],
        },
    },
]


def extract_doc_tool_mentions(markdown: str) -> dict[str, Any]:
    """Parse tool table entries and CLI examples from Markdown."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    table_rows: list[dict[str, str]] = []
    for match in _TABLE_ROW_RE.finditer(markdown):
        name = match.group(1).strip()
        desc = match.group(2).strip()
        table_rows.append({"name": name, "description": desc})

    cli_examples: list[dict[str, Any]] = []
    for match in _CLI_EXAMPLE_RE.finditer(markdown):
        name = match.group(1).strip()
        raw_args = match.group(2)
        cli_examples.append({"name": name, "raw_args": raw_args})

    return {
        "table_tool_count": len(table_rows),
        "table_tools": table_rows,
        "cli_example_count": len(cli_examples),
        "cli_examples": cli_examples,
    }


def diff_spec_vs_docs(tool_spec: list[dict[str, Any]], markdown: str) -> dict[str, Any]:
    """Compare TOOL_SPEC definitions against Markdown table and CLI mentions."""
    if not isinstance(tool_spec, list):
        raise ValueError("tool_spec must be a list of tool objects")
    mentions = extract_doc_tool_mentions(markdown)
    spec_names = [str(t["name"]).strip() for t in tool_spec if isinstance(t, dict) and t.get("name")]
    spec_set = set(spec_names)
    table_set = {row["name"] for row in mentions["table_tools"]}
    cli_set = {ex["name"] for ex in mentions["cli_examples"]}

    undocumented = sorted(spec_set - table_set)
    stale_table = sorted(table_set - spec_set)
    stale_cli = sorted(cli_set - spec_set)
    empty_desc = sorted(row["name"] for row in mentions["table_tools"] if not row["description"].strip())

    return {
        "in_sync": not undocumented and not stale_table and not stale_cli and not empty_desc,
        "spec_tool_count": len(spec_set),
        "documented_table_count": len(table_set),
        "undocumented_tools": undocumented,
        "stale_table_entries": stale_table,
        "stale_cli_examples": stale_cli,
        "empty_descriptions": empty_desc,
    }


def check_example_param_drift(tool_spec: list[dict[str, Any]], markdown: str) -> dict[str, Any]:
    """Validate JSON args in documented --tool --args examples against inputSchema."""
    if not isinstance(tool_spec, list):
        raise ValueError("tool_spec must be a list of tool objects")
    by_name = {
        str(t["name"]).strip(): t
        for t in tool_spec
        if isinstance(t, dict) and t.get("name")
    }
    mentions = extract_doc_tool_mentions(markdown)
    issues: list[dict[str, str]] = []
    checked = 0

    for ex in mentions["cli_examples"]:
        tname = ex["name"]
        raw_args = ex["raw_args"]
        if tname not in by_name:
            issues.append({"tool": tname, "kind": "unknown_tool", "detail": f"CLI example references unknown tool '{tname}'"})
            continue
        if raw_args is None:
            continue
        checked += 1
        try:
            payload = json.loads(raw_args)
        except json.JSONDecodeError as exc:
            issues.append({"tool": tname, "kind": "invalid_json", "detail": f"Malformed JSON args: {exc.msg}"})
            continue
        if not isinstance(payload, dict):
            issues.append({"tool": tname, "kind": "non_object_args", "detail": "CLI --args payload must be a JSON object"})
            continue

        schema = by_name[tname].get("inputSchema") or {}
        required = list(schema.get("required") or [])
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        for req_key in required:
            if req_key not in payload:
                issues.append({
                    "tool": tname,
                    "kind": "missing_required_param",
                    "detail": f"Example omits required param '{req_key}'",
                })
        if props:
            for key in payload:
                if key not in props:
                    issues.append({
                        "tool": tname,
                        "kind": "unknown_param",
                        "detail": f"Example passes undocumented param '{key}'",
                    })

    return {
        "valid": len(issues) == 0,
        "examples_checked": checked,
        "issue_count": len(issues),
        "issues": issues,
    }


def compute_doc_sync_score(tool_spec: list[dict[str, Any]], markdown: str) -> dict[str, Any]:
    """Compute weighted 0-100 documentation sync score and grade."""
    diff = diff_spec_vs_docs(tool_spec, markdown)
    params = check_example_param_drift(tool_spec, markdown)

    total = max(1, diff["spec_tool_count"])
    covered = total - len(diff["undocumented_tools"])
    coverage_pts = round((covered / total) * 50.0)
    clean_table_pts = max(0, 20 - len(diff["stale_table_entries"]) * 10 - len(diff["empty_descriptions"]) * 5)
    clean_cli_pts = max(0, 30 - params["issue_count"] * 10)
    score = max(0, min(100, coverage_pts + clean_table_pts + clean_cli_pts))

    if score >= 90:
        grade = "A"
    elif score >= 80:
        grade = "B"
    elif score >= 70:
        grade = "C"
    elif score >= 60:
        grade = "D"
    else:
        grade = "F"

    return {
        "score": score,
        "grade": grade,
        "in_sync": diff["in_sync"] and params["valid"],
        "breakdown": {
            "coverage": coverage_pts,
            "table_cleanliness": clean_table_pts,
            "cli_examples": clean_cli_pts,
        },
        "diff": diff,
        "param_drift": params,
    }


def generate_tool_table_markdown(
    tool_spec: list[dict[str, Any]],
    include_required: bool = True,
) -> dict[str, Any]:
    """Render a canonical Markdown tool table from TOOL_SPEC."""
    if not isinstance(tool_spec, list):
        raise ValueError("tool_spec must be a list of tool objects")
    if include_required:
        lines = ["| Tool | Required Args | Description |", "| --- | --- | --- |"]
    else:
        lines = ["| Tool | Description |", "| --- | --- |"]

    count = 0
    for entry in tool_spec:
        if not isinstance(entry, dict) or not entry.get("name"):
            continue
        count += 1
        name = str(entry["name"]).strip()
        desc = str(entry.get("description", "")).strip().replace("|", "\\|")
        if include_required:
            req = list((entry.get("inputSchema") or {}).get("required") or [])
            req_txt = ", ".join(f"`{r}`" for r in req) if req else "-"
            lines.append(f"| `{name}` | {req_txt} | {desc} |")
        else:
            lines.append(f"| `{name}` | {desc} |")

    return {"tool_count": count, "markdown": "\n".join(lines)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_doc_tool_mentions":
            res = extract_doc_tool_mentions(args["markdown"])
        elif tool_name == "diff_spec_vs_docs":
            res = diff_spec_vs_docs(args["tool_spec"], args["markdown"])
        elif tool_name == "check_example_param_drift":
            res = check_example_param_drift(args["tool_spec"], args["markdown"])
        elif tool_name == "compute_doc_sync_score":
            res = compute_doc_sync_score(args["tool_spec"], args["markdown"])
        elif tool_name == "generate_tool_table_markdown":
            res = generate_tool_table_markdown(
                args["tool_spec"],
                include_required=bool(args.get("include_required", True)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="TOOL_SPEC vs Markdown doc drift detector")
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
