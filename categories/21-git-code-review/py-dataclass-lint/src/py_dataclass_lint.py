"""Python @dataclass mutable-default, hash/frozen, and slots AST auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-py-dataclass-lint"

MUTABLE_CALL_NAMES = {"list", "dict", "set", "bytearray", "defaultdict", "deque", "Counter"}
MUTABLE_TYPE_NAMES = {"list", "List", "dict", "Dict", "set", "Set", "bytearray", "defaultdict", "deque", "Counter"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inspect_dataclasses",
        "description": "Extract @dataclass metadata including flags (frozen, slots, eq, unsafe_hash) and field specs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "audit_dataclass_issues",
        "description": "AST-audit @dataclass classes for mutable defaults, frozen/hash bugs, field order, and slots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "require_slots": {"type": "boolean"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "suggest_dataclass_fixes",
        "description": "Return actionable fix suggestions for all detected @dataclass issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "require_slots": {"type": "boolean"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "render_dataclass_report",
        "description": "Render a Markdown audit report of @dataclass definitions and issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "require_slots": {"type": "boolean"},
            },
            "required": ["source"],
        },
    },
]


def _parse(source: str, filename: str = "<string>") -> ast.Module:
    if not isinstance(source, str):
        raise ValueError("'source' must be a Python source string.")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error at line {exc.lineno}: {exc.msg}") from exc


def _decorator_dataclass_flags(cls: ast.ClassDef) -> dict[str, Any] | None:
    for dec in cls.decorator_list:
        target = dec.func if isinstance(dec, ast.Call) else dec
        is_dc = (isinstance(target, ast.Name) and target.id == "dataclass") or (
            isinstance(target, ast.Attribute) and target.attr == "dataclass"
        )
        if not is_dc:
            continue
        flags: dict[str, Any] = {
            "frozen": False,
            "slots": False,
            "eq": True,
            "order": False,
            "unsafe_hash": False,
            "kw_only": False,
        }
        if isinstance(dec, ast.Call):
            for kw in dec.keywords:
                if kw.arg in flags and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, bool):
                    flags[kw.arg] = kw.value.value
        return flags
    return None


def _is_mutable_expr(expr: ast.expr | None) -> bool:
    if expr is None:
        return False
    if isinstance(expr, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)):
        return True
    if isinstance(expr, ast.Call):
        if isinstance(expr.func, ast.Name) and expr.func.id in MUTABLE_CALL_NAMES:
            return True
        if isinstance(expr.func, ast.Attribute) and expr.func.attr in MUTABLE_CALL_NAMES:
            return True
    return False


def _is_field_factory_call(expr: ast.expr | None) -> bool:
    if not isinstance(expr, ast.Call):
        return False
    is_field = (isinstance(expr.func, ast.Name) and expr.func.id == "field") or (
        isinstance(expr.func, ast.Attribute) and expr.func.attr == "field"
    )
    if not is_field:
        return False
    return any(kw.arg == "default_factory" for kw in expr.keywords)


def _field_has_default_kw(expr: ast.expr | None) -> ast.expr | None:
    if not isinstance(expr, ast.Call):
        return None
    is_field = (isinstance(expr.func, ast.Name) and expr.func.id == "field") or (
        isinstance(expr.func, ast.Attribute) and expr.func.attr == "field"
    )
    if not is_field:
        return None
    for kw in expr.keywords:
        if kw.arg == "default":
            return kw.value
    return None


def _annotation_is_mutable(ann: ast.expr | None) -> bool:
    if ann is None:
        return False
    if isinstance(ann, ast.Name):
        return ann.id in MUTABLE_TYPE_NAMES
    if isinstance(ann, ast.Subscript):
        return _annotation_is_mutable(ann.value)
    if isinstance(ann, ast.Attribute):
        return ann.attr in MUTABLE_TYPE_NAMES
    return False


def _annotation_text(ann: ast.expr | None) -> str:
    if ann is None:
        return ""
    return ast.unparse(ann)


def inspect_dataclasses(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Extract all @dataclass classes and field descriptors from module source."""
    tree = _parse(source, filename=filename)
    classes: list[dict[str, Any]] = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        flags = _decorator_dataclass_flags(node)
        if flags is None:
            continue
        fields: list[dict[str, Any]] = []
        has_post_init = False
        post_init_direct_assign: list[int] = []
        for stmt in node.body:
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                val = stmt.value
                has_factory = _is_field_factory_call(val)
                field_default = _field_has_default_kw(val)
                has_default = val is not None and not (
                    isinstance(val, ast.Call)
                    and ((isinstance(val.func, ast.Name) and val.func.id == "field") or (isinstance(val.func, ast.Attribute) and val.func.attr == "field"))
                    and not has_factory
                    and field_default is None
                )
                mutable_default = _is_mutable_expr(val) or _is_mutable_expr(field_default)
                fields.append(
                    {
                        "name": stmt.target.id,
                        "line": stmt.lineno,
                        "type": _annotation_text(stmt.annotation),
                        "mutable_type": _annotation_is_mutable(stmt.annotation),
                        "has_default": has_default,
                        "has_default_factory": has_factory,
                        "mutable_default": mutable_default,
                    }
                )
            elif isinstance(stmt, ast.FunctionDef) and stmt.name == "__post_init__":
                has_post_init = True
                for sub in ast.walk(stmt):
                    if isinstance(sub, ast.Assign):
                        for tgt in sub.targets:
                            if isinstance(tgt, ast.Attribute) and isinstance(tgt.value, ast.Name) and tgt.value.id == "self":
                                post_init_direct_assign.append(sub.lineno)

        classes.append(
            {
                "name": node.name,
                "line": node.lineno,
                "flags": flags,
                "field_count": len(fields),
                "fields": fields,
                "has_post_init": has_post_init,
                "post_init_direct_assign_lines": sorted(set(post_init_direct_assign)),
            }
        )

    classes.sort(key=lambda c: c["line"])
    return {
        "filename": filename,
        "dataclass_count": len(classes),
        "dataclasses": classes,
    }


