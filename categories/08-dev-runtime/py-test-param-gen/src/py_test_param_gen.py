"""Pure-stdlib AST generator turning Python signatures into pytest.mark.parametrize skeletons."""

from __future__ import annotations

import argparse
import ast
import itertools
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-test-param-gen"

_EDGE_BY_TYPE: dict[str, list[Any]] = {
    "int": [0, 1, -1, 1000000],
    "float": [0.0, 1.5, -0.5, 1e6],
    "str": ["", "   ", "sample", "中文文本"],
    "bool": [False, True],
    "list": [[], [1], [1, 2, 3]],
    "tuple": [(), (1,)],
    "dict": [{}, {"k": "v"}],
    "set": [set(), {"a"}],
    "bytes": [b"", b"abc"],
    "any": [None, "", 0],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_parametrize",
        "description": "Generate @pytest.mark.parametrize boundary-test code for functions in a Python source.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "mode": {"type": "string", "enum": ["linear", "cartesian"]},
                "max_cases": {"type": "integer"},
                "module_alias": {"type": "string"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "extract_signatures",
        "description": "Extract public function signatures, parameter types, defaults, and return types via AST.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "include_private": {"type": "boolean"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "build_edge_values",
        "description": "Return boundary/edge test values for a Python type annotation string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "type_expr": {"type": "string"},
                "include_none": {"type": "boolean"},
            },
            "required": ["type_expr"],
        },
    },
    {
        "name": "generate_test_module",
        "description": "Emit a complete syntactically valid pytest module skeleton for all public functions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "module_name": {"type": "string"},
                "mode": {"type": "string", "enum": ["linear", "cartesian"]},
            },
            "required": ["source"],
        },
    },
    {
        "name": "estimate_case_count",
        "description": "Estimate total parametrized test cases under linear vs cartesian strategies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
            },
            "required": ["source"],
        },
    },
]


def _parse(source: str) -> ast.Module:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    try:
        return ast.parse(source)
    except SyntaxError as exc:
        raise ValueError(f"SyntaxError at line {exc.lineno}: {exc.msg}") from exc


def _base_type_and_nullable(ann: str) -> tuple[str, bool]:
    text = ann.strip()
    if not text:
        return "any", False
    nullable = ("None" in text and ("|" in text or "Optional[" in text))
    cleaned = text.replace("Optional[", "").replace("]", "") if text.startswith("Optional[") else text
    if "|" in cleaned:
        parts = [p.strip() for p in cleaned.split("|") if p.strip() != "None"]
        cleaned = parts[0] if parts else "any"
    head = cleaned.split("[", 1)[0].strip().lower()
    if head in ("sequence", "iterable", "mutable_sequence"):
        head = "list"
    elif head in ("mapping", "mutablemapping"):
        head = "dict"
    return (head if head in _EDGE_BY_TYPE else "any"), nullable


def build_edge_values(type_expr: str, include_none: bool = False) -> dict[str, Any]:
    """Build representative edge values for a type annotation string."""
    if not isinstance(type_expr, str):
        raise ValueError("type_expr must be a string")
    base, nullable = _base_type_and_nullable(type_expr)
    vals = list(_EDGE_BY_TYPE[base])
    if (nullable or include_none) and None not in vals:
        vals.insert(0, None)
    return {"type_expr": type_expr, "resolved_base": base, "nullable": nullable, "values": vals}


def extract_signatures(source: str, include_private: bool = False) -> dict[str, Any]:
    """Extract function signatures and type annotations from a Python source."""
    tree = _parse(source)
    funcs: list[dict[str, Any]] = []
    for stmt in tree.body:
        if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not include_private and stmt.name.startswith("_"):
            continue
        args = stmt.args
        positional = list(args.posonlyargs) + list(args.args)
        def_offset = len(positional) - len(args.defaults)
        params: list[dict[str, Any]] = []
        for idx, arg in enumerate(positional):
            has_def = idx >= def_offset
            def_repr = ast.unparse(args.defaults[idx - def_offset]) if has_def else None
            params.append({
                "name": arg.arg,
                "annotation": ast.unparse(arg.annotation) if arg.annotation else "",
                "has_default": has_def,
                "default": def_repr,
            })
        for idx, arg in enumerate(args.kwonlyargs):
            kd = args.kw_defaults[idx] if idx < len(args.kw_defaults) else None
            params.append({
                "name": arg.arg,
                "annotation": ast.unparse(arg.annotation) if arg.annotation else "",
                "has_default": kd is not None,
                "default": ast.unparse(kd) if kd is not None else None,
            })
        funcs.append({
            "name": stmt.name,
            "lineno": stmt.lineno,
            "is_async": isinstance(stmt, ast.AsyncFunctionDef),
            "params": params,
            "returns": ast.unparse(stmt.returns) if stmt.returns else "",
        })
    return {"function_count": len(funcs), "functions": funcs}


