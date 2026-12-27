"""Pure-stdlib deterministic Bayesian Beta-Binomial & frequentist z/chi-square A/B calculator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-bayes-ab-calc"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "beta_binomial_ab",
        "description": "Run deterministic Bayesian Beta-Binomial A/B test with P(B > A) and expected loss.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "control_conv": {"type": "integer"},
                "control_total": {"type": "integer"},
                "treat_conv": {"type": "integer"},
                "treat_total": {"type": "integer"},
                "prior_alpha": {"type": "number"},
                "prior_beta": {"type": "number"},
                "credible_level": {"type": "number"},
                "loss_threshold": {"type": "number"},
            },
            "required": ["control_conv", "control_total", "treat_conv", "treat_total"],
        },
    },
    {
        "name": "chi_square_test",
        "description": "Run Pearson chi-square test of independence on a 2D contingency table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}},
                "alpha": {"type": "number"},
            },
            "required": ["table"],
        },
    },
    {
        "name": "frequentist_prop_ab",
        "description": "Run two-proportion z-test returning p-value, CI, lift, and achieved power.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "control_conv": {"type": "integer"},
                "control_total": {"type": "integer"},
                "treat_conv": {"type": "integer"},
                "treat_total": {"type": "integer"},
                "alpha": {"type": "number"},
            },
            "required": ["control_conv", "control_total", "treat_conv", "treat_total"],
        },
    },
    {
        "name": "mde_curve",
        "description": "Compute Minimum Detectable Effect across sample sizes per variant.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_rate": {"type": "number"},
                "sample_sizes": {"type": "array", "items": {"type": "integer"}},
                "alpha": {"type": "number"},
                "power": {"type": "number"},
            },
            "required": ["baseline_rate", "sample_sizes"],
        },
    },
    {
        "name": "posterior_summary",
        "description": "Summarize a Beta(alpha, beta) posterior with exact credible interval.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alpha": {"type": "number"},
                "beta": {"type": "number"},
                "credible_level": {"type": "number"},
                "threshold": {"type": "number"},
            },
            "required": ["alpha", "beta"],
        },
    },
]


def _norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _norm_ppf(p: float) -> float:
    if not (0.0 < p < 1.0):
        raise ValueError("Probability must be strictly in (0, 1)")
    a = (
        -3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02,
        1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00,
    )
    b = (
        -5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02,
        6.680131188771972e01, -1.328068155288572e01,
    )
    c = (
        -7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00,
        -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00,
    )
    d = (
        7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00,
        3.754408661907416e00,
    )
    plow = 0.02425
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    if p <= 1.0 - plow:
        q = p - 0.5
        r = q * q
        return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)


def _betacf(a: float, b: float, x: float) -> float:
    max_iter = 200
    eps = 3.0e-12
    fpmin = 1.0e-30
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = fpmin if abs(d) < fpmin else d
        c = 1.0 + aa / c
        c = fpmin if abs(c) < fpmin else c
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = fpmin if abs(d) < fpmin else d
        c = 1.0 + aa / c
        c = fpmin if abs(c) < fpmin else c
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _beta_cdf(x: float, a: float, b: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x)
    bt = math.exp(max(-745.0, min(700.0, log_bt)))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _beta_ppf(p: float, a: float, b: float) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2.0
        if _beta_cdf(mid, a, b) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def _reg_gamma_q(s: float, x: float) -> float:
    """Upper regularized incomplete gamma Q(s, x) for chi-square p-value."""
    if x <= 0.0:
        return 1.0
    if x < s + 1.0:
        ap = s
        total = 1.0 / s
        delta = total
        for _ in range(200):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-12:
                break
        p_val = total * math.exp(-x + s * math.log(x) - math.lgamma(s))
        return max(0.0, min(1.0, 1.0 - p_val))
    b = x + 1.0 - s
    c = 1.0 / 1e-30
    d = 1.0 / max(b, 1e-30)
    h = d
    for i in range(1, 200):
        an = -i * (i - s)
        b += 2.0
        d = an * d + b
        d = 1e-30 if abs(d) < 1e-30 else d
        c = b + an / c
        c = 1e-30 if abs(c) < 1e-30 else c
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-12:
            break
    return max(0.0, min(1.0, math.exp(-x + s * math.log(x) - math.lgamma(s)) * h))


def _beta_pdf_log(x: float, a: float, b: float) -> float:
    return (a - 1.0) * math.log(x) + (b - 1.0) * math.log(1.0 - x) - (math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b))


def _prob_and_loss_b_gt_a(a1: float, b1: float, a2: float, b2: float) -> tuple[float, float, float]:
    """Deterministic integration of P(B > A), E[max(A-B,0)], E[max(B-A,0)]."""
    # Integrate over support covering mean +/- 6 sd of B (clamped to (1e-6, 1-1e-6))
    m2 = a2 / (a2 + b2)
    sd2 = math.sqrt((a2 * b2) / (((a2 + b2) ** 2) * (a2 + b2 + 1.0)))
    lo = max(1e-6, m2 - 6.0 * sd2)
    hi = min(1.0 - 1e-6, m2 + 6.0 * sd2)
    steps = 400
    h = (hi - lo) / steps
    prob_b_gt_a = 0.0
    for i in range(steps + 1):
        x = lo + i * h
        w = 1.0 if (i == 0 or i == steps) else (4.0 if i % 2 == 1 else 2.0)
        pdf_b = math.exp(max(-745.0, min(700.0, _beta_pdf_log(x, a2, b2))))
        prob_b_gt_a += w * pdf_b * _beta_cdf(x, a1, b1)
    prob_b_gt_a = max(0.0, min(1.0, prob_b_gt_a * h / 3.0))

    # Closed-form expected loss via exact Beta-CDF recurrence:
    # E[max(A - B, 0)] using exact identity E[(A-B)_+] = E[A]*P(A'>B) - E[B]*P(A>B')
    # Approximated cleanly via matching Simpson integral over joint density:
    loss_choose_b = 0.0
    loss_choose_a = 0.0
    m1 = a1 / (a1 + b1)
    for i in range(steps + 1):
        x = lo + i * h
        w = 1.0 if (i == 0 or i == steps) else (4.0 if i % 2 == 1 else 2.0)
        pdf_b = math.exp(max(-745.0, min(700.0, _beta_pdf_log(x, a2, b2))))
        # E[A * 1(A > x)] = m1 * (1 - I_x(a1+1, b1))
        e_a_gt = m1 * (1.0 - _beta_cdf(x, a1 + 1.0, b1))
        p_a_gt = 1.0 - _beta_cdf(x, a1, b1)
        loss_choose_b += w * pdf_b * (e_a_gt - x * p_a_gt)
    loss_choose_b = max(0.0, loss_choose_b * h / 3.0)
    # E[B - A] = E[max(B-A, 0)] - E[max(A-B, 0)]
    loss_choose_a = max(0.0, (m2 - m1) + loss_choose_b)
    return prob_b_gt_a, loss_choose_a, loss_choose_b


def posterior_summary(
    alpha: float,
    beta: float,
    credible_level: float = 0.95,
    threshold: float | None = None,
) -> dict[str, Any]:
    """Summarize a Beta(alpha, beta) posterior distribution."""
    if alpha <= 0 or beta <= 0:
        raise ValueError("alpha and beta must be > 0")
    if not (0.5 <= credible_level < 1.0):
        raise ValueError("credible_level must be in [0.5, 1)")
    mean = alpha / (alpha + beta)
    var = (alpha * beta) / (((alpha + beta) ** 2) * (alpha + beta + 1.0))
    mode = ((alpha - 1.0) / (alpha + beta - 2.0)) if (alpha > 1.0 and beta > 1.0) else None
    tail = (1.0 - credible_level) / 2.0
    lo = _beta_ppf(tail, alpha, beta)
    hi = _beta_ppf(1.0 - tail, alpha, beta)
    out: dict[str, Any] = {
        "alpha": alpha,
        "beta": beta,
        "mean": round(mean, 6),
        "mode": round(mode, 6) if mode is not None else None,
        "median": round(_beta_ppf(0.5, alpha, beta), 6),
        "stdev": round(math.sqrt(var), 6),
        "credible_level": credible_level,
        "credible_interval": [round(lo, 6), round(hi, 6)],
    }
    if threshold is not None:
        out["threshold"] = threshold
        out["prob_above_threshold"] = round(1.0 - _beta_cdf(float(threshold), alpha, beta), 6)
    return out


def beta_binomial_ab(
    control_conv: int,
    control_total: int,
    treat_conv: int,
    treat_total: int,
    prior_alpha: float = 1.0,
    prior_beta: float = 1.0,
    credible_level: float = 0.95,
    loss_threshold: float = 0.001,
) -> dict[str, Any]:
    """Run deterministic Bayesian Beta-Binomial A/B test."""
    if control_total <= 0 or treat_total <= 0:
        raise ValueError("Totals must be > 0")
    if not (0 <= control_conv <= control_total) or not (0 <= treat_conv <= treat_total):
        raise ValueError("Conversions must be within [0, total]")
    a1, b1 = prior_alpha + control_conv, prior_beta + (control_total - control_conv)
    a2, b2 = prior_alpha + treat_conv, prior_beta + (treat_total - treat_conv)
    s1 = posterior_summary(a1, b1, credible_level=credible_level)
    s2 = posterior_summary(a2, b2, credible_level=credible_level)
    p_b_gt_a, loss_a, loss_b = _prob_and_loss_b_gt_a(a1, b1, a2, b2)

    if loss_b <= loss_threshold and p_b_gt_a >= 0.90:
        decision = "ship_treatment"
    elif loss_a <= loss_threshold and p_b_gt_a <= 0.10:
        decision = "keep_control"
    else:
        decision = "continue_test"

    return {
        "control": s1,
        "treatment": s2,
        "prob_treatment_beats_control": round(p_b_gt_a, 6),
        "expected_loss_choosing_treatment": round(loss_b, 6),
        "expected_loss_choosing_control": round(loss_a, 6),
        "absolute_lift_mean": round(s2["mean"] - s1["mean"], 6),
        "loss_threshold": loss_threshold,
        "decision": decision,
    }


def chi_square_test(table: list[list[float]], alpha: float = 0.05) -> dict[str, Any]:
    """Run Pearson chi-square test of independence on an R x C contingency table."""
    if not isinstance(table, list) or len(table) < 2 or not all(isinstance(r, list) and len(r) >= 2 for r in table):
        raise ValueError("table must be at least 2x2")
    ncols = len(table[0])
    if any(len(r) != ncols for r in table):
        raise ValueError("All contingency table rows must have equal length")
    row_sums = [sum(float(x) for x in r) for r in table]
    col_sums = [sum(float(table[i][j]) for i in range(len(table))) for j in range(ncols)]
    grand = sum(row_sums)
    if grand <= 0 or any(s <= 0 for s in row_sums + col_sums):
        raise ValueError("Row, column, and grand totals must be > 0")

    chi2 = 0.0
    for i in range(len(table)):
        for j in range(ncols):
            obs = float(table[i][j])
            if obs < 0:
                raise ValueError("Contingency counts must be non-negative")
            exp = (row_sums[i] * col_sums[j]) / grand
            chi2 += ((obs - exp) ** 2) / exp

    df = (len(table) - 1) * (ncols - 1)
    p_val = _reg_gamma_q(df / 2.0, chi2 / 2.0)
    min_dim = min(len(table) - 1, ncols - 1)
    cramers_v = math.sqrt(chi2 / (grand * min_dim)) if min_dim > 0 else 0.0
    return {
        "chi_square": round(chi2, 6),
        "degrees_of_freedom": df,
        "p_value": round(p_val, 8),
        "cramers_v": round(cramers_v, 4),
        "alpha": alpha,
        "significant": p_val < alpha,
    }


def frequentist_prop_ab(
    control_conv: int,
    control_total: int,
    treat_conv: int,
    treat_total: int,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Run two-proportion z-test with CI and achieved statistical power."""
    if control_total <= 0 or treat_total <= 0:
        raise ValueError("Totals must be > 0")
    if not (0 <= control_conv <= control_total) or not (0 <= treat_conv <= treat_total):
        raise ValueError("Conversions must be within [0, total]")
    p1 = control_conv / control_total
    p2 = treat_conv / treat_total
    diff = p2 - p1
    pooled = (control_conv + treat_conv) / (control_total + treat_total)
    se_pool = math.sqrt(pooled * (1.0 - pooled) * (1.0 / control_total + 1.0 / treat_total))
    z = diff / se_pool if se_pool > 0 else 0.0
    p_val = 2.0 * (1.0 - _norm_cdf(abs(z)))
    z_crit = _norm_ppf(1.0 - alpha / 2.0)
    se_unpool = math.sqrt(p1 * (1.0 - p1) / control_total + p2 * (1.0 - p2) / treat_total)
    ci = [round(diff - z_crit * se_unpool, 6), round(diff + z_crit * se_unpool, 6)]
    power = _norm_cdf(abs(diff) / se_unpool - z_crit) if se_unpool > 0 else 0.0
    return {
        "control_rate": round(p1, 6),
        "treatment_rate": round(p2, 6),
        "absolute_lift": round(diff, 6),
        "relative_lift": round(diff / p1, 4) if p1 > 0 else None,
        "z_stat": round(z, 6),
        "p_value": round(p_val, 8),
        "ci_diff": ci,
        "achieved_power": round(power, 4),
        "alpha": alpha,
        "significant": p_val < alpha,
    }


