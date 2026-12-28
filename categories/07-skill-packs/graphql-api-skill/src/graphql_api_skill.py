"""Pure-stdlib GraphQL SDL schema design-review and query-risk toolkit."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-graphql-api-skill"

_BLOCK_RE = re.compile(r"\b(type|input|interface|enum)\s+([A-Za-z_][A-Za-z0-9_]*)[^{]*\{([^}]*)\}", re.DOTALL)
_FIELD_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?:\([^)]*\))?\s*:\s*([\[\]A-Za-z0-9_!]+)(.*)$")
_ENUM_VAL_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\b(.*)$")
_DEPRECATED_RE = re.compile(r"@deprecated(?:\s*\(\s*reason\s*:\s*\"([^\"]*)\"\s*\))?")
_PASCAL_RE = re.compile(r"^[A-Z][A-Za-z0-9]*$")
_CAMEL_RE = re.compile(r"^[a-z][A-Za-z0-9]*$")
_SCREAMING_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
_ALIAS_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\s*:\s*[A-Za-z_][A-Za-z0-9_]*")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_schema",
        "description": "Audit GraphQL SDL for naming, Relay pagination, mutations, and deprecation hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sdl": {"type": "string"},
            },
            "required": ["sdl"],
        },
    },
    {
        "name": "analyze_query_risk",
        "description": "Analyze GraphQL query nesting depth, alias count, and complexity score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "max_depth": {"type": "integer"},
                "max_complexity": {"type": "integer"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "audit_nullability_and_enums",
        "description": "Inspect GraphQL SDL enums and non-null field defaults.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sdl": {"type": "string"},
            },
            "required": ["sdl"],
        },
    },
    {
        "name": "diff_schema_evolution",
        "description": "Compare old vs new GraphQL SDL for breaking vs non-breaking changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_sdl": {"type": "string"},
                "new_sdl": {"type": "string"},
            },
            "required": ["old_sdl", "new_sdl"],
        },
    },
    {
        "name": "render_review_report",
        "description": "Render a clean Markdown GraphQL design-review report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "sdl": {"type": "string"},
                "sample_query": {"type": "string"},
            },
            "required": ["sdl"],
        },
    },
]


_INLINE_FIELD_RE = re.compile(
    r"([A-Za-z_][A-Za-z0-9_]*)\s*(?:\([^)]*\))?\s*:\s*([\[\]A-Za-z0-9_!]+)(\s*@deprecated(?:\s*\(\s*reason\s*:\s*\"[^\"]*\"\s*\))?)?"
)


def _parse_sdl(sdl: str) -> dict[str, dict[str, Any]]:
    cleaned = re.sub(r"#[^\n]*", "", sdl)
    defs: dict[str, dict[str, Any]] = {}
    for match in _BLOCK_RE.finditer(cleaned):
        kind, name, body = match.group(1), match.group(2), match.group(3)
        fields: dict[str, dict[str, Any]] = {}
        enum_values: list[dict[str, Any]] = []
        if kind == "enum":
            for raw_line in body.splitlines():
                line = raw_line.strip()
                if not line or line.startswith('"""'):
                    continue
                if "@deprecated" in line:
                    em = _ENUM_VAL_RE.match(line)
                    if em:
                        enum_values.append({"name": em.group(1), "rest": em.group(2).strip()})
                else:
                    for tok in re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", line):
                        enum_values.append({"name": tok, "rest": ""})
        else:
            for fm in _INLINE_FIELD_RE.finditer(body):
                fields[fm.group(1)] = {"type": fm.group(2).strip(), "rest": (fm.group(3) or "").strip()}
        defs[name] = {"kind": kind, "name": name, "fields": fields, "enum_values": enum_values}
    return defs


