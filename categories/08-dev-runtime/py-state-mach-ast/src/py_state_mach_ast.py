"""Pure-Python AST implicit state-machine extractor (superai-py-state-mach-ast)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-state-mach-ast"

_FLAG_PREFIXES = ("is_", "has_", "was_", "can_", "should_")
_FLAG_SUFFIXES = ("_done", "_ready", "_active", "_enabled", "_failed", "_pending", "_locked", "_closed", "_sent")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_implicit_states",
        "description": "Detect classes juggling tangled boolean state flags and compute state-space size.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "min_flags": {"type": "integer", "default": 3},
            },
            "required": ["source"],
        },
    },
    {
        "name": "extract_flag_transitions",
        "description": "Extract per-method reads and boolean mutations across discovered state flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "min_flags": {"type": "integer", "default": 2},
            },
            "required": ["source"],
        },
    },
    {
        "name": "suggest_enum_refactor",
        "description": "Emit explicit Enum class stubs replacing tangled boolean flag groups.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "min_flags": {"type": "integer", "default": 3},
            },
            "required": ["source"],
        },
    },
    {
        "name": "score_state_complexity",
        "description": "Rank classes by theoretical 2^N state space and flag mutation coupling.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "render_state_mermaid",
        "description": "Render a Mermaid stateDiagram-v2 summarizing observed state transitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "class_name": {"type": "string", "default": ""},
                "min_flags": {"type": "integer", "default": 2},
            },
            "required": ["source"],
        },
    },
]


def _is_bool_const(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, bool)


def _looks_like_state_flag(name: str, value: ast.AST) -> bool:
    if name.startswith("__"):
        return False
    lower = name.lower()
    if _is_bool_const(value) and (lower.startswith(_FLAG_PREFIXES) or lower.endswith(_FLAG_SUFFIXES)):
        return True
    if _is_bool_const(value):
        return True
    return False


def _flag_to_state_name(flag: str) -> str:
    clean = flag.lstrip("_")
    for prefix in _FLAG_PREFIXES:
        if clean.startswith(prefix):
            clean = clean[len(prefix):]
            break
    return clean.upper() or flag.upper()


def _analyze_class(cls_node: ast.ClassDef) -> dict[str, Any]:
    flags: dict[str, bool | None] = {}
    methods: list[dict[str, Any]] = []
    transitions: list[dict[str, Any]] = []

    for item in cls_node.body:
        if isinstance(item, ast.Assign):
            for t in item.targets:
                if isinstance(t, ast.Name) and _looks_like_state_flag(t.id, item.value):
                    flags.setdefault(t.id, item.value.value if _is_bool_const(item.value) else None)
        elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            assigned: dict[str, list[bool]] = {}
            reads: set[str] = set()
            for node in ast.walk(item):
                if isinstance(node, ast.Assign):
                    for t in node.targets:
                        if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self":
                            if _looks_like_state_flag(t.attr, node.value):
                                val = node.value.value
                                flags.setdefault(t.attr, val if item.name == "__init__" else None)
                                assigned.setdefault(t.attr, []).append(val)
                elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self":
                    if isinstance(node.ctx, ast.Load):
                        reads.add(node.attr)
            methods.append({
                "name": item.name,
                "line": item.lineno,
                "reads": sorted(reads),
                "writes": {k: v for k, v in sorted(assigned.items())},
            })

    flag_names = sorted(flags.keys())
    flag_set = set(flag_names)
    for m in methods:
        m["reads"] = [r for r in m["reads"] if r in flag_set]
        if m["name"] == "__init__" or not m["writes"]:
            continue
        cleared = [k for k, vals in m["writes"].items() if vals and vals[-1] is False]
        raised = [k for k, vals in m["writes"].items() if vals and vals[-1] is True]
        if cleared and raised:
            for src in cleared:
                for dst in raised:
                    transitions.append({"method": m["name"], "from_flag": src, "to_flag": dst})
        elif raised:
            for dst in raised:
                src = m["reads"][0] if m["reads"] else "INITIAL"
                transitions.append({"method": m["name"], "from_flag": src, "to_flag": dst})

    return {
        "class_name": cls_node.name,
        "line": cls_node.lineno,
        "flags": flag_names,
        "flag_count": len(flag_names),
        "theoretical_states": 1 << len(flag_names) if flag_names else 0,
        "initial_flags": {k: v for k, v in sorted(flags.items()) if v is not None},
        "methods": [m for m in methods if m["reads"] or m["writes"]],
        "transitions": transitions,
    }


def _scan_classes(source: str) -> list[dict[str, Any]]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    out = [_analyze_class(node) for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
    out.sort(key=lambda item: (item["line"], item["class_name"]))
    return out


def detect_implicit_states(source: str, min_flags: int = 3) -> dict[str, Any]:
    if min_flags < 1:
        raise ValueError("min_flags must be >= 1")
    classes = _scan_classes(source)
    flagged = [c for c in classes if c["flag_count"] >= min_flags]
    findings = [
        {
            "rule": "SM001",
            "severity": "high" if c["flag_count"] >= 4 else "medium",
            "class_name": c["class_name"],
            "line": c["line"],
            "flag_count": c["flag_count"],
            "theoretical_states": c["theoretical_states"],
            "flags": c["flags"],
            "message": f"Class '{c['class_name']}' uses {c['flag_count']} boolean flags ({c['theoretical_states']} combinations).",
            "hint": f"Replace boolean flags with an explicit {c['class_name']}State(Enum).",
        }
        for c in flagged
    ]
    return {
        "scanned_classes": len(classes),
        "flagged_count": len(flagged),
        "findings": findings,
    }


def extract_flag_transitions(source: str, min_flags: int = 2) -> dict[str, Any]:
    if min_flags < 1:
        raise ValueError("min_flags must be >= 1")
    classes = [c for c in _scan_classes(source) if c["flag_count"] >= min_flags]
    return {
        "class_count": len(classes),
        "classes": [
            {
                "class_name": c["class_name"],
                "flags": c["flags"],
                "transitions": c["transitions"],
                "methods": c["methods"],
            }
            for c in classes
        ],
    }


def _build_enum_stub(cls_info: dict[str, Any]) -> str:
    enum_name = f"{cls_info['class_name']}State"
    lines = ["from enum import Enum", "", f"class {enum_name}(Enum):"]
    seen: set[str] = set()
    for flag in cls_info["flags"]:
        member = _flag_to_state_name(flag)
        if member in seen:
            member = flag.upper()
        seen.add(member)
        lines.append(f'    {member} = "{member.lower()}"')
    return "\n".join(lines)


def suggest_enum_refactor(source: str, min_flags: int = 3) -> dict[str, Any]:
    if min_flags < 1:
        raise ValueError("min_flags must be >= 1")
    classes = [c for c in _scan_classes(source) if c["flag_count"] >= min_flags]
    suggestions = [
        {
            "class_name": c["class_name"],
            "enum_name": f"{c['class_name']}State",
            "replaced_flags": c["flags"],
            "state_reduction": f"{c['theoretical_states']} -> {c['flag_count']}",
            "enum_stub": _build_enum_stub(c),
        }
        for c in classes
    ]
    return {"suggestion_count": len(suggestions), "suggestions": suggestions}


def score_state_complexity(source: str) -> dict[str, Any]:
    classes = _scan_classes(source)
    rows = []
    for c in classes:
        mutating_methods = sum(1 for m in c["methods"] if m["writes"] and m["name"] != "__init__")
        tier = "high" if c["flag_count"] >= 4 else ("medium" if c["flag_count"] >= 2 else "low")
        rows.append({
            "class_name": c["class_name"],
            "flag_count": c["flag_count"],
            "theoretical_states": c["theoretical_states"],
            "mutating_methods": mutating_methods,
            "transition_count": len(c["transitions"]),
            "risk_tier": tier,
        })
    rows.sort(key=lambda r: (-r["theoretical_states"], -r["mutating_methods"], r["class_name"]))
    return {"class_count": len(rows), "classes": rows}


def render_state_mermaid(source: str, class_name: str = "", min_flags: int = 2) -> dict[str, Any]:
    classes = [c for c in _scan_classes(source) if c["flag_count"] >= min_flags]
    if class_name:
        classes = [c for c in classes if c["class_name"] == class_name]
    if not classes:
        return {"class_name": class_name or None, "transition_count": 0, "mermaid": "stateDiagram-v2\n    [*] --> IDLE"}
    target = classes[0]
    lines = ["stateDiagram-v2"]
    seen_edges: set[tuple[str, str, str]] = set()
    for tr in target["transitions"]:
        src = "[*]" if tr["from_flag"] == "INITIAL" else _flag_to_state_name(tr["from_flag"])
        dst = _flag_to_state_name(tr["to_flag"])
        edge = (src, dst, tr["method"])
        if edge not in seen_edges:
            seen_edges.add(edge)
            lines.append(f"    {src} --> {dst} : {tr['method']}")
    if not target["transitions"]:
        for flag in target["flags"]:
            lines.append(f"    [*] --> {_flag_to_state_name(flag)}")
    return {
        "class_name": target["class_name"],
        "transition_count": len(seen_edges),
        "mermaid": "\n".join(lines),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "detect_implicit_states":
            result = detect_implicit_states(source=params["source"], min_flags=int(params.get("min_flags", 3)))
        elif name == "extract_flag_transitions":
            result = extract_flag_transitions(source=params["source"], min_flags=int(params.get("min_flags", 2)))
        elif name == "suggest_enum_refactor":
            result = suggest_enum_refactor(source=params["source"], min_flags=int(params.get("min_flags", 3)))
        elif name == "score_state_complexity":
            result = score_state_complexity(source=params["source"])
        elif name == "render_state_mermaid":
            result = render_state_mermaid(
                source=params["source"],
                class_name=str(params.get("class_name", "")),
                min_flags=int(params.get("min_flags", 2)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Implicit State Machine AST CLI")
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
