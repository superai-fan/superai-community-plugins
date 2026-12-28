"""Pure-Python SPARQL-lite triple-pattern query engine."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-kg-sparql-lite"

_SELECT_RE = re.compile(
    r"^\s*SELECT\s+(DISTINCT\s+)?(\*|\?[A-Za-z_]\w*(?:\s+\?[A-Za-z_]\w*)*)\s+WHERE\s*\{(.*)\}\s*(.*)$",
    re.IGNORECASE | re.DOTALL,
)
_ASK_RE = re.compile(r"^\s*ASK\s+(?:WHERE\s*)?\{(.*)\}\s*$", re.IGNORECASE | re.DOTALL)
_OPT_RE = re.compile(r"OPTIONAL\s*\{([^{}]*)\}", re.IGNORECASE)
_FILTER_RE = re.compile(r"FILTER\s*\(([^()]*|\([^()]*\))\)", re.IGNORECASE)
_ORDER_RE = re.compile(r"ORDER\s+BY\s+(?:(ASC|DESC)\s*\(\s*(\?[A-Za-z_]\w*)\s*\)|(\?[A-Za-z_]\w*))", re.IGNORECASE)
_LIMIT_RE = re.compile(r"LIMIT\s+(\d+)", re.IGNORECASE)
_OFFSET_RE = re.compile(r"OFFSET\s+(\d+)", re.IGNORECASE)
_TOKEN_RE = re.compile(r'"[^"]*"|\'[^\']*\'|\S+')

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "execute_query",
        "description": "Execute a SPARQL-lite SELECT query with WHERE, OPTIONAL, FILTER, ORDER BY, LIMIT, and OFFSET.",
        "parameters": {
            "type": "object",
            "properties": {
                "triples": {"type": "array", "description": "List of {s, p, o} dicts or [s, p, o] lists."},
                "query": {"type": "string"},
            },
            "required": ["triples", "query"],
        },
    },
    {
        "name": "ask_query",
        "description": "Evaluate a boolean ASK WHERE { ... } existence query against triples.",
        "parameters": {
            "type": "object",
            "properties": {
                "triples": {"type": "array"},
                "query": {"type": "string"},
            },
            "required": ["triples", "query"],
        },
    },
    {
        "name": "describe_entity",
        "description": "Return all outgoing and incoming triples connected to an entity.",
        "parameters": {
            "type": "object",
            "properties": {
                "triples": {"type": "array"},
                "entity": {"type": "string"},
            },
            "required": ["triples", "entity"],
        },
    },
    {
        "name": "explain_plan",
        "description": "Parse a SPARQL-lite query and show selectivity-ordered join plan.",
        "parameters": {
            "type": "object",
            "properties": {
                "triples": {"type": "array"},
                "query": {"type": "string"},
            },
            "required": ["triples", "query"],
        },
    },
    {
        "name": "graph_stats",
        "description": "Summarize unique subjects, predicates, objects, and predicate frequencies.",
        "parameters": {
            "type": "object",
            "properties": {
                "triples": {"type": "array"},
            },
            "required": ["triples"],
        },
    },
]


def _normalize_triples(raw: Any) -> list[tuple[Any, str, Any]]:
    if not isinstance(raw, list):
        raise ValueError("triples must be a list")
    out: list[tuple[Any, str, Any]] = []
    for idx, item in enumerate(raw):
        if isinstance(item, list) and len(item) == 3:
            s, p, o = item[0], str(item[1]), item[2]
        elif isinstance(item, dict):
            s = item.get("s", item.get("subject"))
            p = item.get("p", item.get("predicate"))
            o = item.get("o", item.get("object"))
            if s is None or p is None or o is None:
                raise ValueError(f"triples[{idx}] missing s, p, or o")
            p = str(p)
        else:
            raise ValueError(f"triples[{idx}] must be [s, p, o] or {{s, p, o}}")
        out.append((s, p, o))
    return out


def _strip_quotes(token: str) -> str:
    if len(token) >= 2 and token[0] == token[-1] and token[0] in ("'", '"'):
        return token[1:-1]
    return token


def _parse_term(token: str) -> Any:
    if token.startswith("?"):
        return token
    if len(token) >= 2 and token[0] == token[-1] and token[0] in ("'", '"'):
        return token[1:-1]
    try:
        return int(token)
    except ValueError:
        try:
            return float(token)
        except ValueError:
            return token


def _parse_patterns(block: str) -> list[tuple[Any, Any, Any]]:
    patterns: list[tuple[Any, Any, Any]] = []
    for stmt in block.split("."):
        s_clean = stmt.strip()
        if not s_clean:
            continue
        toks = _TOKEN_RE.findall(s_clean)
        if len(toks) != 3:
            raise ValueError(f"invalid triple pattern: '{s_clean}'")
        patterns.append((_parse_term(toks[0]), _parse_term(toks[1]), _parse_term(toks[2])))
    return patterns


def _extract_filters(body: str) -> tuple[str, list[str]]:
    filters: list[str] = []
    out_parts: list[str] = []
    pos = 0
    pattern = re.compile(r"FILTER\s*\(", re.IGNORECASE)
    while pos < len(body):
        match = pattern.search(body, pos)
        if not match:
            out_parts.append(body[pos:])
            break
        out_parts.append(body[pos:match.start()])
        start_expr = match.end()
        depth = 1
        idx = start_expr
        in_quote: str | None = None
        while idx < len(body) and depth > 0:
            ch = body[idx]
            if in_quote:
                if ch == in_quote:
                    in_quote = None
            elif ch in ("'", '"'):
                in_quote = ch
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            idx += 1
        if depth != 0:
            raise ValueError("unbalanced parentheses in FILTER expression")
        filters.append(body[start_expr:idx - 1].strip())
        out_parts.append(" ")
        pos = idx
    return "".join(out_parts), filters


def _parse_where_body(body: str) -> tuple[list[tuple[Any, Any, Any]], list[list[tuple[Any, Any, Any]]], list[str]]:
    optionals: list[list[tuple[Any, Any, Any]]] = []

    def _opt_sub(match: re.Match[str]) -> str:
        optionals.append(_parse_patterns(match.group(1)))
        return " "

    cleaned = _OPT_RE.sub(_opt_sub, body)
    cleaned, filters = _extract_filters(cleaned)
    mandatory = _parse_patterns(cleaned)
    return mandatory, optionals, filters


def _parse_query(query: str) -> dict[str, Any]:
    m_sel = _SELECT_RE.match(query)
    if not m_sel:
        raise ValueError("query must match SELECT [DISTINCT] <vars|*> WHERE { ... } [ORDER BY ...] [LIMIT ...] [OFFSET ...]")
    distinct = bool(m_sel.group(1))
    var_str = m_sel.group(2).strip()
    select_vars = ["*"] if var_str == "*" else var_str.split()
    mandatory, optionals, filters = _parse_where_body(m_sel.group(3))
    tail = m_sel.group(4)

    order_var: str | None = None
    order_desc = False
    m_ord = _ORDER_RE.search(tail)
    if m_ord:
        if m_ord.group(2):
            order_desc = m_ord.group(1).upper() == "DESC"
            order_var = m_ord.group(2)
        else:
            order_var = m_ord.group(3)
    m_lim = _LIMIT_RE.search(tail)
    m_off = _OFFSET_RE.search(tail)
    return {
        "distinct": distinct,
        "select_vars": select_vars,
        "mandatory": mandatory,
        "optionals": optionals,
        "filters": filters,
        "order_var": order_var,
        "order_desc": order_desc,
        "limit": int(m_lim.group(1)) if m_lim else None,
        "offset": int(m_off.group(1)) if m_off else 0,
    }


def _match_value(pat_term: Any, actual: Any, binding: dict[str, Any]) -> tuple[bool, dict[str, Any] | None]:
    if isinstance(pat_term, str) and pat_term.startswith("?"):
        if pat_term in binding:
            return (binding[pat_term] == actual), binding
        nxt = dict(binding)
        nxt[pat_term] = actual
        return True, nxt
    return (str(pat_term) == str(actual) if not isinstance(actual, (int, float)) else pat_term == actual), binding


def _order_by_selectivity(
    patterns: list[tuple[Any, Any, Any]],
    pred_counts: Counter[str],
) -> list[tuple[Any, Any, Any]]:
    def key_fn(pat: tuple[Any, Any, Any]) -> tuple[int, int]:
        consts = sum(1 for t in pat if not (isinstance(t, str) and t.startswith("?")))
        p_term = pat[1]
        est = pred_counts.get(str(p_term), 10**6) if not (isinstance(p_term, str) and p_term.startswith("?")) else 10**7
        return (-consts, est)

    return sorted(patterns, key=key_fn)


def _join_patterns(
    triples: list[tuple[Any, str, Any]],
    patterns: list[tuple[Any, Any, Any]],
    seed_bindings: list[dict[str, Any]],
    pred_index: dict[str, list[tuple[Any, str, Any]]],
) -> list[dict[str, Any]]:
    current = list(seed_bindings)
    for pat in patterns:
        ps, pp, po = pat
        is_p_const = not (isinstance(pp, str) and pp.startswith("?"))
        candidate_triples = pred_index.get(str(pp), []) if is_p_const else triples
        nxt_bindings: list[dict[str, Any]] = []
        for b in current:
            for ts, tp, to in candidate_triples:
                ok_s, b1 = _match_value(ps, ts, b)
                if not ok_s or b1 is None:
                    continue
                ok_p, b2 = _match_value(pp, tp, b1)
                if not ok_p or b2 is None:
                    continue
                ok_o, b3 = _match_value(po, to, b2)
                if ok_o and b3 is not None:
                    nxt_bindings.append(b3)
        current = nxt_bindings
        if not current:
            break
    return current


def _resolve_operand(expr: str, binding: dict[str, Any]) -> Any:
    tok = expr.strip()
    if tok.startswith("?"):
        return binding.get(tok)
    return _parse_term(tok)


def _eval_atomic_filter(expr: str, binding: dict[str, Any]) -> bool:
    e = expr.strip()
    m_bound = re.match(r"^(!?)\s*BOUND\s*\(\s*(\?[A-Za-z_]\w*)\s*\)$", e, re.IGNORECASE)
    if m_bound:
        present = m_bound.group(2) in binding and binding[m_bound.group(2)] is not None
        return (not present) if m_bound.group(1) == "!" else present

    m_contains = re.match(r"^CONTAINS\s*\(\s*(\?[A-Za-z_]\w*)\s*,\s*(['\"].*['\"])\s*\)$", e, re.IGNORECASE)
    if m_contains:
        val = binding.get(m_contains.group(1))
        needle = _strip_quotes(m_contains.group(2))
        return val is not None and needle.lower() in str(val).lower()

    m_regex = re.match(r"^REGEX\s*\(\s*(\?[A-Za-z_]\w*)\s*,\s*(['\"].*['\"])\s*\)$", e, re.IGNORECASE)
    if m_regex:
        val = binding.get(m_regex.group(1))
        pat = _strip_quotes(m_regex.group(2))
        return val is not None and bool(re.search(pat, str(val)))

    for op in ("!=", "<=", ">=", "=", "<", ">"):
        if op in e:
            left_s, right_s = e.split(op, 1)
            lv = _resolve_operand(left_s, binding)
            rv = _resolve_operand(right_s, binding)
            if lv is None or rv is None:
                return False
            if op == "=":
                return lv == rv
            if op == "!=":
                return lv != rv
            try:
                lf, rf = float(lv), float(rv)
                if op == "<":
                    return lf < rf
                if op == "<=":
                    return lf <= rf
                if op == ">":
                    return lf > rf
                return lf >= rf
            except (ValueError, TypeError):
                ls, rs = str(lv), str(rv)
                if op == "<":
                    return ls < rs
                if op == "<=":
                    return ls <= rs
                if op == ">":
                    return ls > rs
                return ls >= rs
    raise ValueError(f"unsupported filter expression: '{e}'")


def _eval_filter(expr: str, binding: dict[str, Any]) -> bool:
    for or_part in expr.split("||"):
        and_parts = or_part.split("&&")
        if all(_eval_atomic_filter(part, binding) for part in and_parts):
            return True
    return False


def _index_triples(triples: list[tuple[Any, str, Any]]) -> tuple[dict[str, list[tuple[Any, str, Any]]], Counter[str]]:
    pred_idx: dict[str, list[tuple[Any, str, Any]]] = defaultdict(list)
    counts: Counter[str] = Counter()
    for t in triples:
        pred_idx[t[1]].append(t)
        counts[t[1]] += 1
    return pred_idx, counts


def _tool_execute_query(args: dict[str, Any]) -> dict[str, Any]:
    triples = _normalize_triples(args.get("triples"))
    query = str(args.get("query", ""))
    parsed = _parse_query(query)
    pred_idx, pred_counts = _index_triples(triples)

    ordered_mand = _order_by_selectivity(parsed["mandatory"], pred_counts)
    bindings = _join_patterns(triples, ordered_mand, [{}], pred_idx)

    for opt_block in parsed["optionals"]:
        ordered_opt = _order_by_selectivity(opt_block, pred_counts)
        expanded: list[dict[str, Any]] = []
        for b in bindings:
            matches = _join_patterns(triples, ordered_opt, [b], pred_idx)
            expanded.extend(matches if matches else [b])
        bindings = expanded

    for f_expr in parsed["filters"]:
        bindings = [b for b in bindings if _eval_filter(f_expr, b)]

    if parsed["order_var"]:
        ovar = parsed["order_var"]

        def sort_key(row: dict[str, Any]) -> tuple[int, Any]:
            val = row.get(ovar)
            if val is None:
                return (1, "")
            if isinstance(val, (int, float)):
                return (0, float(val))
            return (0, str(val))

        bindings.sort(key=sort_key, reverse=parsed["order_desc"])

    sel = parsed["select_vars"]
    if sel == ["*"]:
        out_vars = sorted({k for b in bindings for k in b.keys()})
    else:
        out_vars = sel
    projected = [{v.lstrip("?"): b.get(v) for v in out_vars} for b in bindings]

    if parsed["distinct"]:
        deduped: list[dict[str, Any]] = []
        seen: set[str] = set()
        for row in projected:
            sig = json.dumps(row, sort_keys=True, ensure_ascii=False)
            if sig not in seen:
                seen.add(sig)
                deduped.append(row)
        projected = deduped

    offset = parsed["offset"]
    limit = parsed["limit"]
    sliced = projected[offset:] if limit is None else projected[offset:offset + limit]
    return {
        "variables": [v.lstrip("?") for v in out_vars],
        "total_matched": len(projected),
        "returned_count": len(sliced),
        "rows": sliced,
    }


def _tool_ask_query(args: dict[str, Any]) -> dict[str, Any]:
    triples = _normalize_triples(args.get("triples"))
    query = str(args.get("query", ""))
    m_ask = _ASK_RE.match(query)
    if not m_ask:
        raise ValueError("query must match ASK WHERE { ... }")
    mandatory, optionals, filters = _parse_where_body(m_ask.group(1))
    pred_idx, pred_counts = _index_triples(triples)
    bindings = _join_patterns(triples, _order_by_selectivity(mandatory, pred_counts), [{}], pred_idx)
    for opt_block in optionals:
        expanded = []
        for b in bindings:
            ms = _join_patterns(triples, opt_block, [b], pred_idx)
            expanded.extend(ms if ms else [b])
        bindings = expanded
    for f_expr in filters:
        bindings = [b for b in bindings if _eval_filter(f_expr, b)]
    return {"result": len(bindings) > 0, "witness_count": len(bindings)}


def _tool_describe_entity(args: dict[str, Any]) -> dict[str, Any]:
    triples = _normalize_triples(args.get("triples"))
    entity = str(args.get("entity", "")).strip()
    if not entity:
        raise ValueError("entity must be non-empty")
    outgoing = [{"p": p, "o": o} for s, p, o in triples if str(s) == entity]
    incoming = [{"s": s, "p": p} for s, p, o in triples if str(o) == entity]
    return {
        "entity": entity,
        "out_degree": len(outgoing),
        "in_degree": len(incoming),
        "outgoing": outgoing,
        "incoming": incoming,
    }


def _tool_explain_plan(args: dict[str, Any]) -> dict[str, Any]:
    triples = _normalize_triples(args.get("triples"))
    parsed = _parse_query(str(args.get("query", "")))
    _, pred_counts = _index_triples(triples)
    ordered = _order_by_selectivity(parsed["mandatory"], pred_counts)
    steps = []
    for idx, pat in enumerate(ordered, 1):
        p_term = pat[1]
        is_const_p = not (isinstance(p_term, str) and p_term.startswith("?"))
        est = pred_counts.get(str(p_term), 0) if is_const_p else len(triples)
        steps.append({"step": idx, "pattern": list(pat), "estimated_candidates": est})
    return {
        "select_vars": parsed["select_vars"],
        "distinct": parsed["distinct"],
        "optional_blocks": len(parsed["optionals"]),
        "filter_count": len(parsed["filters"]),
        "join_plan": steps,
    }


def _tool_graph_stats(args: dict[str, Any]) -> dict[str, Any]:
    triples = _normalize_triples(args.get("triples"))
    subjects = {str(s) for s, _, _ in triples}
    predicates = Counter(p for _, p, _ in triples)
    objects = {str(o) for _, _, o in triples}
    entities = subjects | objects
    return {
        "triple_count": len(triples),
        "unique_subjects": len(subjects),
        "unique_predicates": len(predicates),
        "unique_objects": len(objects),
        "total_unique_nodes": len(entities),
        "predicate_frequencies": dict(predicates.most_common()),
    }


_HANDLERS = {
    "execute_query": _tool_execute_query,
    "ask_query": _tool_ask_query,
    "describe_entity": _tool_describe_entity,
    "explain_plan": _tool_explain_plan,
    "graph_stats": _tool_graph_stats,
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
    parser = argparse.ArgumentParser(description="SPARQL-Lite KG Query Engine CLI")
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