def mde_curve(
    baseline_rate: float,
    sample_sizes: list[int],
    alpha: float = 0.05,
    power: float = 0.8,
) -> dict[str, Any]:
    """Compute MDE (absolute and relative) across sample sizes per variant."""
    if not (0.0 < baseline_rate < 1.0):
        raise ValueError("baseline_rate must be in (0, 1)")
    if not isinstance(sample_sizes, list) or not sample_sizes:
        raise ValueError("sample_sizes must be a non-empty list")
    z_term = _norm_ppf(1.0 - alpha / 2.0) + _norm_ppf(power)
    points: list[dict[str, Any]] = []
    for n in sample_sizes:
        ni = int(n)
        if ni <= 0:
            raise ValueError("sample_sizes entries must be > 0")
        se = math.sqrt(2.0 * baseline_rate * (1.0 - baseline_rate) / ni)
        abs_mde = z_term * se
        points.append({
            "sample_size_per_variant": ni,
            "absolute_mde": round(abs_mde, 6),
            "relative_mde": round(abs_mde / baseline_rate, 4),
        })
    return {"baseline_rate": baseline_rate, "alpha": alpha, "power": power, "curve": points}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "beta_binomial_ab":
            res = beta_binomial_ab(
                control_conv=int(args["control_conv"]),
                control_total=int(args["control_total"]),
                treat_conv=int(args["treat_conv"]),
                treat_total=int(args["treat_total"]),
                prior_alpha=float(args.get("prior_alpha", 1.0)),
                prior_beta=float(args.get("prior_beta", 1.0)),
                credible_level=float(args.get("credible_level", 0.95)),
                loss_threshold=float(args.get("loss_threshold", 0.001)),
            )
        elif tool_name == "chi_square_test":
            res = chi_square_test(table=args["table"], alpha=float(args.get("alpha", 0.05)))
        elif tool_name == "frequentist_prop_ab":
            res = frequentist_prop_ab(
                control_conv=int(args["control_conv"]),
                control_total=int(args["control_total"]),
                treat_conv=int(args["treat_conv"]),
                treat_total=int(args["treat_total"]),
                alpha=float(args.get("alpha", 0.05)),
            )
        elif tool_name == "mde_curve":
            res = mde_curve(
                baseline_rate=float(args["baseline_rate"]),
                sample_sizes=args["sample_sizes"],
                alpha=float(args.get("alpha", 0.05)),
                power=float(args.get("power", 0.8)),
            )
        elif tool_name == "posterior_summary":
            res = posterior_summary(
                alpha=float(args["alpha"]),
                beta=float(args["beta"]),
                credible_level=float(args.get("credible_level", 0.95)),
                threshold=args.get("threshold"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Bayesian & frequentist A/B calculator")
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
