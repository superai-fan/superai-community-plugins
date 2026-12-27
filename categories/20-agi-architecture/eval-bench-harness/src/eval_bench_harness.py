"""Offline LLM agent benchmark, rubric evaluator, ranking, and regression harness."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
import random
import re
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-eval-bench-harness"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_responses",
        "description": "Score benchmark cases offline using weighted rubric rules (exact, contains, regex, json_schema, keyword_ratio, length_bounds, numeric_range).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cases": {"type": "array", "items": {"type": "object"}, "description": "List of case objects with id, output, and checks."},
                "pass_threshold": {"type": "number", "description": "Minimum weighted score in [0, 1] required to pass.", "default": 0.7},
            },
            "required": ["cases"],
        },
    },
    {
        "name": "estimate_pass_at_k",
        "description": "Compute exact unbiased pass@k estimates with Wilson confidence intervals over tasks with n samples and c passes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}, "description": "List of {id, n, c} task counts."},
                "k_values": {"type": "array", "items": {"type": "integer"}, "default": [1, 3, 5]},
                "z_score": {"type": "number", "default": 1.96},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "rank_pairwise",
        "description": "Rank models from pairwise match outcomes using Elo and Bradley-Terry MM ratings with cycle analysis.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matches": {"type": "array", "items": {"type": "object"}, "description": "List of {a, b, winner} where winner is 'a', 'b', or 'tie'."},
                "initial_rating": {"type": "number", "default": 1500.0},
                "k_factor": {"type": "number", "default": 32.0},
                "bt_iterations": {"type": "integer", "default": 100},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["matches"],
        },
    },
    {
        "name": "agreement_and_regression",
        "description": "Compute Cohen's kappa inter-rater agreement and/or baseline-vs-candidate regression diff with McNemar statistic.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rater_a": {"type": "array", "description": "Optional label list from annotator A."},
                "rater_b": {"type": "array", "description": "Optional label list from annotator B."},
                "baseline_results": {"type": "array", "items": {"type": "object"}, "description": "Optional list of {id, passed, score}."},
                "candidate_results": {"type": "array", "items": {"type": "object"}, "description": "Optional list of {id, passed, score}."},
                "max_regression_rate": {"type": "number", "default": 0.05},
            },
        },
    },
]


def _check_json_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "null":
        return value is None
    return False


def _validate_schema_subset(value: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    errors: list[str] = []
    expected_type = schema.get("type")
    if expected_type is not None:
        allowed_types = expected_type if isinstance(expected_type, list) else [expected_type]
        if not any(_check_json_type(value, t) for t in allowed_types):
            errors.append(f"{path}: expected type {allowed_types}, got {type(value).__name__}")
            return errors

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: value {value!r} not in enum {schema['enum']}")

    if isinstance(value, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in value:
                errors.append(f"{path}: missing required property '{key}'")
        props = schema.get("properties", {})
        for key, prop_val in value.items():
            if key in props and isinstance(props[key], dict):
                errors.extend(_validate_schema_subset(prop_val, props[key], f"{path}.{key}"))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unexpected property '{key}'")

    if isinstance(value, list):
        if "minItems" in schema and len(value) < int(schema["minItems"]):
            errors.append(f"{path}: item count {len(value)} < minItems {schema['minItems']}")
        if "maxItems" in schema and len(value) > int(schema["maxItems"]):
            errors.append(f"{path}: item count {len(value)} > maxItems {schema['maxItems']}")
        if isinstance(schema.get("items"), dict):
            for idx, item in enumerate(value):
                errors.extend(_validate_schema_subset(item, schema["items"], f"{path}[{idx}]"))

    if isinstance(value, str):
        if "minLength" in schema and len(value) < int(schema["minLength"]):
            errors.append(f"{path}: length {len(value)} < minLength {schema['minLength']}")
        if "maxLength" in schema and len(value) > int(schema["maxLength"]):
            errors.append(f"{path}: length {len(value)} > maxLength {schema['maxLength']}")
        if isinstance(schema.get("pattern"), str):
            try:
                if re.search(schema["pattern"], value) is None:
                    errors.append(f"{path}: string does not match pattern {schema['pattern']!r}")
            except re.error as exc:
                errors.append(f"{path}: invalid pattern ({exc})")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < float(schema["minimum"]):
            errors.append(f"{path}: value {value} < minimum {schema['minimum']}")
        if "maximum" in schema and value > float(schema["maximum"]):
            errors.append(f"{path}: value {value} > maximum {schema['maximum']}")

    return errors


def _run_single_check(output: Any, check: dict[str, Any]) -> tuple[float, str]:
    ctype = str(check.get("type", "")).lower()
    text = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False)
    case_sensitive = bool(check.get("case_sensitive", False))
    norm_text = text if case_sensitive else text.lower()

    if ctype == "exact":
        expected = str(check.get("expected", ""))
        cmp_expected = expected if case_sensitive else expected.lower()
        ok = norm_text.strip() == cmp_expected.strip()
        return (1.0 if ok else 0.0), "exact match" if ok else "output did not match expected text"

    if ctype == "contains":
        expected = str(check.get("expected", ""))
        cmp_expected = expected if case_sensitive else expected.lower()
        ok = cmp_expected in norm_text
        return (1.0 if ok else 0.0), "contains expected phrase" if ok else f"missing phrase '{expected}'"

    if ctype == "not_contains":
        forbidden = str(check.get("expected", ""))
        cmp_forbidden = forbidden if case_sensitive else forbidden.lower()
        ok = cmp_forbidden not in norm_text
        return (1.0 if ok else 0.0), "forbidden phrase absent" if ok else f"found forbidden phrase '{forbidden}'"

    if ctype == "regex":
        pattern = str(check.get("pattern", ""))
        flags = 0 if case_sensitive else re.IGNORECASE
        try:
            matched = re.search(pattern, text, flags) is not None
        except re.error as exc:
            return 0.0, f"invalid regex: {exc}"
        return (1.0 if matched else 0.0), "regex matched" if matched else f"regex did not match '{pattern}'"

    if ctype == "keyword_ratio":
        keywords = check.get("keywords", [])
        if not isinstance(keywords, list) or not keywords:
            raise ValueError("keyword_ratio check requires a non-empty 'keywords' list")
        hits = [kw for kw in keywords if (str(kw) if case_sensitive else str(kw).lower()) in norm_text]
        ratio = len(hits) / len(keywords)
        return round(ratio, 4), f"matched {len(hits)}/{len(keywords)} keywords"

    if ctype == "length_bounds":
        length = len(text)
        min_len = int(check.get("min_length", 0))
        max_len = check.get("max_length")
        ok = length >= min_len and (max_len is None or length <= int(max_len))
        return (1.0 if ok else 0.0), f"length={length} bounds=[{min_len}, {max_len}]"

    if ctype == "numeric_range":
        match = re.search(r"-?\d+(?:\.\d+)?", text)
        if not match:
            return 0.0, "no numeric value found in output"
        num = float(match.group(0))
        min_val = check.get("min_value")
        max_val = check.get("max_value")
        ok = (min_val is None or num >= float(min_val)) and (max_val is None or num <= float(max_val))
        return (1.0 if ok else 0.0), f"extracted={num} bounds=[{min_val}, {max_val}]"

    if ctype == "json_schema":
        schema = check.get("schema")
        if not isinstance(schema, dict):
            raise ValueError("json_schema check requires a dict 'schema'")
        if isinstance(output, str):
            try:
                parsed = json.loads(output)
            except json.JSONDecodeError as exc:
                return 0.0, f"invalid JSON: {exc.msg}"
        else:
            parsed = output
        errs = _validate_schema_subset(parsed, schema)
        if not errs:
            return 1.0, "valid against schema"
        return 0.0, "; ".join(errs[:5])

    raise ValueError(f"unsupported check type: '{ctype}'")


def score_responses(cases: list[dict[str, Any]], pass_threshold: float = 0.7) -> dict[str, Any]:
    """Score a list of benchmark cases against weighted rubric checks."""
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a non-empty list")
    if not (0.0 <= pass_threshold <= 1.0):
        raise ValueError("pass_threshold must be between 0.0 and 1.0")

    results: list[dict[str, Any]] = []
    category_scores: dict[str, list[float]] = defaultdict(list)

    for idx, case in enumerate(cases):
        if not isinstance(case, dict):
            raise ValueError(f"case at index {idx} must be an object")
        cid = str(case.get("id", f"case_{idx}"))
        category = str(case.get("category", "general"))
        output = case.get("output", "")
        checks = case.get("checks", [])
        if not isinstance(checks, list) or not checks:
            raise ValueError(f"case '{cid}' must have a non-empty 'checks' list")

        weighted_sum = 0.0
        total_weight = 0.0
        details: list[dict[str, Any]] = []
        for check in checks:
            weight = float(check.get("weight", 1.0))
            if weight < 0:
                raise ValueError(f"check weight must be non-negative in case '{cid}'")
            score, reason = _run_single_check(output, check)
            weighted_sum += score * weight
            total_weight += weight
            details.append(
                {
                    "name": check.get("name", check.get("type")),
                    "type": check.get("type"),
                    "weight": weight,
                    "score": score,
                    "reason": reason,
                }
            )

        final_score = round(weighted_sum / total_weight, 4) if total_weight > 0 else 0.0
        passed = final_score >= pass_threshold
        category_scores[category].append(final_score)
        results.append(
            {
                "id": cid,
                "category": category,
                "score": final_score,
                "passed": passed,
                "checks": details,
            }
        )

    all_scores = [r["score"] for r in results]
    pass_count = sum(1 for r in results if r["passed"])
    breakdown = {
        cat: {
            "count": len(vals),
            "mean_score": round(statistics.mean(vals), 4),
            "pass_rate": round(sum(1 for v in vals if v >= pass_threshold) / len(vals), 4),
        }
        for cat, vals in sorted(category_scores.items())
    }

    return {
        "plugin_id": PLUGIN_ID,
        "total_cases": len(results),
        "passed_cases": pass_count,
        "pass_rate": round(pass_count / len(results), 4),
        "mean_score": round(statistics.mean(all_scores), 4),
        "median_score": round(statistics.median(all_scores), 4),
        "pass_threshold": pass_threshold,
        "category_breakdown": breakdown,
        "results": results,
    }


def _wilson_interval(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    if total <= 0:
        return 0.0, 0.0
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    margin = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return round(max(0.0, center - margin), 4), round(min(1.0, center + margin), 4)


def _pass_at_k_single(n: int, c: int, k: int) -> float:
    if k > n:
        raise ValueError(f"k ({k}) cannot exceed sample count n ({n})")
    if n - c < k:
        return 1.0
    if c == 0:
        return 0.0
    return 1.0 - (math.comb(n - c, k) / math.comb(n, k))


def estimate_pass_at_k(
    tasks: list[dict[str, Any]],
    k_values: list[int] | None = None,
    z_score: float = 1.96,
) -> dict[str, Any]:
    """Compute exact unbiased pass@k across tasks with Wilson intervals."""
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")
    ks = sorted({int(k) for k in (k_values or [1, 3, 5])})
    if any(k < 1 for k in ks):
        raise ValueError("all k_values must be positive integers")

    per_task: list[dict[str, Any]] = []
    agg_by_k: dict[int, list[float]] = {k: [] for k in ks}
    total_samples = 0
    total_correct = 0

    for idx, task in enumerate(tasks):
        tid = str(task.get("id", f"task_{idx}"))
        n = int(task["n"])
        c = int(task["c"])
        if n < 1 or c < 0 or c > n:
            raise ValueError(f"task '{tid}' has invalid counts n={n}, c={c}")
        total_samples += n
        total_correct += c
        scores: dict[str, float] = {}
        for k in ks:
            if k <= n:
                val = round(_pass_at_k_single(n, c, k), 4)
                scores[f"pass@{k}"] = val
                agg_by_k[k].append(val)
        low, high = _wilson_interval(c, n, z_score)
        per_task.append({"id": tid, "n": n, "c": c, "scores": scores, "sample_wilson_ci": [low, high]})

    macro_avg: dict[str, float | None] = {}
    for k in ks:
        vals = agg_by_k[k]
        macro_avg[f"pass@{k}"] = round(statistics.mean(vals), 4) if vals else None

    overall_low, overall_high = _wilson_interval(total_correct, total_samples, z_score)
    return {
        "plugin_id": PLUGIN_ID,
        "task_count": len(tasks),
        "total_samples": total_samples,
        "total_correct": total_correct,
        "overall_sample_pass_rate": round(total_correct / total_samples, 4),
        "overall_wilson_ci": [overall_low, overall_high],
        "macro_pass_at_k": macro_avg,
        "tasks": per_task,
    }


def _find_condorcet_cycles(models: list[str], wins: dict[tuple[str, str], float]) -> list[list[str]]:
    beats: dict[str, set[str]] = {m: set() for m in models}
    for i, a in enumerate(models):
        for b in models[i + 1 :]:
            ab = wins.get((a, b), 0.0)
            ba = wins.get((b, a), 0.0)
            if ab > ba:
                beats[a].add(b)
            elif ba > ab:
                beats[b].add(a)
    cycles: list[list[str]] = []
    seen: set[tuple[str, str, str]] = set()
    for a in models:
        for b in beats[a]:
            for c in beats[b]:
                if a in beats[c]:
                    tri = tuple(sorted((a, b, c)))
                    if tri not in seen:
                        seen.add(tri)
                        cycles.append([a, b, c])
    return cycles


def rank_pairwise(
    matches: list[dict[str, Any]],
    initial_rating: float = 1500.0,
    k_factor: float = 32.0,
    bt_iterations: int = 100,
    seed: int = 42,
) -> dict[str, Any]:
    """Compute Elo and Bradley-Terry rankings from pairwise comparison matches."""
    if not isinstance(matches, list) or not matches:
        raise ValueError("matches must be a non-empty list")
    if k_factor <= 0 or bt_iterations < 1:
        raise ValueError("k_factor and bt_iterations must be positive")

    models_set: set[str] = set()
    normalized: list[tuple[str, str, str]] = []
    for idx, match in enumerate(matches):
        a = str(match["a"])
        b = str(match["b"])
        winner = str(match["winner"]).lower()
        if a == b:
            raise ValueError(f"match {idx} compares model '{a}' against itself")
        if winner not in {"a", "b", "tie", "draw"}:
            raise ValueError(f"match {idx} winner must be 'a', 'b', or 'tie'")
        models_set.add(a)
        models_set.add(b)
        normalized.append((a, b, "tie" if winner in {"tie", "draw"} else winner))

    models = sorted(models_set)
    rng = random.Random(seed)
    shuffled = list(normalized)
    rng.shuffle(shuffled)

    elo: dict[str, float] = {m: float(initial_rating) for m in models}
    wins: dict[tuple[str, str], float] = defaultdict(float)
    totals: dict[tuple[str, str], float] = defaultdict(float)
    ties = 0

    for a, b, outcome in shuffled:
        if outcome == "a":
            sa, sb = 1.0, 0.0
        elif outcome == "b":
            sa, sb = 0.0, 1.0
        else:
            sa, sb = 0.5, 0.5
            ties += 1
        ea = 1.0 / (1.0 + 10.0 ** ((elo[b] - elo[a]) / 400.0))
        eb = 1.0 - ea
        elo[a] += k_factor * (sa - ea)
        elo[b] += k_factor * (sb - eb)
        wins[(a, b)] += sa
        wins[(b, a)] += sb
        totals[(a, b)] += 1.0
        totals[(b, a)] += 1.0

    # Bradley-Terry via iterative minorization-maximization (MM) updates.
    strength = {m: 1.0 for m in models}
    total_wins = {m: sum(wins.get((m, o), 0.0) for o in models if o != m) for m in models}
    for _ in range(bt_iterations):
        next_strength: dict[str, float] = {}
        for m in models:
            denom = 0.0
            for o in models:
                if o == m:
                    continue
                n_ij = totals.get((m, o), 0.0)
                if n_ij > 0:
                    denom += n_ij / (strength[m] + strength[o])
            next_strength[m] = (total_wins[m] / denom) if (denom > 0 and total_wins[m] > 0) else 1e-6
        geo_mean = math.exp(sum(math.log(max(v, 1e-12)) for v in next_strength.values()) / len(models))
        strength = {m: v / geo_mean for m, v in next_strength.items()}

    bt_ratings = {m: round(initial_rating + 400.0 * math.log10(max(strength[m], 1e-12)), 2) for m in models}
    leaderboard = []
    for m in sorted(models, key=lambda name: (-bt_ratings[name], -elo[name], name)):
        played = sum(totals.get((m, o), 0.0) for o in models if o != m)
        w = total_wins[m]
        leaderboard.append(
            {
                "model": m,
                "elo": round(elo[m], 2),
                "bradley_terry": bt_ratings[m],
                "matches_played": int(played),
                "effective_wins": round(w, 2),
                "win_rate": round(w / played, 4) if played > 0 else 0.0,
            }
        )

    cycles = _find_condorcet_cycles(models, wins)
    win_matrix = {
        a: {
            b: round(wins[(a, b)] / totals[(a, b)], 3) if totals.get((a, b), 0.0) > 0 else None
            for b in models
        }
        for a in models
    }

    return {
        "plugin_id": PLUGIN_ID,
        "match_count": len(normalized),
        "tie_rate": round(ties / len(normalized), 4),
        "leaderboard": leaderboard,
        "win_rate_matrix": win_matrix,
        "condorcet_cycles": cycles,
    }


def _kappa_band(kappa: float) -> str:
    if kappa < 0:
        return "poor"
    if kappa <= 0.20:
        return "slight"
    if kappa <= 0.40:
        return "fair"
    if kappa <= 0.60:
        return "moderate"
    if kappa <= 0.80:
        return "substantial"
    return "almost_perfect"


def _compute_cohens_kappa(rater_a: list[Any], rater_b: list[Any]) -> dict[str, Any]:
    if len(rater_a) != len(rater_b) or not rater_a:
        raise ValueError("rater_a and rater_b must be non-empty lists of equal length")
    n = len(rater_a)
    labels = sorted({str(x) for x in rater_a} | {str(x) for x in rater_b})
    matrix: dict[str, dict[str, int]] = {la: {lb: 0 for lb in labels} for la in labels}
    for a, b in zip(rater_a, rater_b):
        matrix[str(a)][str(b)] += 1

    observed = sum(matrix[l][l] for l in labels) / n
    expected = sum((sum(matrix[l].values()) / n) * (sum(matrix[r][l] for r in labels) / n) for l in labels)
    if expected >= 1.0:
        kappa = 1.0 if observed == 1.0 else 0.0
    else:
        kappa = (observed - expected) / (1.0 - expected)

    return {
        "count": n,
        "labels": labels,
        "observed_agreement": round(observed, 4),
        "expected_agreement": round(expected, 4),
        "cohens_kappa": round(kappa, 4),
        "interpretation": _kappa_band(kappa),
        "confusion_matrix": matrix,
    }


def _compute_regression_diff(
    baseline_results: list[dict[str, Any]],
    candidate_results: list[dict[str, Any]],
    max_regression_rate: float,
) -> dict[str, Any]:
    base_map = {str(r["id"]): r for r in baseline_results}
    cand_map = {str(r["id"]): r for r in candidate_results}
    shared_ids = sorted(set(base_map.keys()) & set(cand_map.keys()))
    if not shared_ids:
        raise ValueError("baseline_results and candidate_results share no matching case ids")

    regressions: list[dict[str, Any]] = []
    improvements: list[dict[str, Any]] = []
    unchanged_pass = 0
    unchanged_fail = 0
    score_deltas: list[float] = []

    for cid in shared_ids:
        b = base_map[cid]
        c = cand_map[cid]
        b_pass = bool(b["passed"])
        c_pass = bool(c["passed"])
        if "score" in b and "score" in c:
            score_deltas.append(float(c["score"]) - float(b["score"]))
        if b_pass and not c_pass:
            regressions.append({"id": cid, "baseline_score": b.get("score"), "candidate_score": c.get("score")})
        elif not b_pass and c_pass:
            improvements.append({"id": cid, "baseline_score": b.get("score"), "candidate_score": c.get("score")})
        elif b_pass and c_pass:
            unchanged_pass += 1
        else:
            unchanged_fail += 1

    b_only = len(regressions)
    c_only = len(improvements)
    discordant = b_only + c_only
    mcnemar_chi2 = ((abs(b_only - c_only) - 1) ** 2 / discordant) if discordant > 0 else 0.0
    reg_rate = b_only / len(shared_ids)

    verdict = "pass"
    if reg_rate > max_regression_rate:
        verdict = "fail"
    elif b_only > 0:
        verdict = "warn"

    return {
        "shared_cases": len(shared_ids),
        "only_in_baseline": sorted(set(base_map.keys()) - set(cand_map.keys())),
        "only_in_candidate": sorted(set(cand_map.keys()) - set(base_map.keys())),
        "regression_count": b_only,
        "improvement_count": c_only,
        "unchanged_pass": unchanged_pass,
        "unchanged_fail": unchanged_fail,
        "regression_rate": round(reg_rate, 4),
        "mean_score_delta": round(statistics.mean(score_deltas), 4) if score_deltas else None,
        "median_score_delta": round(statistics.median(score_deltas), 4) if score_deltas else None,
        "mcnemar_chi2": round(mcnemar_chi2, 4),
        "verdict": verdict,
        "regressions": regressions,
        "improvements": improvements,
    }


def agreement_and_regression(
    rater_a: list[Any] | None = None,
    rater_b: list[Any] | None = None,
    baseline_results: list[dict[str, Any]] | None = None,
    candidate_results: list[dict[str, Any]] | None = None,
    max_regression_rate: float = 0.05,
) -> dict[str, Any]:
    """Compute Cohen's kappa agreement and/or regression diff between runs."""
    if (rater_a is None) != (rater_b is None):
        raise ValueError("Provide both rater_a and rater_b together")
    if (baseline_results is None) != (candidate_results is None):
        raise ValueError("Provide both baseline_results and candidate_results together")
    if rater_a is None and baseline_results is None:
        raise ValueError("Provide agreement ratings and/or baseline/candidate results")

    output: dict[str, Any] = {"plugin_id": PLUGIN_ID}
    if rater_a is not None and rater_b is not None:
        output["agreement"] = _compute_cohens_kappa(rater_a, rater_b)
    if baseline_results is not None and candidate_results is not None:
        output["regression"] = _compute_regression_diff(
            baseline_results, candidate_results, float(max_regression_rate)
        )
    return output


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "score_responses":
        return score_responses(
            cases=args["cases"],
            pass_threshold=float(args.get("pass_threshold", 0.7)),
        )
    if name == "estimate_pass_at_k":
        return estimate_pass_at_k(
            tasks=args["tasks"],
            k_values=args.get("k_values"),
            z_score=float(args.get("z_score", 1.96)),
        )
    if name == "rank_pairwise":
        return rank_pairwise(
            matches=args["matches"],
            initial_rating=float(args.get("initial_rating", 1500.0)),
            k_factor=float(args.get("k_factor", 32.0)),
            bt_iterations=int(args.get("bt_iterations", 100)),
            seed=int(args.get("seed", 42)),
        )
    if name == "agreement_and_regression":
        return agreement_and_regression(
            rater_a=args.get("rater_a"),
            rater_b=args.get("rater_b"),
            baseline_results=args.get("baseline_results"),
            candidate_results=args.get("candidate_results"),
            max_regression_rate=float(args.get("max_regression_rate", 0.05)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="LLM Agent Benchmark & Rubric Harness CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