def audit_schema(sdl: str) -> dict[str, Any]:
    """Audit GraphQL SDL naming, pagination, mutation payloads, and deprecations."""
    if not isinstance(sdl, str) or not sdl.strip():
        raise ValueError("sdl must be a non-empty string")
    defs = _parse_sdl(sdl)
    findings: list[dict[str, str]] = []

    for name, info in defs.items():
        if not _PASCAL_RE.match(name):
            findings.append({"target": name, "rule": "type_not_pascal_case", "severity": "warning", "detail": f"Type '{name}' should use PascalCase."})
        for fname, fmeta in info["fields"].items():
            if not _CAMEL_RE.match(fname):
                findings.append({"target": f"{name}.{fname}", "rule": "field_not_camel_case", "severity": "warning", "detail": f"Field '{fname}' should use camelCase."})
            ftype = fmeta["type"]
            if info["kind"] == "type" and name == "Query" and ftype.startswith("["):
                findings.append({"target": f"{name}.{fname}", "rule": "unbounded_list_use_relay_connection", "severity": "warning", "detail": f"Root list '{fname}: {ftype}' should prefer a Relay Connection type."})
            if info["kind"] == "type" and name == "Mutation" and ftype.rstrip("!") in ("Boolean", "String", "ID", "Int"):
                findings.append({"target": f"{name}.{fname}", "rule": "scalar_mutation_return", "severity": "warning", "detail": f"Mutation '{fname}' should return a dedicated Payload object."})
            dep = _DEPRECATED_RE.search(fmeta["rest"])
            if dep and not (dep.group(1) or "").strip():
                findings.append({"target": f"{name}.{fname}", "rule": "deprecated_missing_reason", "severity": "error", "detail": "Always supply a descriptive reason for @deprecated."})

    errors = sum(1 for f in findings if f["severity"] == "error")
    warnings = sum(1 for f in findings if f["severity"] == "warning")
    score = max(0, 100 - errors * 15 - warnings * 8)
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {
        "type_count": len(defs),
        "score": score,
        "grade": grade,
        "error_count": errors,
        "warning_count": warnings,
        "findings": findings,
    }