def audit_dataclass_issues(
    source: str,
    filename: str = "<string>",
    require_slots: bool = True,
) -> dict[str, Any]:
    """Audit @dataclass definitions for safety, hashability, ordering, and slot issues."""
    inspected = inspect_dataclasses(source, filename=filename)
    findings: list[dict[str, Any]] = []

    for cls in inspected["dataclasses"]:
        flags = cls["flags"]
        cname = cls["name"]

        if flags["unsafe_hash"]:
            findings.append(
                {
                    "rule": "unsafe_hash_enabled",
                    "severity": "medium",
                    "dataclass": cname,
                    "line": cls["line"],
                    "field": None,
                    "message": f"Dataclass '{cname}' sets unsafe_hash=True; mutating hashed instances corrupts dicts/sets.",
                }
            )
        if flags["order"] and not flags["eq"]:
            findings.append(
                {
                    "rule": "order_without_eq",
                    "severity": "high",
                    "dataclass": cname,
                    "line": cls["line"],
                    "field": None,
                    "message": f"Dataclass '{cname}' sets order=True with eq=False (raises ValueError at runtime).",
                }
            )
        if flags["frozen"] and not flags["eq"]:
            findings.append(
                {
                    "rule": "frozen_without_eq",
                    "severity": "medium",
                    "dataclass": cname,
                    "line": cls["line"],
                    "field": None,
                    "message": f"Dataclass '{cname}' is frozen=True with eq=False; value equality and hashing are disabled.",
                }
            )
        if require_slots and not flags["slots"]:
            findings.append(
                {
                    "rule": "missing_slots",
                    "severity": "low",
                    "dataclass": cname,
                    "line": cls["line"],
                    "field": None,
                    "message": f"Dataclass '{cname}' omits slots=True; adding it reduces per-instance memory overhead.",
                }
            )
        if flags["frozen"] and cls["post_init_direct_assign_lines"]:
            for ln in cls["post_init_direct_assign_lines"]:
                findings.append(
                    {
                        "rule": "frozen_post_init_assign",
                        "severity": "high",
                        "dataclass": cname,
                        "line": ln,
                        "field": None,
                        "message": f"Frozen dataclass '{cname}' assigns self.<attr> in __post_init__; use object.__setattr__().",
                    }
                )

        seen_default = False
        for fld in cls["fields"]:
            if fld["mutable_default"]:
                findings.append(
                    {
                        "rule": "mutable_default",
                        "severity": "high",
                        "dataclass": cname,
                        "line": fld["line"],
                        "field": fld["name"],
                        "message": f"Field '{fld['name']}' on '{cname}' uses a mutable default; use field(default_factory=...).",
                    }
                )
            if flags["frozen"] and fld["mutable_type"]:
                findings.append(
                    {
                        "rule": "mutable_field_in_frozen",
                        "severity": "medium",
                        "dataclass": cname,
                        "line": fld["line"],
                        "field": fld["name"],
                        "message": f"Frozen dataclass '{cname}' exposes mutable container field '{fld['name']}'; consider tuple/frozenset.",
                    }
                )
            if fld["has_default"]:
                seen_default = True
            elif seen_default and not flags["kw_only"]:
                findings.append(
                    {
                        "rule": "default_before_required",
                        "severity": "high",
                        "dataclass": cname,
                        "line": fld["line"],
                        "field": fld["name"],
                        "message": f"Required field '{fld['name']}' follows a defaulted field without kw_only=True.",
                    }
                )

    findings.sort(key=lambda item: (item["line"], item["rule"]))
    sev_counts = Counter(item["severity"] for item in findings)
    return {
        "filename": filename,
        "dataclass_count": inspected["dataclass_count"],
        "finding_count": len(findings),
        "severity_counts": {
            "high": sev_counts["high"],
            "medium": sev_counts["medium"],
            "low": sev_counts["low"],
        },
        "passed": sev_counts["high"] == 0,
        "findings": findings,
    }


