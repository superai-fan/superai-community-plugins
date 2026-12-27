"""OpenAPI / JSON Schema field-naming style, boolean-prefix, and pluralization linter."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-api-field-naming"

_STYLES = ("snake_case", "camelCase", "kebab-case")
_BOOL_PREFIXES = ("is", "has", "can", "should", "allow", "enable", "enabled", "active", "deleted", "archived")
_AMBIGUOUS_SHORTHANDS = frozenset({"dt", "ts", "val", "tmp", "cnt", "num", "str", "obj", "arr", "flg", "cd", "nm"})
_UNCOUNTABLE_PLURALS = frozenset({"data", "metadata", "info", "media", "feedback", "status", "series", "news", "staff"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_schema_naming",
        "description": "Audit JSON Schema or OpenAPI component schemas for case style, bool prefixes, and array plurals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "style": {"type": "string", "enum": list(_STYLES)},
                "check_bool_prefix": {"type": "boolean"},
                "check_array_plural": {"type": "boolean"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "detect_dominant_case",
        "description": "Compute field-name casing distribution and report the dominant convention.",
        "inputSchema": {
            "type": "object",
            "properties": {"schema": {"type": "object"}},
            "required": ["schema"],
        },
    },
    {
        "name": "convert_field_names",
        "description": "Convert a list of field names to snake_case, camelCase, or kebab-case.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "names": {"type": "array", "items": {"type": "string"}},
                "target_style": {"type": "string", "enum": list(_STYLES)},
            },
            "required": ["names", "target_style"],
        },
    },
    {
        "name": "render_naming_report_markdown",
        "description": "Render a Markdown field-naming audit report with rename suggestions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "style": {"type": "string", "enum": list(_STYLES)},
                "title": {"type": "string"},
            },
            "required": ["schema"],
        },
    },
]


def _classify_case(name: str) -> str:
    if re.match(r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$", name):
        return "snake_case"
    if re.match(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)+$", name):
        return "kebab-case"
    if re.match(r"^[a-z][a-zA-Z0-9]*$", name) and any(c.isupper() for c in name):
        return "camelCase"
    if re.match(r"^[A-Z][a-zA-Z0-9]*$", name):
        return "PascalCase"
    if re.match(r"^[A-Z][A-Z0-9_]*$", name):
        return "SCREAMING_SNAKE"
    return "mixed"


def _split_words(name: str) -> list[str]:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", s)
    parts = re.split(r"[_\-\s]+", s.strip())
    return [p.lower() for p in parts if p]


def _to_style(name: str, style: str) -> str:
    words = _split_words(name)
    if not words:
        return name
    if style == "snake_case":
        return "_".join(words)
    if style == "kebab-case":
        return "-".join(words)
    if style == "camelCase":
        return words[0] + "".join(w.capitalize() for w in words[1:])
    raise ValueError(f"Unsupported style: {style}")


def _collect_fields(schema: dict[str, Any], prefix: str = "$", out: list[dict[str, str]] | None = None, depth: int = 0) -> list[dict[str, str]]:
    if out is None:
        out = []
    if not isinstance(schema, dict) or depth > 10:
        return out
    # Support full OpenAPI docs by iterating components.schemas.
    comps = schema.get("components")
    if isinstance(comps, dict) and isinstance(comps.get("schemas"), dict) and prefix == "$":
        for sname, sdef in comps["schemas"].items():
            if isinstance(sdef, dict):
                _collect_fields(sdef, prefix=f"$.components.schemas.{sname}", out=out, depth=depth + 1)
        return out

    props = schema.get("properties")
    if isinstance(props, dict):
        for fname, fschema in props.items():
            if not isinstance(fschema, dict):
                fschema = {}
            ftype = str(fschema.get("type") or ("array" if "items" in fschema else "object" if "properties" in fschema else "any"))
            out.append({"path": f"{prefix}.{fname}", "name": str(fname), "type": ftype})
            if isinstance(fschema.get("properties"), dict):
                _collect_fields(fschema, prefix=f"{prefix}.{fname}", out=out, depth=depth + 1)
            if isinstance(fschema.get("items"), dict):
                _collect_fields(fschema["items"], prefix=f"{prefix}.{fname}[]", out=out, depth=depth + 1)
    elif isinstance(schema.get("items"), dict):
        _collect_fields(schema["items"], prefix=f"{prefix}[]", out=out, depth=depth + 1)
    return out


def detect_dominant_case(schema: dict[str, Any]) -> dict[str, Any]:
    """Identify the dominant naming style across all schema property names."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be a dict")
    fields = _collect_fields(schema)
    counts = Counter(_classify_case(f["name"]) for f in fields)
    dominant = counts.most_common(1)[0][0] if counts else "unknown"
    return {
        "field_count": len(fields),
        "dominant_case": dominant,
        "distribution": dict(counts),
    }


