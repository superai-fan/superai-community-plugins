"""Pure-Python financial and portfolio math toolkit."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from typing import Any, Callable, Sequence

PLUGIN_ID = "superai-units-finance-irr"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "npv_irr",
        "description": "Compute periodic NPV, IRR, payback period, and profitability index.",
        "input_schema": {
            "type": "object",
            "properties": {
                "cashflows": {"type": "array", "description": "Periodic cashflows starting at t=0."},
                "discount_rate": {"type": "number", "default": 0.1},
            },
            "required": ["cashflows"],
        },
    },
    {
        "name": "xirr_calc",
        "description": "Compute XNPV and XIRR for irregular ISO date cashflows (ACT/365F).",
        "input_schema": {
            "type": "object",
            "properties": {
                "cashflows": {"type": "array", "description": "List of {date: 'YYYY-MM-DD', amount: number}."},
                "discount_rate": {"type": "number", "default": 0.1},
            },
            "required": ["cashflows"],
        },
    },
    {
        "name": "portfolio_risk",
        "description": "Compute CAGR, volatility, Sharpe, Sortino, and max drawdown.",
        "input_schema": {
            "type": "object",
            "properties": {
                "returns": {"type": "array", "description": "Periodic simple returns (e.g. 0.02 for +2%)."},
                "equity_curve": {"type": "array", "description": "Alternative positive value series."},
                "periods_per_year": {"type": "number", "default": 252.0},
                "risk_free_rate": {"type": "number", "default": 0.0},
            },
        },
    },
    {
        "name": "kelly_fraction",
        "description": "Compute optimal Kelly fraction for discrete bets or continuous mean/variance.",
        "input_schema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["discrete", "continuous"], "default": "discrete"},
                "win_prob": {"type": "number"},
                "win_odds": {"type": "number"},
                "loss_fraction": {"type": "number", "default": 1.0},
                "excess_return": {"type": "number"},
                "variance": {"type": "number"},
            },
        },
    },
    {
        "name": "bond_metrics",
        "description": "Compute bond price or YTM, Macaulay/modified duration, and convexity.",
        "input_schema": {
            "type": "object",
            "properties": {
                "face_value": {"type": "number", "default": 1000.0},
                "coupon_rate": {"type": "number"},
                "years": {"type": "number"},
                "freq": {"type": "integer", "default": 2},
                "ytm": {"type": "number"},
                "price": {"type": "number"},
            },
            "required": ["coupon_rate", "years"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _num(val: Any, label: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{label} must be numeric")
    fv = float(val)
    if not math.isfinite(fv):
        raise ValueError(f"{label} must be finite")
    return fv


def _num_list(raw: Any, label: str, min_len: int = 1) -> list[float]:
    if not isinstance(raw, list) or len(raw) < min_len:
        raise ValueError(f"{label} must be a list of at least {min_len} numbers")
    return [_num(x, f"{label}[{i}]") for i, x in enumerate(raw)]


def _solve_root_bracket(fn: Callable[[float], float], lo: float = -0.99, hi: float = 10.0) -> float | None:
    f_lo = fn(lo)
    if abs(f_lo) < 1e-12:
        return lo
    # Scan grid to locate sign change (handles steep/multiple rates gracefully)
    grid = [lo + (hi - lo) * i / 400.0 for i in range(1, 401)]
    prev_x = lo
    prev_f = f_lo
    bracket: tuple[float, float] | None = None
    for x in grid:
        fx = fn(x)
        if not math.isfinite(fx):
            prev_x, prev_f = x, fx
            continue
        if abs(fx) < 1e-12:
            return x
        if math.isfinite(prev_f) and (prev_f > 0) != (fx > 0):
            bracket = (prev_x, x)
            break
        prev_x, prev_f = x, fx
    if bracket is None:
        return None
    a, b = bracket
    fa = fn(a)
    for _ in range(120):
        mid = 0.5 * (a + b)
        fm = fn(mid)
        if abs(fm) < 1e-12 or abs(b - a) < 1e-12:
            return mid
        if (fa > 0) == (fm > 0):
            a, fa = mid, fm
        else:
            b = mid
    return 0.5 * (a + b)


def _npv_at(cfs: Sequence[float], rate: float) -> float:
    return sum(cf / ((1.0 + rate) ** t) for t, cf in enumerate(cfs))


def _payback_period(cfs: Sequence[float], rate: float = 0.0) -> float | None:
    cum = 0.0
    for t, cf in enumerate(cfs):
        pv = cf / ((1.0 + rate) ** t)
        prev = cum
        cum += pv
        if t > 0 and prev < 0 <= cum and pv > 0:
            return (t - 1) + (-prev / pv)
    return None


def _tool_npv_irr(args: dict[str, Any]) -> dict[str, Any]:
    cfs = _num_list(args.get("cashflows"), "cashflows", min_len=2)
    rate = _num(args.get("discount_rate", 0.1), "discount_rate")
    if rate <= -1.0:
        raise ValueError("discount_rate must be > -1")
    npv = _npv_at(cfs, rate)
    has_sign_change = any(x > 0 for x in cfs) and any(x < 0 for x in cfs)
    irr = _solve_root_bracket(lambda r: _npv_at(cfs, r), lo=-0.95, hi=10.0) if has_sign_change else None
    pv_inflows = sum(cf / ((1.0 + rate) ** t) for t, cf in enumerate(cfs) if cf > 0 and t > 0)
    pv_outflows = sum(-cf / ((1.0 + rate) ** t) for t, cf in enumerate(cfs) if cf < 0)
    pi = (pv_inflows / pv_outflows) if pv_outflows > 0 else None
    payback = _payback_period(cfs, 0.0)
    disc_payback = _payback_period(cfs, rate)
    return {
        "discount_rate": round(rate, 9),
        "npv": round(npv, 6),
        "irr": round(irr, 9) if irr is not None else None,
        "profitability_index": round(pi, 6) if pi is not None else None,
        "payback_period": round(payback, 6) if payback is not None else None,
        "discounted_payback_period": round(disc_payback, 6) if disc_payback is not None else None,
    }


def _tool_xirr(args: dict[str, Any]) -> dict[str, Any]:
    raw_cfs = args.get("cashflows")
    rate = _num(args.get("discount_rate", 0.1), "discount_rate")
    if rate <= -1.0:
        raise ValueError("discount_rate must be > -1")
    if not isinstance(raw_cfs, list) or len(raw_cfs) < 2:
        raise ValueError("cashflows must be a list of at least 2 {date, amount} objects")
    entries: list[tuple[dt.date, float]] = []
    for idx, item in enumerate(raw_cfs):
        if not isinstance(item, dict) or "date" not in item or "amount" not in item:
            raise ValueError(f"cashflows[{idx}] must contain 'date' and 'amount'")
        parsed_date = dt.date.fromisoformat(str(item["date"]))
        amt = _num(item["amount"], f"cashflows[{idx}].amount")
        entries.append((parsed_date, amt))
    entries.sort(key=lambda pair: pair[0])
    d0 = entries[0][0]
    times = [(d - d0).days / 365.0 for d, _ in entries]
    amounts = [a for _, a in entries]

    def _xnpv(r: float) -> float:
        return sum(a / ((1.0 + r) ** t) for t, a in zip(times, amounts))

    xnpv = _xnpv(rate)
    has_sign_change = any(a > 0 for a in amounts) and any(a < 0 for a in amounts)
    xirr = _solve_root_bracket(_xnpv, lo=-0.95, hi=10.0) if has_sign_change else None
    return {
        "start_date": entries[0][0].isoformat(),
        "end_date": entries[-1][0].isoformat(),
        "total_days": (entries[-1][0] - entries[0][0]).days,
        "discount_rate": round(rate, 9),
        "xnpv": round(xnpv, 6),
        "xirr": round(xirr, 9) if xirr is not None else None,
    }


def _tool_portfolio_risk(args: dict[str, Any]) -> dict[str, Any]:
    ppy = _num(args.get("periods_per_year", 252.0), "periods_per_year")
    rf = _num(args.get("risk_free_rate", 0.0), "risk_free_rate")
    if ppy <= 0:
        raise ValueError("periods_per_year must be > 0")

    if args.get("returns") is not None:
        rets = _num_list(args["returns"], "returns", min_len=2)
        curve = [1.0]
        for r in rets:
            if r <= -1.0:
                raise ValueError("simple return must be > -1.0")
            curve.append(curve[-1] * (1.0 + r))
    elif args.get("equity_curve") is not None:
        curve = _num_list(args["equity_curve"], "equity_curve", min_len=3)
        if any(v <= 0 for v in curve):
            raise ValueError("equity_curve values must be strictly positive")
        rets = [(curve[i] / curve[i - 1]) - 1.0 for i in range(1, len(curve))]
    else:
        raise ValueError("provide either 'returns' or 'equity_curve'")

    n = len(rets)
    mean_r = sum(rets) / n
    var = sum((r - mean_r) ** 2 for r in rets) / (n - 1) if n > 1 else 0.0
    std = math.sqrt(var)
    ann_vol = std * math.sqrt(ppy)
    rf_per_period = (1.0 + rf) ** (1.0 / ppy) - 1.0
    excess_mean = mean_r - rf_per_period
    sharpe = (excess_mean / std) * math.sqrt(ppy) if std > 1e-15 else None

    downside_sq = [min(0.0, r - rf_per_period) ** 2 for r in rets]
    downside_dev = math.sqrt(sum(downside_sq) / n)
    sortino = (excess_mean / downside_dev) * math.sqrt(ppy) if downside_dev > 1e-15 else None

    total_return = (curve[-1] / curve[0]) - 1.0
    years = n / ppy
    cagr = ((curve[-1] / curve[0]) ** (1.0 / years)) - 1.0 if years > 0 else 0.0

    peak = curve[0]
    peak_idx = 0
    max_dd = 0.0
    dd_peak_idx = 0
    dd_trough_idx = 0
    for idx, val in enumerate(curve):
        if val > peak:
            peak = val
            peak_idx = idx
        dd = (peak - val) / peak
        if dd > max_dd:
            max_dd = dd
            dd_peak_idx = peak_idx
            dd_trough_idx = idx

    return {
        "periods": n,
        "total_return": round(total_return, 9),
        "cagr": round(cagr, 9),
        "annualized_volatility": round(ann_vol, 9),
        "sharpe_ratio": round(sharpe, 6) if sharpe is not None else None,
        "sortino_ratio": round(sortino, 6) if sortino is not None else None,
        "max_drawdown": round(max_dd, 9),
        "max_drawdown_peak_idx": dd_peak_idx,
        "max_drawdown_trough_idx": dd_trough_idx,
    }


def _tool_kelly(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("mode", "discrete"))
    if mode == "discrete":
        p = _num(args.get("win_prob"), "win_prob")
        b = _num(args.get("win_odds"), "win_odds")
        a = _num(args.get("loss_fraction", 1.0), "loss_fraction")
        if not (0.0 <= p <= 1.0):
            raise ValueError("win_prob must be in [0, 1]")
        if b <= 0 or a <= 0:
            raise ValueError("win_odds and loss_fraction must be > 0")
        q = 1.0 - p
        raw_f = (p / a) - (q / b)
        ev = p * b - q * a
        return {
            "mode": mode,
            "full_kelly": round(raw_f, 9),
            "half_kelly": round(0.5 * max(0.0, raw_f), 9),
            "quarter_kelly": round(0.25 * max(0.0, raw_f), 9),
            "expected_edge": round(ev, 9),
            "positive_edge": ev > 0,
        }
    if mode == "continuous":
        mu = _num(args.get("excess_return"), "excess_return")
        var = _num(args.get("variance"), "variance")
        if var <= 0:
            raise ValueError("variance must be > 0")
        raw_f = mu / var
        return {
            "mode": mode,
            "full_kelly": round(raw_f, 9),
            "half_kelly": round(0.5 * max(0.0, raw_f), 9),
            "quarter_kelly": round(0.25 * max(0.0, raw_f), 9),
            "positive_edge": mu > 0,
        }
    raise ValueError("mode must be 'discrete' or 'continuous'")


def _tool_bond_metrics(args: dict[str, Any]) -> dict[str, Any]:
    face = _num(args.get("face_value", 1000.0), "face_value")
    coupon_rate = _num(args.get("coupon_rate"), "coupon_rate")
    years = _num(args.get("years"), "years")
    freq = args.get("freq", 2)
    if isinstance(freq, bool) or not isinstance(freq, int) or freq < 1:
        raise ValueError("freq must be a positive integer")
    if face <= 0 or years <= 0 or coupon_rate < 0:
        raise ValueError("face_value and years must be > 0, coupon_rate >= 0")

    def _price_fn(y_annual: float) -> float:
        n_periods = max(1, int(round(years * freq)))
        c = face * coupon_rate / freq
        y = y_annual / freq
        total = 0.0
        for t in range(1, n_periods + 1):
            cf = c + (face if t == n_periods else 0.0)
            total += cf / ((1.0 + y) ** t)
        return total

    if args.get("ytm") is not None:
        ytm = _num(args["ytm"], "ytm")
        if ytm <= -freq:
            raise ValueError("ytm out of valid domain")
    elif args.get("price") is not None:
        target_price = _num(args["price"], "price")
        if target_price <= 0:
            raise ValueError("price must be > 0")
        solved = _solve_root_bracket(lambda y: _price_fn(y) - target_price, lo=-0.5, hi=5.0)
        if solved is None:
            raise ValueError("unable to solve YTM for given price")
        ytm = solved
    else:
        raise ValueError("provide either 'ytm' or 'price'")

    n_periods = max(1, int(round(years * freq)))
    c = face * coupon_rate / freq
    y = ytm / freq
    price = 0.0
    mac_num = 0.0
    conv_num = 0.0
    for t in range(1, n_periods + 1):
        cf = c + (face if t == n_periods else 0.0)
        pv = cf / ((1.0 + y) ** t)
        price += pv
        mac_num += (t / freq) * pv
        conv_num += (t * (t + 1) / (freq * freq)) * pv / ((1.0 + y) ** 2)
    macaulay = mac_num / price
    modified = macaulay / (1.0 + y)
    convexity = conv_num / price
    return {
        "face_value": round(face, 6),
        "coupon_rate": round(coupon_rate, 9),
        "years": round(years, 6),
        "freq": freq,
        "price": round(price, 6),
        "ytm": round(ytm, 9),
        "macaulay_duration": round(macaulay, 6),
        "modified_duration": round(modified, 6),
        "convexity": round(convexity, 6),
    }


_DISPATCH = {
    "npv_irr": _tool_npv_irr,
    "xirr_calc": _tool_xirr,
    "portfolio_risk": _tool_portfolio_risk,
    "kelly_fraction": _tool_kelly,
    "bond_metrics": _tool_bond_metrics,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return the standard SuperAI envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return _err(str(name), f"Unknown tool: {name}")
    if args is not None and not isinstance(args, dict):
        return _err(name, "args must be a JSON object")
    try:
        return _ok(name, handler(args or {}))
    except (ValueError, TypeError, ZeroDivisionError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="units_finance_irr")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps(_err(parsed.tool, f"Invalid JSON args: {exc}"), ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