def suggest_dataclass_fixes(
    source: str,
    filename: str = "<string>",
    require_slots: bool = True,
) -> dict[str, Any]:
    """Generate concrete fix advice for each finding."""
    audit = audit_dataclass_issues(source, filename=filename, require_slots=require_slots)
    fix_templates = {
        "mutable_default": "Replace literal default with field(default_factory=list/dict/set).",
        "order_without_eq": "Set eq=True or remove order=True.",
        "frozen_without_eq": "Enable eq=True if hashable value semantics are intended.",
        "frozen_post_init_assign": "Use object.__setattr__(self, 'attr', value) inside __post_init__.",
        "mutable_field_in_frozen": "Prefer immutable types (tuple, frozenset, MappingProxyType).",
        "default_before_required": "Reorder required fields first or pass kw_only=True to @dataclass.",
        "unsafe_hash_enabled": "Prefer frozen=True instead of unsafe_hash=True.",
        "missing_slots": "Add slots=True to @dataclass(...) for lower memory footprint (Python 3.10+).",
    }
    suggestions = [
        {
            "dataclass": item["dataclass"],
            "field": item["field"],
            "line": item["line"],
            "rule": item["rule"],
            "severity": item["severity"],
            "fix": fix_templates.get(item["rule"], "Review dataclass configuration."),
        }
        for item in audit["findings"]
    ]
    return {
        "filename": filename,
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }


def render_dataclass_report(
    source: str,
    filename: str = "<string>",
    require_slots: bool = True,
) -> dict[str, Any]:
    """Render a Markdown dataclass audit report."""
    audit = audit_dataclass_issues(source, filename=filename, require_slots=require_slots)
    lines = [
        f"# Dataclass Audit Report: {filename}",
        "",
        f"- Dataclasses scanned: **{audit['dataclass_count']}**",
        f"- Status: **{'PASS' if audit['passed'] else 'FAIL'}** (high={audit['severity_counts']['high']}, medium={audit['severity_counts']['medium']}, low={audit['severity_counts']['low']})",
        "",
    ]
    if audit["findings"]:
        lines.append("## Findings / 审计问题")
        lines.append("")
        lines.append("| Line | Severity | Dataclass | Rule | Message |")
        lines.append("| ---: | --- | --- | --- | --- |")
        for item in audit["findings"]:
            lines.append(
                f"| {item['line']} | {item['severity']} | `{item['dataclass']}` | {item['rule']} | {item['message']} |"
            )
    else:
        lines.append("All dataclass definitions passed cleanly.")

    return {
        "filename": filename,
        "passed": audit["passed"],
        "finding_count": audit["finding_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for py-dataclass-lint."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "inspect_dataclasses":
        return inspect_dataclasses(source=args.get("source", ""), filename=str(args.get("filename", "<string>")))
    if name == "audit_dataclass_issues":
        return audit_dataclass_issues(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            require_slots=bool(args.get("require_slots", True)),
        )
    if name == "suggest_dataclass_fixes":
        return suggest_dataclass_fixes(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            require_slots=bool(args.get("require_slots", True)),
        )
    if name == "render_dataclass_report":
        return render_dataclass_report(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            require_slots=bool(args.get("require_slots", True)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="py_dataclass_lint", description="Python dataclass AST auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