def _combine_cases(param_lists: list[list[Any]], mode: str, max_cases: int) -> list[tuple[Any, ...]]:
    if not param_lists:
        return []
    if mode == "cartesian":
        return list(itertools.islice(itertools.product(*param_lists), max_cases))
    # Linear (one-factor-at-a-time) boundary suite around baseline index 0.
    baseline = [vals[0] for vals in param_lists]
    cases: list[tuple[Any, ...]] = [tuple(baseline)]
    for i, vals in enumerate(param_lists):
        for v in vals[1:]:
            row = list(baseline)
            row[i] = v
            cases.append(tuple(row))
            if len(cases) >= max_cases:
                return cases
    return cases


def _fmt_case(vals: tuple[Any, ...]) -> str:
    if len(vals) == 1:
        return repr(vals[0])
    return "(" + ", ".join(repr(v) for v in vals) + ")"


def generate_parametrize(
    source: str,
    mode: str = "linear",
    max_cases: int = 16,
    module_alias: str = "mod",
) -> dict[str, Any]:
    """Generate pytest.mark.parametrize skeletons for public functions."""
    if mode not in ("linear", "cartesian"):
        raise ValueError("mode must be 'linear' or 'cartesian'")
    if max_cases < 1 or max_cases > 100:
        raise ValueError("max_cases must be between 1 and 100")
    sigs = extract_signatures(source)
    rendered: list[dict[str, Any]] = []

    for fn in sigs["functions"]:
        pnames = [p["name"] for p in fn["params"]]
        if not pnames:
            code = f"def test_{fn['name']}_basic() -> None:\n    result = {module_alias}.{fn['name']}()\n    assert result is not None\n"
            rendered.append({"name": fn["name"], "case_count": 1, "code": code})
            continue
        pvals = [build_edge_values(p["annotation"])["values"] for p in fn["params"]]
        cases = _combine_cases(pvals, mode, max_cases)
        arg_header = pnames[0] if len(pnames) == 1 else ", ".join(pnames)
        case_lines = ",\n        ".join(_fmt_case(c) for c in cases)
        call_args = ", ".join(pnames)
        code = (
            "@pytest.mark.parametrize(\n"
            f"    {arg_header!r},\n"
            f"    [\n        {case_lines},\n    ],\n"
            ")\n"
            f"def test_{fn['name']}_edges({', '.join(pnames)}) -> None:\n"
            f"    result = {module_alias}.{fn['name']}({call_args})\n"
            "    assert result is not None\n"
        )
        rendered.append({"name": fn["name"], "case_count": len(cases), "code": code})

    return {"mode": mode, "function_count": len(rendered), "functions": rendered}


def generate_test_module(source: str, module_name: str = "target_module", mode: str = "linear") -> dict[str, Any]:
    """Generate a complete pytest module skeleton."""
    gen = generate_parametrize(source, mode=mode, module_alias="mod")
    blocks = [
        f'"""Generated boundary tests for {module_name}."""',
        "",
        "from __future__ import annotations",
        "",
        "import pytest",
        "",
        f"import {module_name} as mod",
        "",
    ]
    for fn in gen["functions"]:
        blocks.append(fn["code"])
    full_code = "\n".join(blocks).rstrip() + "\n"
    # Verify syntactic validity.
    ast.parse(full_code)
    return {
        "module_name": module_name,
        "function_count": gen["function_count"],
        "total_cases": sum(f["case_count"] for f in gen["functions"]),
        "code": full_code,
    }


def estimate_case_count(source: str) -> dict[str, Any]:
    """Estimate linear vs cartesian case counts for each public function."""
    sigs = extract_signatures(source)
    rows: list[dict[str, Any]] = []
    for fn in sigs["functions"]:
        lens = [len(build_edge_values(p["annotation"])["values"]) for p in fn["params"]]
        if not lens:
            lin = cart = 1
        else:
            lin = 1 + sum(max(0, l - 1) for l in lens)
            cart = 1
            for l in lens:
                cart *= l
        rows.append({"name": fn["name"], "param_count": len(lens), "linear_cases": lin, "cartesian_cases": cart})
    return {
        "function_count": len(rows),
        "total_linear": sum(r["linear_cases"] for r in rows),
        "total_cartesian": sum(r["cartesian_cases"] for r in rows),
        "functions": rows,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "generate_parametrize":
            result = generate_parametrize(
                payload["source"],
                mode=str(payload.get("mode", "linear")),
                max_cases=int(payload.get("max_cases", 16)),
                module_alias=str(payload.get("module_alias", "mod")),
            )
        elif name == "extract_signatures":
            result = extract_signatures(payload["source"], include_private=bool(payload.get("include_private", False)))
        elif name == "build_edge_values":
            result = build_edge_values(payload["type_expr"], include_none=bool(payload.get("include_none", False)))
        elif name == "generate_test_module":
            result = generate_test_module(
                payload["source"],
                module_name=str(payload.get("module_name", "target_module")),
                mode=str(payload.get("mode", "linear")),
            )
        elif name == "estimate_case_count":
            result = estimate_case_count(payload["source"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline pytest parametrize generator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
