"""Pure-stdlib offline prompt template A/B comparison and evaluation harness."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-ab-harness"

_MUSTACHE_VAR_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
_BRACE_VAR_RE = re.compile(r"(?<!\{)\{([A-Za-z_][A-Za-z0-9_]*)\}(?!\})")
_TOKEN_CHUNK_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9]+|[^\s\w]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_variants",
        "description": "Render parameterized prompt template variants across input variable cases.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "variants": {"type": "object", "description": "Map of variant name to template string."},
                "cases": {"type": "array", "items": {"type": "object"}, "description": "List of case dicts with optional id and vars."},
                "strict": {"type": "boolean", "description": "Fail when a referenced variable is missing."},
            },
            "required": ["variants", "cases"],
        },
    },
    {
        "name": "score_output",
        "description": "Score a single candidate output against deterministic rubric rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "output": {"type": "string"},
                "rubric": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["output", "rubric"],
        },
    },
    {
        "name": "compare_variants",
        "description": "Compare variants over paired cases with win/tie/loss matrix, regressions, and stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cases": {"type": "array", "items": {"type": "object"}},
                "outputs": {"type": "object", "description": "Map of variant name to {case_id: output_str}."},
                "default_rubric": {"type": "array", "items": {"type": "object"}},
                "tie_epsilon": {"type": "number"},
                "bootstrap_samples": {"type": "integer"},
                "seed": {"type": "integer"},
            },
            "required": ["cases", "outputs"],
        },
    },
    {
        "name": "compute_stats",
        "description": "Compute exact two-sided paired sign test p-value and seeded bootstrap CI.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scores_a": {"type": "array", "items": {"type": "number"}},
                "scores_b": {"type": "array", "items": {"type": "number"}},
                "bootstrap_samples": {"type": "integer"},
                "confidence": {"type": "number"},
                "seed": {"type": "integer"},
                "tie_epsilon": {"type": "number"},
            },
            "required": ["scores_a", "scores_b"],
        },
    },
    {
        "name": "export_report",
        "description": "Render a Markdown evaluation summary from a compare_variants result object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "comparison": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["comparison"],
        },
    },
]


def estimate_tokens(text: str) -> int:
    """Estimate token count heuristically for English and CJK text."""
    if not text:
        return 0
    chunks = _TOKEN_CHUNK_RE.findall(text)
    return max(1, math.ceil(len(chunks) * 0.85))


def _render_template(template: str, variables: dict[str, Any], strict: bool) -> tuple[str, list[str]]:
    missing: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in variables:
            val = variables[key]
            return "" if val is None else str(val)
        if key not in missing:
            missing.append(key)
        return match.group(0)

    rendered = _MUSTACHE_VAR_RE.sub(_replace, template)
    rendered = _BRACE_VAR_RE.sub(_replace, rendered)
    if strict and missing:
        raise ValueError(f"Missing template variable(s): {', '.join(missing)}")
    return rendered, missing


def render_variants(
    variants: dict[str, str],
    cases: list[dict[str, Any]],
    strict: bool = True,
) -> dict[str, Any]:
    """Render each prompt template variant across every case variable map."""
    if not isinstance(variants, dict) or not variants:
        raise ValueError("variants must be a non-empty object mapping name to template")
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a non-empty list")

    rendered_map: dict[str, list[dict[str, Any]]] = {}
    token_totals: dict[str, int] = {}

    for vname, template in variants.items():
        if not isinstance(template, str):
            raise ValueError(f"Template for variant '{vname}' must be a string")
        items: list[dict[str, Any]] = []
        tok_sum = 0
        for idx, case in enumerate(cases):
            if not isinstance(case, dict):
                raise ValueError("Each case must be an object")
            case_id = str(case.get("id", f"case-{idx}"))
            vars_map = case.get("vars", {})
            if not isinstance(vars_map, dict):
                raise ValueError(f"vars for case '{case_id}' must be an object")
            prompt, missing = _render_template(template, vars_map, strict=strict)
            toks = estimate_tokens(prompt)
            tok_sum += toks
            items.append({
                "case_id": case_id,
                "prompt": prompt,
                "char_len": len(prompt),
                "est_tokens": toks,
                "missing_vars": missing,
            })
        rendered_map[vname] = items
        token_totals[vname] = tok_sum

    return {
        "variant_count": len(variants),
        "case_count": len(cases),
        "avg_tokens_by_variant": {k: round(v / len(cases), 2) for k, v in token_totals.items()},
        "rendered": rendered_map,
    }


def _check_json_subset(data: Any, schema: dict[str, Any]) -> tuple[bool, str]:
    expected = schema.get("type")
    type_ok = True
    if expected == "object":
        type_ok = isinstance(data, dict)
    elif expected == "array":
        type_ok = isinstance(data, list)
    elif expected == "string":
        type_ok = isinstance(data, str)
    elif expected == "integer":
        type_ok = isinstance(data, int) and not isinstance(data, bool)
    elif expected == "number":
        type_ok = isinstance(data, (int, float)) and not isinstance(data, bool)
    elif expected == "boolean":
        type_ok = isinstance(data, bool)
    if not type_ok:
        return False, f"Expected JSON type {expected}, got {type(data).__name__}"
    if isinstance(data, dict):
        for req in schema.get("required", []):
            if req not in data:
                return False, f"Missing required key '{req}'"
        props = schema.get("properties", {})
        if isinstance(props, dict):
            for k, pschema in props.items():
                if k in data and isinstance(pschema, dict):
                    ok, msg = _check_json_subset(data[k], pschema)
                    if not ok:
                        return False, f"{k}: {msg}"
    if "enum" in schema and data not in schema["enum"]:
        return False, f"Value {data!r} not in enum"
    return True, "valid"


def _evaluate_rule(output: str, rule: dict[str, Any]) -> tuple[float, bool, str]:
    rtype = str(rule.get("type", "")).lower()
    case_sensitive = bool(rule.get("case_sensitive", False))
    hay = output if case_sensitive else output.lower()

    if rtype == "exact":
        target = str(rule.get("expected", ""))
        strip_ws = bool(rule.get("strip", True))
        a = output.strip() if strip_ws else output
        b = target.strip() if strip_ws else target
        passed = (a == b) if case_sensitive else (a.lower() == b.lower())
        return (1.0 if passed else 0.0), passed, "exact match" if passed else "exact mismatch"

    if rtype == "contains_all":
        terms = [str(t) for t in rule.get("terms", [])]
        if not terms:
            return 1.0, True, "no terms specified"
        hits = sum(1 for t in terms if (t if case_sensitive else t.lower()) in hay)
        score = hits / len(terms)
        return score, hits == len(terms), f"matched {hits}/{len(terms)} required terms"

    if rtype == "contains_any":
        terms = [str(t) for t in rule.get("terms", [])]
        if not terms:
            return 1.0, True, "no terms specified"
        passed = any((t if case_sensitive else t.lower()) in hay for t in terms)
        return (1.0 if passed else 0.0), passed, "matched term" if passed else "no candidate term matched"

    if rtype == "forbidden_terms":
        terms = [str(t) for t in rule.get("terms", [])]
        found = [t for t in terms if (t if case_sensitive else t.lower()) in hay]
        passed = len(found) == 0
        return (1.0 if passed else 0.0), passed, "clean" if passed else f"forbidden terms found: {found}"

    if rtype == "regex":
        pattern = str(rule.get("pattern", ""))
        flags = 0 if case_sensitive else re.IGNORECASE
        try:
            matched = re.search(pattern, output, flags=flags) is not None
        except re.error as exc:
            raise ValueError(f"Invalid regex pattern '{pattern}': {exc}") from exc
        return (1.0 if matched else 0.0), matched, "regex matched" if matched else "regex did not match"

    if rtype == "json_schema":
        text = output.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if len(lines) >= 2 and lines[-1].strip() == "```":
                text = "\n".join(lines[1:-1]).strip()
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            return 0.0, False, f"invalid JSON: {exc.msg}"
        schema = rule.get("schema", {})
        if not isinstance(schema, dict):
            raise ValueError("json_schema rule requires a dict 'schema'")
        ok, msg = _check_json_subset(parsed, schema)
        return (1.0 if ok else 0.0), ok, msg

    if rtype == "length_range":
        min_len = int(rule.get("min_chars", 0))
        max_len = int(rule.get("max_chars", 10**9))
        n = len(output)
        passed = min_len <= n <= max_len
        return (1.0 if passed else 0.0), passed, f"length {n} in [{min_len}, {max_len}]" if passed else f"length {n} outside [{min_len}, {max_len}]"

    if rtype == "token_efficiency":
        max_tokens = max(1, int(rule.get("max_tokens", 200)))
        toks = estimate_tokens(output)
        if toks <= max_tokens:
            return 1.0, True, f"{toks} tokens <= {max_tokens}"
        score = max(0.0, max_tokens / toks)
        return round(score, 4), False, f"{toks} tokens > {max_tokens}"

    raise ValueError(f"Unsupported rubric rule type: '{rtype}'")


def score_output(output: str, rubric: list[dict[str, Any]]) -> dict[str, Any]:
    """Score a single output string against weighted deterministic rubric rules."""
    if not isinstance(output, str):
        raise ValueError("output must be a string")
    if not isinstance(rubric, list) or not rubric:
        raise ValueError("rubric must be a non-empty list of rule objects")

    details: list[dict[str, Any]] = []
    weighted_sum = 0.0
    total_weight = 0.0
    all_passed = True

    for idx, rule in enumerate(rubric):
        if not isinstance(rule, dict):
            raise ValueError("each rubric rule must be an object")
        weight = float(rule.get("weight", 1.0))
        if weight < 0:
            raise ValueError("rubric weight must be non-negative")
        score, passed, detail = _evaluate_rule(output, rule)
        weighted_sum += score * weight
        total_weight += weight
        if not passed:
            all_passed = False
        details.append({
            "rule": str(rule.get("name", f"{rule.get('type')}-{idx}")),
            "type": str(rule.get("type")),
            "weight": weight,
            "score": round(score, 4),
            "passed": passed,
            "detail": detail,
        })

    final_score = (weighted_sum / total_weight) if total_weight > 0 else 0.0
    return {
        "score": round(final_score, 4),
        "all_passed": all_passed,
        "est_tokens": estimate_tokens(output),
        "char_len": len(output),
        "checks": details,
    }


def _sign_test_two_sided_p(wins: int, losses: int) -> float:
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    tail = sum(math.comb(n, i) for i in range(k + 1)) * (0.5 ** n)
    return round(min(1.0, 2.0 * tail), 6)


def compute_stats(
    scores_a: list[float],
    scores_b: list[float],
    bootstrap_samples: int = 400,
    confidence: float = 0.95,
    seed: int = 42,
    tie_epsilon: float = 1e-6,
) -> dict[str, Any]:
    """Compute paired win/tie/loss, sign test p-value, and seeded bootstrap CI for (B - A)."""
    if not isinstance(scores_a, list) or not isinstance(scores_b, list):
        raise ValueError("scores_a and scores_b must be lists")
    if len(scores_a) != len(scores_b) or not scores_a:
        raise ValueError("scores_a and scores_b must be non-empty lists of equal length")
    if not (0.0 < confidence < 1.0):
        raise ValueError("confidence must be strictly between 0 and 1")
    if bootstrap_samples < 50:
        raise ValueError("bootstrap_samples must be >= 50")

    diffs = [float(b) - float(a) for a, b in zip(scores_a, scores_b)]
    wins_b = sum(1 for d in diffs if d > tie_epsilon)
    wins_a = sum(1 for d in diffs if d < -tie_epsilon)
    ties = len(diffs) - wins_a - wins_b
    mean_diff = sum(diffs) / len(diffs)

    rng = random.Random(seed)
    n = len(diffs)
    boot_means = sorted(sum(rng.choice(diffs) for _ in range(n)) / n for _ in range(bootstrap_samples))
    alpha = (1.0 - confidence) / 2.0
    lo_idx = max(0, min(bootstrap_samples - 1, int(math.floor(alpha * bootstrap_samples))))
    hi_idx = max(0, min(bootstrap_samples - 1, int(math.ceil((1.0 - alpha) * bootstrap_samples)) - 1))

    p_val = _sign_test_two_sided_p(wins_b, wins_a)
    return {
        "n_pairs": n,
        "mean_a": round(sum(float(x) for x in scores_a) / n, 4),
        "mean_b": round(sum(float(x) for x in scores_b) / n, 4),
        "mean_diff_b_minus_a": round(mean_diff, 4),
        "wins_a": wins_a,
        "wins_b": wins_b,
        "ties": ties,
        "sign_test_p_value": p_val,
        "significant_0_05": p_val < 0.05,
        "bootstrap_ci": [round(boot_means[lo_idx], 4), round(boot_means[hi_idx], 4)],
        "confidence": confidence,
    }


def compare_variants(
    cases: list[dict[str, Any]],
    outputs: dict[str, dict[str, str]],
    default_rubric: list[dict[str, Any]] | None = None,
    tie_epsilon: float = 1e-6,
    bootstrap_samples: int = 400,
    seed: int = 42,
) -> dict[str, Any]:
    """Compare two or more prompt variants over paired evaluation cases."""
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a non-empty list")
    if not isinstance(outputs, dict) or len(outputs) < 2:
        raise ValueError("outputs must contain at least two variants")

    variant_names = sorted(outputs.keys())
    per_variant_scores: dict[str, list[float]] = {v: [] for v in variant_names}
    per_variant_tokens: dict[str, int] = {v: 0 for v in variant_names}
    per_variant_pass: dict[str, int] = {v: 0 for v in variant_names}
    case_records: list[dict[str, Any]] = []

    for idx, case in enumerate(cases):
        if not isinstance(case, dict):
            raise ValueError("each case must be an object")
        case_id = str(case.get("id", f"case-{idx}"))
        rubric = case.get("rubric", default_rubric)
        if not isinstance(rubric, list) or not rubric:
            raise ValueError(f"case '{case_id}' has no rubric and no default_rubric provided")
        row: dict[str, Any] = {"case_id": case_id, "scores": {}}
        for v in variant_names:
            out_map = outputs[v]
            if not isinstance(out_map, dict) or case_id not in out_map:
                raise ValueError(f"missing output for variant '{v}' on case '{case_id}'")
            scored = score_output(str(out_map[case_id]), rubric)
            per_variant_scores[v].append(scored["score"])
            per_variant_tokens[v] += scored["est_tokens"]
            if scored["all_passed"]:
                per_variant_pass[v] += 1
            row["scores"][v] = scored["score"]
        case_records.append(row)

    leaderboard: list[dict[str, Any]] = []
    n_cases = len(cases)
    for v in variant_names:
        scores = per_variant_scores[v]
        leaderboard.append({
            "variant": v,
            "mean_score": round(sum(scores) / n_cases, 4),
            "pass_rate": round(per_variant_pass[v] / n_cases, 4),
            "avg_tokens": round(per_variant_tokens[v] / n_cases, 2),
        })
    leaderboard.sort(key=lambda item: (-item["mean_score"], -item["pass_rate"], item["avg_tokens"], item["variant"]))

    pairwise_matrix: dict[str, dict[str, dict[str, Any]]] = {v: {} for v in variant_names}
    pairwise_stats: list[dict[str, Any]] = []
    for i, va in enumerate(variant_names):
        for vb in variant_names[i + 1 :]:
            st = compute_stats(
                per_variant_scores[va],
                per_variant_scores[vb],
                bootstrap_samples=bootstrap_samples,
                seed=seed,
                tie_epsilon=tie_epsilon,
            )
            pairwise_matrix[va][vb] = {"win": st["wins_a"], "tie": st["ties"], "loss": st["wins_b"]}
            pairwise_matrix[vb][va] = {"win": st["wins_b"], "tie": st["ties"], "loss": st["wins_a"]}
            pairwise_stats.append({"pair": f"{va} vs {vb}", **st})

    return {
        "case_count": n_cases,
        "leaderboard": leaderboard,
        "pairwise_matrix": pairwise_matrix,
        "pairwise_stats": pairwise_stats,
        "cases": case_records,
    }


def export_report(comparison: dict[str, Any], title: str = "Prompt A/B Eval Report") -> dict[str, Any]:
    """Render a concise Markdown report from a compare_variants output."""
    if not isinstance(comparison, dict) or "leaderboard" not in comparison:
        raise ValueError("comparison must be a result object from compare_variants")
    lines = [
        f"# {title}",
        "",
        f"Cases evaluated: {comparison.get('case_count', 0)}",
        "",
        "| Rank | Variant | Mean Score | Pass Rate | Avg Tokens |",
        "| --- | --- | --- | --- | --- |",
    ]
    for rank, row in enumerate(comparison["leaderboard"], start=1):
        lines.append(
            f"| {rank} | {row['variant']} | {row['mean_score']:.4f} | {row['pass_rate'] * 100:.1f}% | {row['avg_tokens']:.1f} |"
        )
    if comparison.get("pairwise_stats"):
        lines.extend(["", "## Pairwise Stats", ""])
        for st in comparison["pairwise_stats"]:
            lines.append(
                f"- **{st['pair']}**: diff={st['mean_diff_b_minus_a']:+.4f}, "
                f"W/T/L={st['wins_b']}/{st['ties']}/{st['wins_a']}, "
                f"p={st['sign_test_p_value']:.4f}, CI={st['bootstrap_ci']}"
            )
    return {"markdown": "\n".join(lines), "lines": len(lines)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "render_variants":
            result = render_variants(args["variants"], args["cases"], strict=bool(args.get("strict", True)))
        elif tool_name == "score_output":
            result = score_output(args["output"], args["rubric"])
        elif tool_name == "compare_variants":
            result = compare_variants(
                args["cases"],
                args["outputs"],
                default_rubric=args.get("default_rubric"),
                tie_epsilon=float(args.get("tie_epsilon", 1e-6)),
                bootstrap_samples=int(args.get("bootstrap_samples", 400)),
                seed=int(args.get("seed", 42)),
            )
        elif tool_name == "compute_stats":
            result = compute_stats(
                args["scores_a"],
                args["scores_b"],
                bootstrap_samples=int(args.get("bootstrap_samples", 400)),
                confidence=float(args.get("confidence", 0.95)),
                seed=int(args.get("seed", 42)),
                tie_epsilon=float(args.get("tie_epsilon", 1e-6)),
            )
        elif tool_name == "export_report":
            result = export_report(args["comparison"], title=str(args.get("title", "Prompt A/B Eval Report")))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline prompt template A/B eval harness")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