def convert_field_names(names: list[str], target_style: str) -> dict[str, Any]:
    """Convert a list of field names into the specified target case style."""
    if not isinstance(names, list):
        raise ValueError("names must be a list")
    if target_style not in _STYLES:
        raise ValueError(f"Unsupported target_style: {target_style}")
    mapping = {str(n): _to_style(str(n), target_style) for n in names}
    changed = sum(1 for k, v in mapping.items() if k != v)
    return {"target_style": target_style, "changed_count": changed, "mapping": mapping}


def audit_schema_naming(
    schema: dict[str, Any],
    style: str = "snake_case",
    check_bool_prefix: bool = True,
    check_array_plural: bool = True,
) -> dict[str, Any]:
    """Audit schema fields for casing uniformity, bool prefixes, and array plurals."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be a dict")
    if style not in _STYLES:
        raise ValueError(f"Unsupported style: {style}")
    fields = _collect_fields(schema)
    issues: list[dict[str, str]] = []

    for f in fields:
        name = f["name"]
        path = f["path"]
        ftype = f["type"]
        detected = _classify_case(name)
        expected_name = _to_style(name, style)
        if name != expected_name and detected != style:
            # Allow single lowercase words across snake/camel/kebab.
            if not re.match(r"^[a-z][a-z0-9]*$", name):
                issues.append(
                    {
                        "path": path,
                        "field": name,
                        "severity": "warning",
                        "code": "case_mismatch",
                        "suggested": expected_name,
                        "message": f"Field '{name}' is {detected}, expected {style} ('{expected_name}')",
                    }
                )
        words = _split_words(name)
        if words and words[0] in _AMBIGUOUS_SHORTHANDS:
            issues.append(
                {
                    "path": path,
                    "field": name,
                    "severity": "warning",
                    "code": "ambiguous_abbrev",
                    "suggested": name,
                    "message": f"Avoid terse abbreviation '{words[0]}' in field '{name}'",
                }
            )
        if check_bool_prefix and ftype == "boolean" and words:
            if words[0] not in _BOOL_PREFIXES:
                issues.append(
                    {
                        "path": path,
                        "field": name,
                        "severity": "warning",
                        "code": "missing_bool_prefix",
                        "suggested": _to_style(f"is_{name}", style),
                        "message": f"Boolean field '{name}' should use a clear prefix (is/has/can)",
                    }
                )
        if check_array_plural and ftype == "array" and words:
            last = words[-1]
            if not last.endswith("s") and last not in _UNCOUNTABLE_PLURALS:
                issues.append(
                    {
                        "path": path,
                        "field": name,
                        "severity": "warning",
                        "code": "singular_array_name",
                        "suggested": _to_style(f"{name}s", style),
                        "message": f"Array field '{name}' looks singular; consider pluralizing",
                    }
                )

    score = round(max(0.0, 100.0 - len(issues) * 8.0), 1)
    return {
        "style": style,
        "field_count": len(fields),
        "issue_count": len(issues),
        "score": score,
        "issues": issues,
    }


def render_naming_report_markdown(
    schema: dict[str, Any],
    style: str = "snake_case",
    title: str = "API Field Naming Audit",
) -> dict[str, Any]:
    """Emit a Markdown review report summarizing naming findings."""
    res = audit_schema_naming(schema, style=style)
    dom = detect_dominant_case(schema)
    lines = [
        f"# {title}",
        "",
        f"- **Target Style:** `{style}` | **Dominant Detected:** `{dom['dominant_case']}` | **Fields:** {res['field_count']} | **Score:** {res['score']:.1f}/100",
    ]
    if res["issues"]:
        lines.extend(["", "| Path | Code | Suggested | Message |", "| --- | --- | --- | --- |"])
        for iss in res["issues"]:
            lines.append(f"| `{iss['path']}` | `{iss['code']}` | `{iss['suggested']}` | {iss['message']} |")
    return {"score": res["score"], "issue_count": res["issue_count"], "markdown": "\n".join(lines) + "\n"}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "audit_schema_naming":
        return audit_schema_naming(
            args.get("schema", {}),
            style=str(args.get("style", "snake_case")),
            check_bool_prefix=bool(args.get("check_bool_prefix", True)),
            check_array_plural=bool(args.get("check_array_plural", True)),
        )
    if name == "detect_dominant_case":
        return detect_dominant_case(args.get("schema", {}))
    if name == "convert_field_names":
        return convert_field_names(args.get("names", []), target_style=str(args.get("target_style", "snake_case")))
    if name == "render_naming_report_markdown":
        return render_naming_report_markdown(
            args.get("schema", {}),
            style=str(args.get("style", "snake_case")),
            title=str(args.get("title", "API Field Naming Audit")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="REST JSON field naming linter CLI")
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
