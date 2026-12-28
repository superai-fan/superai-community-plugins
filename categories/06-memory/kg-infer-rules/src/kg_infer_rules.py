"""Pure-Python Datalog-lite forward-chaining KG rule engine with provenance."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-kg-infer-rules"

Triple = tuple[str, str, str]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "materialize_rules",
        "description": "Derive new triples to fixpoint using ontology axioms and custom Datalog-lite Horn rules.",
        "parameters": {
            "type": "object",
            "properties": {
                "facts": {"type": "array"},
                "axioms": {"type": "array", "default": []},
                "rules": {"type": "array", "default": []},
                "max_iterations": {"type": "integer", "default": 20},
                "max_derived": {"type": "integer", "default": 2000},
            },
            "required": ["facts"],
        },
    },
    {
        "name": "explain_derivation",
        "description": "Return the recursive provenance proof tree explaining a target asserted or derived triple.",
        "parameters": {
            "type": "object",
            "properties": {
                "facts": {"type": "array"},
                "axioms": {"type": "array", "default": []},
                "rules": {"type": "array", "default": []},
                "target": {"type": "array"},
            },
            "required": ["facts", "target"],
        },
    },
    {
        "name": "check_entailment",
        "description": "Check whether each query triple is asserted, derived, or not entailed.",
        "parameters": {
            "type": "object",
            "properties": {
                "facts": {"type": "array"},
                "axioms": {"type": "array", "default": []},
                "rules": {"type": "array", "default": []},
                "queries": {"type": "array"},
            },
            "required": ["facts", "queries"],
        },
    },
    {
        "name": "audit_rules",
        "description": "Audit rules for range-restriction violations, duplicate definitions, and tautologies.",
        "parameters": {
            "type": "object",
            "properties": {
                "axioms": {"type": "array", "default": []},
                "rules": {"type": "array", "default": []},
            },
        },
    },
    {
        "name": "diff_closure",
        "description": "Compare base facts versus materialized closure size, expansion ratio, and per-rule counts.",
        "parameters": {
            "type": "object",
            "properties": {
                "facts": {"type": "array"},
                "axioms": {"type": "array", "default": []},
                "rules": {"type": "array", "default": []},
            },
            "required": ["facts"],
        },
    },
]


def _norm_triple(raw: Any, label: str = "triple") -> Triple:
    if isinstance(raw, list) and len(raw) == 3:
        return (str(raw[0]).strip(), str(raw[1]).strip(), str(raw[2]).strip())
    if isinstance(raw, dict):
        s = str(raw.get("s", raw.get("subject", ""))).strip()
        p = str(raw.get("p", raw.get("predicate", ""))).strip()
        o = str(raw.get("o", raw.get("object", ""))).strip()
        if s and p and o:
            return (s, p, o)
    raise ValueError(f"{label} must be [s, p, o] or {{s, p, o}}")


def _is_var(term: str) -> bool:
    return term.startswith("?")


def _compile_axioms(axioms_raw: Any) -> list[dict[str, Any]]:
    if not isinstance(axioms_raw, list):
        raise ValueError("axioms must be a list")
    compiled: list[dict[str, Any]] = []
    for idx, ax in enumerate(axioms_raw):
        if not isinstance(ax, dict):
            raise ValueError(f"axioms[{idx}] must be an object")
        kind = str(ax.get("type", "")).lower()
        if kind == "transitive":
            pred = str(ax["predicate"]).strip()
            compiled.append({
                "id": str(ax.get("id", f"ax_trans_{pred}")),
                "head": ("?x", pred, "?z"),
                "body": [("?x", pred, "?y"), ("?y", pred, "?z")],
            })
        elif kind == "symmetric":
            pred = str(ax["predicate"]).strip()
            compiled.append({
                "id": str(ax.get("id", f"ax_sym_{pred}")),
                "head": ("?y", pred, "?x"),
                "body": [("?x", pred, "?y")],
            })
        elif kind == "inverse":
            pred = str(ax["predicate"]).strip()
            inv = str(ax["inverse"]).strip()
            compiled.append({
                "id": str(ax.get("id", f"ax_inv_{pred}_{inv}")),
                "head": ("?y", inv, "?x"),
                "body": [("?x", pred, "?y")],
            })
            compiled.append({
                "id": str(ax.get("id", f"ax_inv_{inv}_{pred}")),
                "head": ("?y", pred, "?x"),
                "body": [("?x", inv, "?y")],
            })
        elif kind == "subproperty":
            sub_p = str(ax["sub"]).strip()
            sup_p = str(ax["super"]).strip()
            compiled.append({
                "id": str(ax.get("id", f"ax_subp_{sub_p}_{sup_p}")),
                "head": ("?x", sup_p, "?y"),
                "body": [("?x", sub_p, "?y")],
            })
        elif kind == "subclass":
            pred = str(ax.get("type_predicate", "rdf_type")).strip()
            sub_rel = str(ax.get("subclass_predicate", "subclass_of")).strip()
            compiled.append({
                "id": str(ax.get("id", f"ax_subclass_{idx}")),
                "head": ("?x", pred, "?c2"),
                "body": [("?x", pred, "?c1"), ("?c1", sub_rel, "?c2")],
            })
        else:
            raise ValueError(f"unsupported axiom type: '{kind}'")
    return compiled


def _compile_rules(rules_raw: Any) -> list[dict[str, Any]]:
    if not isinstance(rules_raw, list):
        raise ValueError("rules must be a list")
    compiled: list[dict[str, Any]] = []
    for idx, r in enumerate(rules_raw):
        if not isinstance(r, dict):
            raise ValueError(f"rules[{idx}] must be an object")
        head = _norm_triple(r.get("head"), f"rules[{idx}].head")
        body_raw = r.get("body")
        if not isinstance(body_raw, list) or not body_raw:
            raise ValueError(f"rules[{idx}].body must be a non-empty list")
        body = [_norm_triple(b, f"rules[{idx}].body[{bi}]") for bi, b in enumerate(body_raw)]
        compiled.append({"id": str(r.get("id", f"rule_{idx}")), "head": head, "body": body})
    return compiled


def _match_atom(atom: Triple, fact: Triple, binding: dict[str, str]) -> dict[str, str] | None:
    nxt = dict(binding)
    for pt, fv in zip(atom, fact):
        if _is_var(pt):
            if pt in nxt:
                if nxt[pt] != fv:
                    return None
            else:
                nxt[pt] = fv
        elif pt != fv:
            return None
    return nxt


def _eval_rule_body(
    body: list[Triple],
    pred_index: dict[str, list[Triple]],
    all_facts: list[Triple],
) -> list[tuple[dict[str, str], list[Triple]]]:
    states: list[tuple[dict[str, str], list[Triple]]] = [({}, [])]
    for atom in body:
        cands = all_facts if _is_var(atom[1]) else pred_index.get(atom[1], [])
        nxt_states: list[tuple[dict[str, str], list[Triple]]] = []
        for binding, support in states:
            for fact in cands:
                nb = _match_atom(atom, fact, binding)
                if nb is not None:
                    nxt_states.append((nb, support + [fact]))
        states = nxt_states
        if not states:
            break
    return states


def _materialize(
    base_facts: list[Triple],
    all_rules: list[dict[str, Any]],
    max_iterations: int = 20,
    max_derived: int = 2000,
) -> dict[str, Any]:
    fact_set: set[Triple] = set(base_facts)
    fact_list: list[Triple] = sorted(fact_set)
    pred_index: dict[str, list[Triple]] = defaultdict(list)
    provenance: dict[Triple, dict[str, Any]] = {}
    for f in fact_list:
        pred_index[f[1]].append(f)
        provenance[f] = {"kind": "base", "rule": None, "support": []}

    derived_list: list[Triple] = []
    iterations = 0
    capped = False
    by_rule: Counter[str] = Counter()

    for it in range(1, max(1, max_iterations) + 1):
        iterations = it
        new_entries: list[tuple[Triple, str, list[Triple]]] = []
        seen_new: set[Triple] = set()
        for rule in all_rules:
            head = rule["head"]
            for binding, support in _eval_rule_body(rule["body"], pred_index, fact_list):
                if any(_is_var(t) and t not in binding for t in head):
                    continue
                inst: Triple = (
                    binding[head[0]] if _is_var(head[0]) else head[0],
                    binding[head[1]] if _is_var(head[1]) else head[1],
                    binding[head[2]] if _is_var(head[2]) else head[2],
                )
                if inst not in fact_set and inst not in seen_new:
                    seen_new.add(inst)
                    new_entries.append((inst, rule["id"], support))
                    if len(derived_list) + len(new_entries) >= max_derived:
                        capped = True
                        break
            if capped:
                break
        if not new_entries:
            break
        for inst, rid, support in new_entries:
            fact_set.add(inst)
            fact_list.append(inst)
            pred_index[inst[1]].append(inst)
            derived_list.append(inst)
            by_rule[rid] += 1
            provenance[inst] = {"kind": "derived", "rule": rid, "support": support, "iteration": it}
        if capped:
            break

    return {
        "base_count": len(set(base_facts)),
        "derived_count": len(derived_list),
        "total_count": len(fact_set),
        "iterations": iterations,
        "converged": not capped,
        "derived_by_rule": dict(by_rule.most_common()),
        "derived_triples": [list(t) for t in derived_list],
        "_provenance": provenance,
        "_fact_set": fact_set,
    }


def _build_proof_tree(triple: Triple, provenance: dict[Triple, dict[str, Any]], seen: set[Triple]) -> dict[str, Any]:
    info = provenance.get(triple)
    if info is None:
        return {"triple": list(triple), "kind": "unknown"}
    if info["kind"] == "base" or triple in seen:
        return {"triple": list(triple), "kind": "base"}
    next_seen = seen | {triple}
    return {
        "triple": list(triple),
        "kind": "derived",
        "rule": info["rule"],
        "iteration": info.get("iteration"),
        "support": [_build_proof_tree(st, provenance, next_seen) for st in info["support"]],
    }


def _prepare_rules(args: dict[str, Any]) -> list[dict[str, Any]]:
    return _compile_axioms(args.get("axioms", [])) + _compile_rules(args.get("rules", []))


def _tool_materialize_rules(args: dict[str, Any]) -> dict[str, Any]:
    raw_facts = args.get("facts")
    if not isinstance(raw_facts, list):
        raise ValueError("facts must be a list")
    base = [_norm_triple(f, f"facts[{i}]") for i, f in enumerate(raw_facts)]
    rules = _prepare_rules(args)
    res = _materialize(
        base,
        rules,
        max_iterations=int(args.get("max_iterations", 20)),
        max_derived=int(args.get("max_derived", 2000)),
    )
    res.pop("_provenance", None)
    res.pop("_fact_set", None)
    return res


def _tool_explain_derivation(args: dict[str, Any]) -> dict[str, Any]:
    base = [_norm_triple(f, f"facts[{i}]") for i, f in enumerate(args.get("facts", []))]
    target = _norm_triple(args.get("target"), "target")
    rules = _prepare_rules(args)
    res = _materialize(base, rules)
    entailed = target in res["_fact_set"]
    proof = _build_proof_tree(target, res["_provenance"], set()) if entailed else None
    return {"target": list(target), "entailed": entailed, "proof": proof}


def _tool_check_entailment(args: dict[str, Any]) -> dict[str, Any]:
    base = [_norm_triple(f, f"facts[{i}]") for i, f in enumerate(args.get("facts", []))]
    queries = args.get("queries")
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    rules = _prepare_rules(args)
    res = _materialize(base, rules)
    out = []
    for i, q_raw in enumerate(queries):
        qt = _norm_triple(q_raw, f"queries[{i}]")
        info = res["_provenance"].get(qt)
        out.append({
            "query": list(qt),
            "entailed": info is not None,
            "status": info["kind"] if info else "not_entailed",
            "rule": info["rule"] if info else None,
        })
    return {"query_count": len(out), "entailed_count": sum(1 for r in out if r["entailed"]), "results": out}


def _tool_audit_rules(args: dict[str, Any]) -> dict[str, Any]:
    rules = _prepare_rules(args)
    issues: list[dict[str, Any]] = []
    seen_sigs: set[tuple[Triple, tuple[Triple, ...]]] = set()
    for r in rules:
        head_vars = {t for t in r["head"] if _is_var(t)}
        body_vars = {t for atom in r["body"] for t in atom if _is_var(t)}
        unbound = sorted(head_vars - body_vars)
        if unbound:
            issues.append({"rule_id": r["id"], "type": "range_restriction_violation", "detail": f"unbound head vars: {unbound}"})
        if r["head"] in r["body"]:
            issues.append({"rule_id": r["id"], "type": "tautology", "detail": "rule head already appears in body"})
        sig = (r["head"], tuple(sorted(r["body"])))
        if sig in seen_sigs:
            issues.append({"rule_id": r["id"], "type": "duplicate_rule", "detail": "identical rule signature already defined"})
        seen_sigs.add(sig)
    return {"rule_count": len(rules), "issue_count": len(issues), "safe": len(issues) == 0, "issues": issues}


def _tool_diff_closure(args: dict[str, Any]) -> dict[str, Any]:
    base = [_norm_triple(f, f"facts[{i}]") for i, f in enumerate(args.get("facts", []))]
    rules = _prepare_rules(args)
    res = _materialize(base, rules)
    base_n = res["base_count"]
    ratio = round(res["total_count"] / float(max(1, base_n)), 4)
    return {
        "base_count": base_n,
        "derived_count": res["derived_count"],
        "closure_count": res["total_count"],
        "expansion_ratio": ratio,
        "iterations": res["iterations"],
        "derived_by_rule": res["derived_by_rule"],
    }


_HANDLERS = {
    "materialize_rules": _tool_materialize_rules,
    "explain_derivation": _tool_explain_derivation,
    "check_entailment": _tool_check_entailment,
    "audit_rules": _tool_audit_rules,
    "diff_closure": _tool_diff_closure,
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
    parser = argparse.ArgumentParser(description="KG Datalog Inference Engine CLI")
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