def analyze_query_risk(query: str, max_depth: int = 5, max_complexity: int = 50) -> dict[str, Any]:
    """Analyze GraphQL query nesting depth, alias amplification, and complexity."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    cleaned = re.sub(r"#[^\n]*", "", query)
    depth = 0
    peak_depth = 0
    complexity = 0
    for ch in cleaned:
        if ch == "{":
            depth += 1
            peak_depth = max(peak_depth, depth)
        elif ch == "}":
            depth = max(0, depth - 1)
    fields = re.findall(r"\b[a-zA-Z_][a-zA-Z0-9_]*\b", re.sub(r"\([^)]*\)", "", cleaned))
    reserved = {"query", "mutation", "subscription", "fragment", "on", "true", "false", "null"}
    field_tokens = [f for f in fields if f not in reserved]
    aliases = len(_ALIAS_RE.findall(cleaned))
    complexity = len(field_tokens) + peak_depth * 3 + aliases * 4

    issues: list[str] = []
    if depth != 0:
        issues.append("unbalanced_braces")
    if peak_depth > int(max_depth):
        issues.append(f"depth_exceeds_limit:{peak_depth}>{max_depth}")
    if complexity > int(max_complexity):
        issues.append(f"complexity_exceeds_limit:{complexity}>{max_complexity}")
    if aliases >= 5:
        issues.append(f"high_alias_count:{aliases}")

    risk = "high" if len(issues) >= 2 or peak_depth > int(max_depth) + 2 else ("medium" if issues else "low")
    return {
        "max_depth_seen": peak_depth,
        "field_count": len(field_tokens),
        "alias_count": aliases,
        "complexity_score": complexity,
        "risk_level": risk,
        "allowed": len(issues) == 0,
        "issues": issues,
    }


def audit_nullability_and_enums(sdl: str) -> dict[str, Any]:
    """Audit enum conventions and non-null field defaults."""
    if not isinstance(sdl, str) or not sdl.strip():
        raise ValueError("sdl must be a non-empty string")
    defs = _parse_sdl(sdl)
    issues: list[dict[str, str]] = []
    non_null_fields = 0
    total_fields = 0

    for name, info in defs.items():
        if info["kind"] == "enum":
            for ev in info["enum_values"]:
                if not _SCREAMING_RE.match(ev["name"]):
                    issues.append({"target": f"{name}.{ev['name']}", "rule": "enum_value_not_screaming_snake", "severity": "warning"})
                dep = _DEPRECATED_RE.search(ev["rest"])
                if dep and not (dep.group(1) or "").strip():
                    issues.append({"target": f"{name}.{ev['name']}", "rule": "enum_deprecated_missing_reason", "severity": "error"})
        elif info["kind"] == "type":
            for fname, fmeta in info["fields"].items():
                total_fields += 1
                ftype = fmeta["type"]
                if ftype.endswith("!"):
                    non_null_fields += 1
                if ftype.startswith("[") and ftype.endswith("!]!"):
                    issues.append({"target": f"{name}.{fname}", "rule": "strict_non_null_list_elements", "severity": "info"})

    ratio = round((non_null_fields / total_fields) * 100.0, 1) if total_fields > 0 else 0.0
    return {
        "total_output_fields": total_fields,
        "non_null_ratio_pct": ratio,
        "high_non_null_warning": ratio > 85.0 and total_fields >= 4,
        "issues": issues,
    }


def diff_schema_evolution(old_sdl: str, new_sdl: str) -> dict[str, Any]:
    """Compare old vs new GraphQL SDL to flag breaking changes."""
    old_defs = _parse_sdl(old_sdl)
    new_defs = _parse_sdl(new_sdl)
    breaking: list[dict[str, str]] = []
    non_breaking: list[dict[str, str]] = []

    for tname, old_t in sorted(old_defs.items()):
        if tname not in new_defs:
            breaking.append({"target": tname, "change": "removed_type"})
            continue
        new_t = new_defs[tname]
        if old_t["kind"] == "enum":
            old_vals = {e["name"] for e in old_t["enum_values"]}
            new_vals = {e["name"] for e in new_t["enum_values"]}
            for rem in sorted(old_vals - new_vals):
                breaking.append({"target": f"{tname}.{rem}", "change": "removed_enum_value"})
            for add in sorted(new_vals - old_vals):
                non_breaking.append({"target": f"{tname}.{add}", "change": "added_enum_value"})
        else:
            for fname, old_f in sorted(old_t["fields"].items()):
                if fname not in new_t["fields"]:
                    breaking.append({"target": f"{tname}.{fname}", "change": "removed_field"})
                elif new_t["fields"][fname]["type"] != old_f["type"]:
                    breaking.append({"target": f"{tname}.{fname}", "change": "field_type_changed"})
            for fname in sorted(set(new_t["fields"]) - set(old_t["fields"])):
                non_breaking.append({"target": f"{tname}.{fname}", "change": "added_field"})

    for tname in sorted(set(new_defs) - set(old_defs)):
        non_breaking.append({"target": tname, "change": "added_type"})

    return {
        "breaking": len(breaking) > 0,
        "breaking_changes": breaking,
        "non_breaking_changes": non_breaking,
    }


def render_review_report(sdl: str, title: str = "GraphQL Schema Review", sample_query: str = "") -> dict[str, Any]:
    """Render a clean Markdown GraphQL design-review report."""
    sch = audit_schema(sdl)
    ne = audit_nullability_and_enums(sdl)
    qr = analyze_query_risk(sample_query) if sample_query.strip() else None

    lines = [
        f"# {title.strip() or 'GraphQL Schema Review'}",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Types Parsed | {sch['type_count']} |",
        f"| Schema Score | **{sch['score']}/100 (Grade {sch['grade']})** |",
        f"| Non-Null Ratio | {ne['non_null_ratio_pct']}% |",
    ]
    if qr:
        lines.append(f"| Sample Query Risk | `{qr['risk_level']}` (depth {qr['max_depth_seen']}, complexity {qr['complexity_score']}) |")

    lines.extend(["", "## Findings"])
    all_f = sch["findings"] + ne["issues"]
    if all_f:
        for f in all_f:
            lines.append(f"- **[{f['severity'].upper()}]** `{f['rule']}` on `{f['target']}`")
    else:
        lines.append("- No GraphQL design issues found.")

    return {
        "markdown": "\n".join(lines) + "\n",
        "schema_audit": sch,
        "nullability_enums": ne,
        "query_risk": qr,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_schema":
            result = audit_schema(payload["sdl"])
        elif name == "analyze_query_risk":
            result = analyze_query_risk(payload["query"], int(payload.get("max_depth", 5)), int(payload.get("max_complexity", 50)))
        elif name == "audit_nullability_and_enums":
            result = audit_nullability_and_enums(payload["sdl"])
        elif name == "diff_schema_evolution":
            result = diff_schema_evolution(payload["old_sdl"], payload["new_sdl"])
        elif name == "render_review_report":
            result = render_review_report(payload["sdl"], str(payload.get("title", "GraphQL Schema Review")), str(payload.get("sample_query", "")))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="GraphQL schema design-review skill")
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
