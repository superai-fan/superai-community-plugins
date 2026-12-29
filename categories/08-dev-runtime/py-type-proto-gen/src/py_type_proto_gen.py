"""Pure-Python AST duck-typing & Protocol stub extractor (superai-py-type-proto-gen)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-type-proto-gen"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "infer_parameter_contracts",
        "description": "Infer accessed attributes, methods, and container traits for function parameters.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "generate_protocol_stub",
        "description": "Emit a typing.Protocol stub for a target parameter name from Python source.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "param_name": {"type": "string"},
                "protocol_name": {"type": "string", "default": ""},
            },
            "required": ["source", "param_name"],
        },
    },
    {
        "name": "extract_protocols_batch",
        "description": "Aggregate parameter contracts across multiple {path, source} Python modules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"path": {"type": "string"}, "source": {"type": "string"}},
                        "required": ["path", "source"],
                    },
                }
            },
            "required": ["files"],
        },
    },
    {
        "name": "check_class_conformance",
        "description": "Verify whether a concrete class in source satisfies required attrs and methods.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "class_name": {"type": "string"},
                "required_attrs": {"type": "array", "items": {"type": "string"}, "default": []},
                "required_methods": {"type": "array", "items": {"type": "string"}, "default": []},
            },
            "required": ["source", "class_name"],
        },
    },
    {
        "name": "summarize_duck_surface",
        "description": "Rank all duck-typed parameters by inferred interface surface size.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
]


def _empty_contract() -> dict[str, Any]:
    return {
        "attributes": set(),
        "methods": {},
        "iterable": False,
        "subscriptable": False,
        "sized": False,
        "callable": False,
        "functions": set(),
    }


def _scan_function(fn: ast.FunctionDef | ast.AsyncFunctionDef, bucket: dict[str, dict[str, Any]]) -> None:
    params = {a.arg for a in fn.args.args + fn.args.posonlyargs + fn.args.kwonlyargs if a.arg not in {"self", "cls"}}
    if not params:
        return
    called_attr_ids: set[int] = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                pname = node.func.value.id
                if pname in params:
                    called_attr_ids.add(id(node.func))
                    entry = bucket.setdefault(pname, _empty_contract())
                    entry["functions"].add(fn.name)
                    mname = node.func.attr
                    argc = len(node.args)
                    kw_names = sorted(kw.arg for kw in node.keywords if kw.arg)
                    prev = entry["methods"].get(mname)
                    if prev is None:
                        entry["methods"][mname] = {"pos_args": argc, "kw_args": set(kw_names)}
                    else:
                        prev["pos_args"] = max(prev["pos_args"], argc)
                        prev["kw_args"].update(kw_names)
            elif isinstance(node.func, ast.Name):
                if node.func.id in params:
                    entry = bucket.setdefault(node.func.id, _empty_contract())
                    entry["functions"].add(fn.name)
                    entry["callable"] = True
                elif node.func.id == "len" and node.args and isinstance(node.args[0], ast.Name) and node.args[0].id in params:
                    entry = bucket.setdefault(node.args[0].id, _empty_contract())
                    entry["functions"].add(fn.name)
                    entry["sized"] = True
        elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id in params:
            entry = bucket.setdefault(node.value.id, _empty_contract())
            entry["functions"].add(fn.name)
            entry["subscriptable"] = True
        elif isinstance(node, ast.For) and isinstance(node.iter, ast.Name) and node.iter.id in params:
            entry = bucket.setdefault(node.iter.id, _empty_contract())
            entry["functions"].add(fn.name)
            entry["iterable"] = True
    for node in ast.walk(fn):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id in params and id(node) not in called_attr_ids:
                entry = bucket.setdefault(node.value.id, _empty_contract())
                entry["functions"].add(fn.name)
                entry["attributes"].add(node.attr)


def _serialize_contracts(raw: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for pname, info in sorted(raw.items()):
        methods = {
            mname: {"pos_args": spec["pos_args"], "kw_args": sorted(spec["kw_args"])}
            for mname, spec in sorted(info["methods"].items())
        }
        attrs = sorted(a for a in info["attributes"] if a not in methods)
        out[pname] = {
            "attributes": attrs,
            "methods": methods,
            "iterable": info["iterable"],
            "subscriptable": info["subscriptable"],
            "sized": info["sized"],
            "callable": info["callable"],
            "functions": sorted(info["functions"]),
        }
    return out


def _collect_contracts(source: str) -> dict[str, dict[str, Any]]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    raw: dict[str, dict[str, Any]] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _scan_function(node, raw)
    return raw


def infer_parameter_contracts(source: str) -> dict[str, Any]:
    contracts = _serialize_contracts(_collect_contracts(source))
    return {"parameter_count": len(contracts), "contracts": contracts}


def _to_class_name(param_name: str) -> str:
    parts = [p for p in param_name.strip("_").split("_") if p]
    return "".join(p.capitalize() for p in parts) + "Protocol"


def _render_protocol_stub(protocol_name: str, spec: dict[str, Any]) -> str:
    lines = ["from typing import Any, Iterator, Protocol", "", f"class {protocol_name}(Protocol):"]
    added = False
    for attr in spec["attributes"]:
        lines.append(f"    {attr}: Any")
        added = True
    for mname, msig in spec["methods"].items():
        params = ["self"] + [f"arg_{i}: Any" for i in range(msig["pos_args"])]
        for kw in msig["kw_args"]:
            params.append(f"{kw}: Any = ...")
        lines.append(f"    def {mname}({', '.join(params)}) -> Any: ...")
        added = True
    if spec["sized"]:
        lines.append("    def __len__(self) -> int: ...")
        added = True
    if spec["iterable"]:
        lines.append("    def __iter__(self) -> Iterator[Any]: ...")
        added = True
    if spec["subscriptable"]:
        lines.append("    def __getitem__(self, key: Any) -> Any: ...")
        added = True
    if spec["callable"]:
        lines.append("    def __call__(self, *args: Any, **kwargs: Any) -> Any: ...")
        added = True
    if not added:
        lines.append("    pass")
    return "\n".join(lines)


def generate_protocol_stub(source: str, param_name: str, protocol_name: str = "") -> dict[str, Any]:
    if not isinstance(param_name, str) or not param_name.strip():
        raise ValueError("param_name must be a non-empty string")
    contracts = _serialize_contracts(_collect_contracts(source))
    if param_name not in contracts:
        raise ValueError(f"No duck-typed usage observed for parameter '{param_name}'")
    cls_name = protocol_name.strip() or _to_class_name(param_name)
    stub = _render_protocol_stub(cls_name, contracts[param_name])
    return {
        "param_name": param_name,
        "protocol_name": cls_name,
        "contract": contracts[param_name],
        "stub": stub,
    }


def extract_protocols_batch(files: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    merged: dict[str, dict[str, Any]] = {}
    for entry in files:
        source = entry.get("source", "")
        raw = _collect_contracts(source)
        for pname, info in raw.items():
            dst = merged.setdefault(pname, _empty_contract())
            dst["attributes"].update(info["attributes"])
            dst["functions"].update(info["functions"])
            dst["iterable"] = dst["iterable"] or info["iterable"]
            dst["subscriptable"] = dst["subscriptable"] or info["subscriptable"]
            dst["sized"] = dst["sized"] or info["sized"]
            dst["callable"] = dst["callable"] or info["callable"]
            for mname, msig in info["methods"].items():
                prev = dst["methods"].get(mname)
                if prev is None:
                    dst["methods"][mname] = {"pos_args": msig["pos_args"], "kw_args": set(msig["kw_args"])}
                else:
                    prev["pos_args"] = max(prev["pos_args"], msig["pos_args"])
                    prev["kw_args"].update(msig["kw_args"])
    contracts = _serialize_contracts(merged)
    return {"file_count": len(files), "parameter_count": len(contracts), "contracts": contracts}


def check_class_conformance(
    source: str,
    class_name: str,
    required_attrs: list[str] | None = None,
    required_methods: list[str] | None = None,
) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    target_cls = None
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            target_cls = node
            break
    if target_cls is None:
        raise ValueError(f"Class '{class_name}' not found in source")
    found_methods: set[str] = set()
    found_attrs: set[str] = set()
    for item in target_cls.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found_methods.add(item.name)
            for sub in ast.walk(item):
                if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id == "self":
                    if isinstance(sub.ctx, ast.Store):
                        found_attrs.add(sub.attr)
        elif isinstance(item, ast.Assign):
            for t in item.targets:
                if isinstance(t, ast.Name):
                    found_attrs.add(t.id)
        elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            found_attrs.add(item.target.id)
    req_a = sorted(set(required_attrs or []))
    req_m = sorted(set(required_methods or []))
    missing_attrs = [a for a in req_a if a not in found_attrs and a not in found_methods]
    missing_methods = [m for m in req_m if m not in found_methods]
    return {
        "class_name": class_name,
        "conforms": not missing_attrs and not missing_methods,
        "missing_attrs": missing_attrs,
        "missing_methods": missing_methods,
        "found_attrs": sorted(found_attrs),
        "found_methods": sorted(found_methods),
    }


def summarize_duck_surface(source: str) -> dict[str, Any]:
    contracts = _serialize_contracts(_collect_contracts(source))
    rows = []
    for pname, spec in contracts.items():
        traits = sum(1 for k in ("iterable", "subscriptable", "sized", "callable") if spec[k])
        size = len(spec["attributes"]) + len(spec["methods"]) + traits
        rows.append({
            "param_name": pname,
            "surface_size": size,
            "attr_count": len(spec["attributes"]),
            "method_count": len(spec["methods"]),
            "trait_count": traits,
            "functions": spec["functions"],
        })
    rows.sort(key=lambda r: (-r["surface_size"], r["param_name"]))
    return {"parameter_count": len(rows), "parameters": rows}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "infer_parameter_contracts":
            result = infer_parameter_contracts(source=params["source"])
        elif name == "generate_protocol_stub":
            result = generate_protocol_stub(
                source=params["source"],
                param_name=params["param_name"],
                protocol_name=str(params.get("protocol_name", "")),
            )
        elif name == "extract_protocols_batch":
            result = extract_protocols_batch(files=params["files"])
        elif name == "check_class_conformance":
            result = check_class_conformance(
                source=params["source"],
                class_name=params["class_name"],
                required_attrs=params.get("required_attrs"),
                required_methods=params.get("required_methods"),
            )
        elif name == "summarize_duck_surface":
            result = summarize_duck_surface(source=params["source"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Protocol Stub Extractor CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as err:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {err}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
