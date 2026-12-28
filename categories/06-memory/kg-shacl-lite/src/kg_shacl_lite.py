"""Pure-Python SHACL-lite knowledge-graph shape constraint validator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-kg-shacl-lite"

_TYPE_PREDS = {"type", "rdf_type", "rdf:type", "a"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_graph",
        "description": "Validate an (s, p, o) graph against SHACL-lite NodeShapes and return violation report.",
        "parameters": {
            "type": "object",
            "properties": {
                "triples": {"type": "array"},
                "shapes": {"type": "array"},
                "type_predicate": {"type": "string", "default": ""},
            },
            "required": ["triples", "shapes"],
        },
    },
    {
        "name": "validate_node",
        "description": "Validate a single focus node directly against a NodeShape definition.",
        "parameters": {
            "type": "object",
            "properties": {
                "triples": {"type": "array"},
                "focus_node": {"type": "string"},
                "shape": {"type": "object"},
            },
            "required": ["triples", "focus_node", "shape"],
        },
    },
    {
        "name": "infer_shapes",
        "description": "Profile a graph and infer starter SHACL-lite NodeShapes with cardinalities and datatypes.",
        "parameters": {
            "type": "object",
            "properties": {
                "triples": {"type": "array"},
                "enum_max_distinct": {"type": "integer", "default": 5},
            },
            "required": ["triples"],
        },
    },
    {
        "name": "diff_reports",
        "description": "Compare two validation reports to surface new regressions and resolved violations.",
        "parameters": {
            "type": "object",
            "properties": {
                "baseline_report": {"type": "object"},
                "current_report": {"type": "object"},
            },
            "required": ["baseline_report", "current_report"],
        },
    },
    {
        "name": "audit_shape_coverage",
        "description": "Measure percentage of graph classes, nodes, and predicates covered by a shape pack.",
        "parameters": {
            "type": "object",
            "properties": {
                "triples": {"type": "array"},
                "shapes": {"type": "array"},
            },
            "required": ["triples", "shapes"],
        },
    },
]


def _normalize_triples(raw: Any) -> list[tuple[str, str, Any]]:
    if not isinstance(raw, list):
        raise ValueError("triples must be a list")
    out: list[tuple[str, str, Any]] = []
    for idx, item in enumerate(raw):
        if isinstance(item, list) and len(item) == 3:
            s, p, o = str(item[0]).strip(), str(item[1]).strip(), item[2]
        elif isinstance(item, dict):
            s = str(item.get("s", item.get("subject", ""))).strip()
            p = str(item.get("p", item.get("predicate", ""))).strip()
            o = item.get("o", item.get("object"))
        else:
            raise ValueError(f"triples[{idx}] must be [s, p, o] or {{s, p, o}}")
        if not s or not p or o is None:
            raise ValueError(f"triples[{idx}] missing s, p, or o")
        out.append((s, p, o))
    return out


def _index_graph(triples: list[tuple[str, str, Any]], type_pred: str = "") -> tuple[dict[str, dict[str, list[Any]]], dict[str, set[str]], dict[str, set[str]]]:
    by_subj: dict[str, dict[str, list[Any]]] = defaultdict(lambda: defaultdict(list))
    classes_of: dict[str, set[str]] = defaultdict(set)
    nodes_of_class: dict[str, set[str]] = defaultdict(set)
    type_preds = {type_pred} if type_pred else _TYPE_PREDS

    for s, p, o in triples:
        by_subj[s][p].append(o)
        if p in type_preds:
            cls_name = str(o)
            classes_of[s].add(cls_name)
            nodes_of_class[cls_name].add(s)
    return by_subj, classes_of, nodes_of_class


def _check_datatype(val: Any, expected: str) -> bool:
    dt = expected.lower().replace("xsd:", "")
    if dt in ("string", "str"):
        return isinstance(val, str)
    if dt in ("boolean", "bool"):
        return isinstance(val, bool)
    if dt in ("integer", "int"):
        return isinstance(val, int) and not isinstance(val, bool)
    if dt in ("float", "double", "decimal"):
        return isinstance(val, float)
    if dt == "number":
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    return True


def _infer_dtype(val: Any) -> str:
    if isinstance(val, bool):
        return "bool"
    if isinstance(val, int):
        return "int"
    if isinstance(val, float):
        return "float"
    return "string"


def _validate_focus_node(
    focus_node: str,
    shape: dict[str, Any],
    by_subj: dict[str, dict[str, list[Any]]],
    classes_of: dict[str, set[str]],
) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    shape_id = str(shape.get("id", "unnamed_shape"))
    props = shape.get("properties", [])
    if not isinstance(props, list):
        raise ValueError(f"shape '{shape_id}'.properties must be a list")

    subj_preds = by_subj.get(focus_node, {})
    for prop in props:
        path = str(prop.get("path", "")).strip()
        if not path:
            raise ValueError(f"shape '{shape_id}' property missing 'path'")
        sev = str(prop.get("severity", "violation")).lower()
        values = subj_preds.get(path, [])

        def add_v(constraint: str, msg: str, val: Any = None) -> None:
            violations.append({
                "focusNode": focus_node,
                "sourceShape": shape_id,
                "resultPath": path,
                "constraint": constraint,
                "value": val,
                "severity": sev,
                "message": msg,
            })

        if "minCount" in prop and len(values) < int(prop["minCount"]):
            add_v("minCount", f"expected at least {prop['minCount']} value(s), found {len(values)}")
        if "maxCount" in prop and len(values) > int(prop["maxCount"]):
            add_v("maxCount", f"expected at most {prop['maxCount']} value(s), found {len(values)}")

        for val in values:
            if "datatype" in prop and not _check_datatype(val, str(prop["datatype"])):
                add_v("datatype", f"value {val!r} does not match datatype '{prop['datatype']}'", val)
            if "class" in prop:
                req_cls = str(prop["class"])
                if req_cls not in classes_of.get(str(val), set()):
                    add_v("class", f"linked node '{val}' is not an instance of '{req_cls}'", val)
            if "pattern" in prop:
                if not re.search(str(prop["pattern"]), str(val)):
                    add_v("pattern", f"value {val!r} does not match pattern '{prop['pattern']}'", val)
            if "in" in prop and val not in prop["in"]:
                add_v("in", f"value {val!r} not in allowed set {prop['in']}", val)
            if "minLength" in prop and len(str(val)) < int(prop["minLength"]):
                add_v("minLength", f"length {len(str(val))} < minLength {prop['minLength']}", val)
            if "maxLength" in prop and len(str(val)) > int(prop["maxLength"]):
                add_v("maxLength", f"length {len(str(val))} > maxLength {prop['maxLength']}", val)
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                if "minInclusive" in prop and val < float(prop["minInclusive"]):
                    add_v("minInclusive", f"value {val} < minInclusive {prop['minInclusive']}", val)
                if "maxInclusive" in prop and val > float(prop["maxInclusive"]):
                    add_v("maxInclusive", f"value {val} > maxInclusive {prop['maxInclusive']}", val)
    return violations


def _tool_validate_graph(args: dict[str, Any]) -> dict[str, Any]:
    triples = _normalize_triples(args.get("triples"))
    shapes = args.get("shapes")
    if not isinstance(shapes, list):
        raise ValueError("shapes must be a list")
    by_subj, classes_of, nodes_of_class = _index_graph(triples, str(args.get("type_predicate", "")))

    violations: list[dict[str, Any]] = []
    nodes_checked: set[str] = set()
    for shape in shapes:
        target_cls = shape.get("targetClass")
        target_nodes = sorted(nodes_of_class.get(str(target_cls), set())) if target_cls else sorted(by_subj.keys())
        for node in target_nodes:
            nodes_checked.add(node)
            violations.extend(_validate_focus_node(node, shape, by_subj, classes_of))

    sev_counts = Counter(v["severity"] for v in violations)
    return {
        "conforms": sev_counts.get("violation", 0) == 0,
        "nodes_checked": len(nodes_checked),
        "violation_count": len(violations),
        "severity_counts": dict(sev_counts),
        "violations": violations,
    }


def _tool_validate_node(args: dict[str, Any]) -> dict[str, Any]:
    triples = _normalize_triples(args.get("triples"))
    focus_node = str(args.get("focus_node", "")).strip()
    shape = args.get("shape")
    if not focus_node or not isinstance(shape, dict):
        raise ValueError("focus_node (str) and shape (object) are required")
    by_subj, classes_of, _ = _index_graph(triples)
    violations = _validate_focus_node(focus_node, shape, by_subj, classes_of)
    return {
        "focus_node": focus_node,
        "conforms": not any(v["severity"] == "violation" for v in violations),
        "violation_count": len(violations),
        "violations": violations,
    }


def _tool_infer_shapes(args: dict[str, Any]) -> dict[str, Any]:
    triples = _normalize_triples(args.get("triples"))
    enum_cap = max(2, int(args.get("enum_max_distinct", 5)))
    by_subj, _, nodes_of_class = _index_graph(triples)

    inferred: list[dict[str, Any]] = []
    for cls_name in sorted(nodes_of_class.keys()):
        members = sorted(nodes_of_class[cls_name])
        all_preds = sorted({p for m in members for p in by_subj[m].keys() if p not in _TYPE_PREDS})
        props = []
        for pred in all_preds:
            counts = [len(by_subj[m].get(pred, [])) for m in members]
            vals = [v for m in members for v in by_subj[m].get(pred, [])]
            dtypes = {_infer_dtype(v) for v in vals}
            spec: dict[str, Any] = {
                "path": pred,
                "minCount": min(counts),
                "maxCount": max(counts),
            }
            if len(dtypes) == 1:
                spec["datatype"] = next(iter(dtypes))
            elif dtypes <= {"int", "float"}:
                spec["datatype"] = "number"
            distinct_vals = list(dict.fromkeys(vals))
            if 1 < len(distinct_vals) <= enum_cap and len(vals) > len(distinct_vals):
                spec["in"] = distinct_vals
            props.append(spec)
        inferred.append({"id": f"{cls_name}Shape", "targetClass": cls_name, "properties": props})
    return {"shape_count": len(inferred), "shapes": inferred}


def _tool_diff_reports(args: dict[str, Any]) -> dict[str, Any]:
    base = args.get("baseline_report")
    curr = args.get("current_report")
    if not isinstance(base, dict) or not isinstance(curr, dict):
        raise ValueError("baseline_report and current_report must be objects")

    def sig(v: dict[str, Any]) -> tuple[str, str, str, str]:
        return (str(v.get("focusNode")), str(v.get("resultPath")), str(v.get("constraint")), str(v.get("value")))

    base_map = {sig(v): v for v in base.get("violations", [])}
    curr_map = {sig(v): v for v in curr.get("violations", [])}
    added = [curr_map[k] for k in curr_map if k not in base_map]
    resolved = [base_map[k] for k in base_map if k not in curr_map]
    return {
        "baseline_count": len(base_map),
        "current_count": len(curr_map),
        "new_violations": added,
        "resolved_violations": resolved,
        "regressed": len(added) > 0,
    }


def _tool_audit_shape_coverage(args: dict[str, Any]) -> dict[str, Any]:
    triples = _normalize_triples(args.get("triples"))
    shapes = args.get("shapes")
    if not isinstance(shapes, list):
        raise ValueError("shapes must be a list")
    by_subj, _, nodes_of_class = _index_graph(triples)
    all_classes = set(nodes_of_class.keys())
    all_preds = {p for _, p, _ in triples if p not in _TYPE_PREDS}

    covered_classes = {str(s["targetClass"]) for s in shapes if s.get("targetClass") in all_classes}
    covered_preds = {str(p["path"]) for s in shapes for p in s.get("properties", []) if p.get("path")}
    covered_nodes = set()
    for s in shapes:
        tc = s.get("targetClass")
        if tc:
            covered_nodes.update(nodes_of_class.get(str(tc), set()))
        else:
            covered_nodes.update(by_subj.keys())

    class_cov = round(len(covered_classes) / float(max(1, len(all_classes))), 4) if all_classes else 1.0
    pred_cov = round(len(covered_preds & all_preds) / float(max(1, len(all_preds))), 4) if all_preds else 1.0
    node_cov = round(len(covered_nodes) / float(max(1, len(by_subj))), 4) if by_subj else 1.0
    return {
        "class_coverage": class_cov,
        "predicate_coverage": pred_cov,
        "node_coverage": node_cov,
        "uncovered_classes": sorted(all_classes - covered_classes),
        "uncovered_predicates": sorted(all_preds - covered_preds),
    }


_HANDLERS = {
    "validate_graph": _tool_validate_graph,
    "validate_node": _tool_validate_node,
    "infer_shapes": _tool_infer_shapes,
    "diff_reports": _tool_diff_reports,
    "audit_shape_coverage": _tool_audit_shape_coverage,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SHACL-Lite KG Shape Validator CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
