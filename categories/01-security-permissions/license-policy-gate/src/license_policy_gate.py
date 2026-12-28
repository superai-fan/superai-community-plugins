"""Pure-stdlib SPDX expression parser, compatibility evaluator, and policy gate."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-license-policy-gate"

_PERMISSIVE = frozenset({
    "MIT", "MIT-0", "0BSD", "APACHE-2.0", "BSD-2-CLAUSE", "BSD-3-CLAUSE", "ISC",
    "UNLICENSE", "CC0-1.0", "ZLIB", "BSL-1.0", "PSF-2.0", "PYTHON-2.0",
    "ARTISTIC-2.0", "BLUEOAK-1.0.0", "WTFPL", "CC-BY-4.0",
})
_WEAK_COPYLEFT = frozenset({
    "LGPL-2.0-ONLY", "LGPL-2.0-OR-LATER", "LGPL-2.1-ONLY", "LGPL-2.1-OR-LATER",
    "LGPL-3.0-ONLY", "LGPL-3.0-OR-LATER", "MPL-2.0", "EPL-1.0", "EPL-2.0",
    "CDDL-1.0", "CDDL-1.1", "CC-BY-SA-4.0",
})
_STRONG_COPYLEFT = frozenset({
    "GPL-2.0-ONLY", "GPL-2.0-OR-LATER", "GPL-2.0", "GPL-3.0-ONLY",
    "GPL-3.0-OR-LATER", "GPL-3.0", "EUPL-1.2", "CPAL-1.0",
})
_NETWORK_COPYLEFT = frozenset({
    "AGPL-3.0-ONLY", "AGPL-3.0-OR-LATER", "AGPL-3.0", "SSPL-1.0",
})
_PROPRIETARY = frozenset({"PROPRIETARY", "COMMERCIAL", "UNLICENSED"})
_RELAXING_EXCEPTIONS = frozenset({
    "CLASSPATH-EXCEPTION-2.0", "GCC-EXCEPTION-3.1", "LLVM-EXCEPTION",
    "OPENJDK-ASSEMBLY-EXCEPTION-1.0", "SWIFT-EXCEPTION", "FONT-EXCEPTION-2.0",
})
_PATENT_LICENSES = frozenset({"APACHE-2.0", "MPL-2.0", "EPL-2.0", "GPL-3.0-ONLY", "GPL-3.0-OR-LATER", "AGPL-3.0-ONLY"})
_RISK_ORDER = {
    "permissive": 1,
    "weak_copyleft": 2,
    "strong_copyleft": 3,
    "network_copyleft": 4,
    "unknown": 4,
    "proprietary": 5,
}
_TOKEN_RE = re.compile(r"\(|\)|[A-Za-z0-9.+_-]+")

_TARGET_MODELS: dict[str, dict[str, Any]] = {
    "saas": {"allowed": {"permissive", "weak_copyleft", "strong_copyleft"}, "review": {"network_copyleft", "unknown"}, "denied": {"proprietary"}},
    "binary_closed": {"allowed": {"permissive"}, "review": {"weak_copyleft"}, "denied": {"strong_copyleft", "network_copyleft", "proprietary"}},
    "open_source_mit": {"allowed": {"permissive"}, "review": {"weak_copyleft"}, "denied": {"strong_copyleft", "network_copyleft", "proprietary"}},
    "open_source_apache2": {"allowed": {"permissive"}, "review": {"weak_copyleft"}, "denied": {"strong_copyleft", "network_copyleft", "proprietary"}},
    "open_source_gpl3": {"allowed": {"permissive", "weak_copyleft", "strong_copyleft"}, "review": {"unknown"}, "denied": {"proprietary", "network_copyleft"}},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_spdx_expression",
        "description": "Parse an SPDX license expression with AND/OR/WITH and parentheses into an AST.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string"},
            },
            "required": ["expression"],
        },
    },
    {
        "name": "classify_license_expr",
        "description": "Classify an SPDX expression into copyleft risk tiers and obligation flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string"},
            },
            "required": ["expression"],
        },
    },
    {
        "name": "check_distribution_compatibility",
        "description": "Check SPDX expression compatibility against a target distribution model.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string"},
                "target_model": {"type": "string", "enum": ["saas", "binary_closed", "open_source_mit", "open_source_apache2", "open_source_gpl3"]},
            },
            "required": ["expression", "target_model"],
        },
    },
    {
        "name": "evaluate_policy_gate",
        "description": "Evaluate a list of packages against distribution, allow, and deny policies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "packages": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
            },
            "required": ["packages"],
        },
    },
    {
        "name": "generate_attribution_matrix",
        "description": "Generate notice, source-disclosure, and patent obligation matrix for packages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "packages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["packages"],
        },
    },
]


class _SpdxParser:
    def __init__(self, tokens: list[str]) -> None:
        self.tokens = tokens
        self.pos = 0

    def peek(self) -> str | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def consume(self) -> str:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse(self) -> dict[str, Any]:
        node = self.parse_or()
        if self.pos != len(self.tokens):
            raise ValueError(f"Unexpected token '{self.tokens[self.pos]}' in SPDX expression")
        return node

    def parse_or(self) -> dict[str, Any]:
        left = self.parse_and()
        while (tok := self.peek()) is not None and tok.upper() == "OR":
            self.consume()
            right = self.parse_and()
            left = {"type": "or", "left": left, "right": right}
        return left

    def parse_and(self) -> dict[str, Any]:
        left = self.parse_with()
        while (tok := self.peek()) is not None and tok.upper() == "AND":
            self.consume()
            right = self.parse_with()
            left = {"type": "and", "left": left, "right": right}
        return left

    def parse_with(self) -> dict[str, Any]:
        node = self.parse_primary()
        if (tok := self.peek()) is not None and tok.upper() == "WITH":
            self.consume()
            exc_tok = self.peek()
            if exc_tok is None or exc_tok in ("(", ")") or exc_tok.upper() in ("AND", "OR", "WITH"):
                raise ValueError("Expected exception identifier after WITH")
            self.consume()
            return {"type": "with", "license": node, "exception": exc_tok}
        return node

    def parse_primary(self) -> dict[str, Any]:
        tok = self.peek()
        if tok is None:
            raise ValueError("Unexpected end of SPDX expression")
        if tok == "(":
            self.consume()
            inner = self.parse_or()
            if self.peek() != ")":
                raise ValueError("Unclosed parenthesis in SPDX expression")
            self.consume()
            return inner
        if tok == ")" or tok.upper() in ("AND", "OR", "WITH"):
            raise ValueError(f"Unexpected operator '{tok}' in SPDX expression")
        self.consume()
        return {"type": "license", "id": tok}


def _collect_leaves(node: dict[str, Any]) -> list[str]:
    ntype = node["type"]
    if ntype == "license":
        return [node["id"]]
    if ntype == "with":
        return _collect_leaves(node["license"])
    return _collect_leaves(node["left"]) + _collect_leaves(node["right"])


def parse_spdx_expression(expression: str) -> dict[str, Any]:
    """Parse an SPDX expression string into an AST and list of leaf license IDs."""
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("expression must be a non-empty string")
    raw = expression.strip()
    tokens = _TOKEN_RE.findall(raw)
    rebuilt = " ".join(tokens)
    if not tokens:
        raise ValueError("No valid SPDX tokens found")
    # Reject stray unsupported punctuation outside identifier chars and parens
    if re.search(r"[^A-Za-z0-9.+_\-\s()]", raw):
        raise ValueError(f"Unsupported character in SPDX expression: {raw}")
    ast = _SpdxParser(tokens).parse()
    leaves = list(dict.fromkeys(_collect_leaves(ast)))
    return {
        "expression": raw,
        "token_count": len(tokens),
        "normalized_tokens": rebuilt,
        "leaf_licenses": leaves,
        "ast": ast,
    }


def _classify_single_license(lic_id: str, exception: str | None = None) -> str:
    up = lic_id.strip().upper().rstrip("+")
    if up in ("NONE", "NOASSERTION", "UNKNOWN"):
        return "unknown"
    if up in _PERMISSIVE:
        return "permissive"
    if up in _WEAK_COPYLEFT:
        return "weak_copyleft"
    if up in _STRONG_COPYLEFT:
        if exception and exception.strip().upper() in _RELAXING_EXCEPTIONS:
            return "weak_copyleft"
        return "strong_copyleft"
    if up in _NETWORK_COPYLEFT:
        return "network_copyleft"
    if up in _PROPRIETARY:
        return "proprietary"
    return "unknown"


def _eval_category(node: dict[str, Any]) -> tuple[str, str]:
    ntype = node["type"]
    if ntype == "license":
        return _classify_single_license(node["id"]), node["id"]
    if ntype == "with":
        base = node["license"]
        if base["type"] == "license":
            cat = _classify_single_license(base["id"], exception=node["exception"])
            return cat, f"{base['id']} WITH {node['exception']}"
        cat, chosen = _eval_category(base)
        return cat, f"({chosen}) WITH {node['exception']}"
    if ntype == "or":
        cat_l, ch_l = _eval_category(node["left"])
        cat_r, ch_r = _eval_category(node["right"])
        return (cat_l, ch_l) if _RISK_ORDER[cat_l] <= _RISK_ORDER[cat_r] else (cat_r, ch_r)
    cat_l, ch_l = _eval_category(node["left"])
    cat_r, ch_r = _eval_category(node["right"])
    worst = cat_l if _RISK_ORDER[cat_l] >= _RISK_ORDER[cat_r] else cat_r
    return worst, f"({ch_l} AND {ch_r})"


def _obligations_for_category(cat: str, leaves: list[str]) -> dict[str, bool]:
    has_patent = any(lic.strip().upper() in _PATENT_LICENSES for lic in leaves)
    return {
        "attribution_notice": cat != "unknown",
        "include_license_text": cat in ("permissive", "weak_copyleft", "strong_copyleft", "network_copyleft"),
        "disclose_modifications": cat in ("weak_copyleft", "strong_copyleft", "network_copyleft"),
        "disclose_linked_source": cat in ("strong_copyleft", "network_copyleft"),
        "disclose_network_source": cat == "network_copyleft",
        "explicit_patent_grant": has_patent,
    }


def classify_license_expr(expression: str) -> dict[str, Any]:
    """Classify an SPDX license expression and return lowest-risk effective branch."""
    parsed = parse_spdx_expression(expression)
    cat, chosen = _eval_category(parsed["ast"])
    obligations = _obligations_for_category(cat, parsed["leaf_licenses"])
    return {
        "expression": parsed["expression"],
        "effective_category": cat,
        "recommended_choice": chosen,
        "is_dual_or_choice": "OR" in [t.upper() for t in parsed["normalized_tokens"].split()],
        "obligations": obligations,
        "leaf_licenses": parsed["leaf_licenses"],
    }


def check_distribution_compatibility(expression: str, target_model: str = "binary_closed") -> dict[str, Any]:
    """Evaluate SPDX license expression compatibility with a target distribution model."""
    model = target_model.strip().lower()
    if model not in _TARGET_MODELS:
        raise ValueError(f"Unsupported target_model '{target_model}'. Expected one of {sorted(_TARGET_MODELS)}")
    cls = classify_license_expr(expression)
    cat = cls["effective_category"]
    rules = _TARGET_MODELS[model]

    if cat in rules["denied"]:
        status = "deny"
        reason = f"Category '{cat}' is incompatible with distribution model '{model}'."
    elif cat in rules["allowed"]:
        status = "allow"
        reason = f"Category '{cat}' is compatible with distribution model '{model}'."
    else:
        status = "review"
        reason = f"Category '{cat}' requires legal/compliance review for '{model}'."

    if model == "open_source_mit" and any(lic.upper() == "APACHE-2.0" for lic in cls["leaf_licenses"]):
        if not cls["is_dual_or_choice"]:
            status = "review"
            reason = "Apache-2.0 carries patent/NOTICE obligations beyond MIT terms."

    return {
        "expression": cls["expression"],
        "target_model": model,
        "effective_category": cat,
        "recommended_choice": cls["recommended_choice"],
        "status": status,
        "reason": reason,
        "obligations": cls["obligations"],
    }


def evaluate_policy_gate(packages: list[dict[str, Any]], policy: dict[str, Any] | None = None) -> dict[str, Any]:
    """Evaluate packages against a distribution, allowlist, and denylist policy gate."""
    if not isinstance(packages, list):
        raise ValueError("packages must be a list of objects")
    pol = policy if isinstance(policy, dict) else {}
    target_model = str(pol.get("target_model", "binary_closed"))
    allow_set = {str(x).strip().upper() for x in pol.get("allow", [])}
    deny_set = {str(x).strip().upper() for x in pol.get("deny", [])}
    fail_on_review = bool(pol.get("fail_on_review", False))

    results: list[dict[str, Any]] = []
    denied: list[dict[str, Any]] = []
    reviews: list[dict[str, Any]] = []
    for pkg in packages:
        if not isinstance(pkg, dict) or not pkg.get("name"):
            raise ValueError("Each package must be an object with 'name'")
        name = str(pkg["name"])
        expr = str(pkg.get("license", "NOASSERTION")).strip() or "NOASSERTION"
        compat = check_distribution_compatibility(expr, target_model=target_model)
        leaves_up = {x.upper() for x in parse_spdx_expression(expr)["leaf_licenses"]}
        status = compat["status"]
        reason = compat["reason"]
        if leaves_up & deny_set:
            status = "deny"
            reason = f"Explicitly denied license in {sorted(leaves_up & deny_set)}."
        elif allow_set and not (leaves_up <= allow_set):
            if not (compat["recommended_choice"].upper() in allow_set):
                status = "deny"
                reason = "License expression is outside policy allowlist."
        elif status == "review" and fail_on_review:
            status = "deny"

        item = {
            "name": name,
            "version": str(pkg.get("version", "")),
            "license": expr,
            "effective_category": compat["effective_category"],
            "recommended_choice": compat["recommended_choice"],
            "status": status,
            "reason": reason,
        }
        results.append(item)
        if status == "deny":
            denied.append(item)
        elif status == "review":
            reviews.append(item)

    verdict = "fail" if denied else ("warn" if reviews else "pass")
    return {
        "target_model": target_model,
        "total_packages": len(packages),
        "allowed_count": len(results) - len(denied) - len(reviews),
        "review_count": len(reviews),
        "denied_count": len(denied),
        "verdict": verdict,
        "results": results,
    }


def generate_attribution_matrix(packages: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate consolidated notice, source-disclosure, and patent obligation matrix."""
    if not isinstance(packages, list):
        raise ValueError("packages must be a list of objects")
    rows: list[dict[str, Any]] = []
    requires_source: list[str] = []
    requires_patent_notice: list[str] = []
    for pkg in packages:
        if not isinstance(pkg, dict) or not pkg.get("name"):
            raise ValueError("Each package must be an object with 'name'")
        name = str(pkg["name"])
        expr = str(pkg.get("license", "NOASSERTION"))
        cls = classify_license_expr(expr)
        ob = cls["obligations"]
        if ob["disclose_linked_source"] or ob["disclose_network_source"]:
            requires_source.append(name)
        if ob["explicit_patent_grant"]:
            requires_patent_notice.append(name)
        rows.append({
            "name": name,
            "version": str(pkg.get("version", "")),
            "license": expr,
            "chosen_branch": cls["recommended_choice"],
            "category": cls["effective_category"],
            **ob,
        })
    return {
        "total_packages": len(rows),
        "requires_source_disclosure": sorted(requires_source),
        "requires_patent_notice": sorted(requires_patent_notice),
        "matrix": rows,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_spdx_expression":
            result = parse_spdx_expression(args["expression"])
        elif tool_name == "classify_license_expr":
            result = classify_license_expr(args["expression"])
        elif tool_name == "check_distribution_compatibility":
            result = check_distribution_compatibility(args["expression"], target_model=str(args.get("target_model", "binary_closed")))
        elif tool_name == "evaluate_policy_gate":
            result = evaluate_policy_gate(args["packages"], policy=args.get("policy"))
        elif tool_name == "generate_attribution_matrix":
            result = generate_attribution_matrix(args["packages"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SPDX license compatibility gate")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
