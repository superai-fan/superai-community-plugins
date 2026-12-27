"""Pure-Python arbitrary-precision number-theory toolkit."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter
from typing import Any, Sequence

PLUGIN_ID = "superai-bigint-prime-lab"

_DET_BASES = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)
_SMALL_PRIMES = (
    2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97,
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_prime",
        "description": "Miller-Rabin primality test with optional next/prev prime lookup.",
        "input_schema": {
            "type": "object",
            "properties": {
                "n": {"type": "integer"},
                "rounds": {"type": "integer", "default": 20},
                "find_neighbors": {"type": "boolean", "default": False},
            },
            "required": ["n"],
        },
    },
    {
        "name": "factorize",
        "description": "Factorize integer via trial division + Pollard rho; compute phi(n) and divisors.",
        "input_schema": {
            "type": "object",
            "properties": {
                "n": {"type": "integer"},
            },
            "required": ["n"],
        },
    },
    {
        "name": "extended_gcd",
        "description": "Compute GCD/LCM, Bezout coefficients, and optional modular inverse.",
        "input_schema": {
            "type": "object",
            "properties": {
                "a": {"type": "integer"},
                "b": {"type": "integer"},
                "values": {"type": "array"},
                "mod_inverse": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "solve_crt",
        "description": "Solve a system of congruences x == r_i (mod m_i) via generalized CRT.",
        "input_schema": {
            "type": "object",
            "properties": {
                "congruences": {"type": "array", "description": "List of [remainder, modulus] pairs."},
            },
            "required": ["congruences"],
        },
    },
    {
        "name": "mod_pow_ops",
        "description": "Compute fast modular exponentiation base^exp mod m and Euler totient.",
        "input_schema": {
            "type": "object",
            "properties": {
                "base": {"type": "integer"},
                "exp": {"type": "integer"},
                "modulus": {"type": "integer"},
                "compute_order": {"type": "boolean", "default": False},
            },
            "required": ["base", "exp", "modulus"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _req_int(val: Any, label: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"{label} must be an integer")
    return val


def _is_prime(n: int, rounds: int = 20) -> bool:
    if n < 2:
        return False
    for p in _SMALL_PRIMES:
        if n == p:
            return True
        if n % p == 0:
            return False

    # Write n - 1 = d * 2^s
    d = n - 1
    s = 0
    while (d & 1) == 0:
        d >>= 1
        s += 1

    def _witness(a: int) -> bool:
        x = pow(a, d, n)
        if x == 1 or x == n - 1:
            return False
        for _ in range(s - 1):
            x = (x * x) % n
            if x == n - 1:
                return False
        return True

    # Deterministic for n < 3,317,044,064,679,887,385,961,981
    if n < 3317044064679887385961981:
        bases = [b for b in _DET_BASES if b < n]
        return all(not _witness(b) for b in bases)

    rng = random.Random(n & 0xFFFFFFFF)
    for b in _DET_BASES:
        if b < n and _witness(b):
            return False
    for _ in range(max(1, rounds)):
        a = rng.randrange(2, n - 1)
        if _witness(a):
            return False
    return True


def _pollard_rho(n: int) -> int:
    if n % 2 == 0:
        return 2
    if n % 3 == 0:
        return 3
    rng = random.Random(1337 + (n & 0xFFFF))
    while True:
        c = rng.randrange(1, n)
        x = rng.randrange(2, n)
        y = x
        d = 1
        while d == 1:
            x = (x * x + c) % n
            y = (y * y + c) % n
            y = (y * y + c) % n
            d = math.gcd(abs(x - y), n)
        if d != n:
            return d


def _factor_rec(n: int, out: list[int]) -> None:
    if n <= 1:
        return
    if _is_prime(n):
        out.append(n)
        return
    d = _pollard_rho(n)
    _factor_rec(d, out)
    _factor_rec(n // d, out)


def _factorize(n: int) -> dict[int, int]:
    if n <= 1:
        return {}
    factors: list[int] = []
    rem = n
    for p in _SMALL_PRIMES:
        while rem % p == 0:
            factors.append(p)
            rem //= p
    if rem > 1:
        _factor_rec(rem, factors)
    return dict(sorted(Counter(factors).items()))


def _egcd(a: int, b: int) -> tuple[int, int, int]:
    old_r, r = a, b
    old_s, s = 1, 0
    old_t, t = 0, 1
    while r != 0:
        q = old_r // r
        old_r, r = r, old_r - q * r
        old_s, s = s, old_s - q * s
        old_t, t = t, old_t - q * t
    if old_r < 0:
        return -old_r, -old_s, -old_t
    return old_r, old_s, old_t


def _totient_from_factors(factors: dict[int, int]) -> int:
    phi = 1
    for p, e in factors.items():
        phi *= (p - 1) * (p ** (e - 1))
    return phi


def _tool_check_prime(args: dict[str, Any]) -> dict[str, Any]:
    n = _req_int(args.get("n"), "n")
    rounds = _req_int(args.get("rounds", 20), "rounds")
    neighbors = bool(args.get("find_neighbors", False))
    prime = _is_prime(n, rounds=rounds)
    out: dict[str, Any] = {
        "n": str(n) if abs(n) > 10**15 else n,
        "is_prime": prime,
        "deterministic": n < 3317044064679887385961981,
    }
    if neighbors:
        nxt = max(2, n + 1)
        while not _is_prime(nxt, rounds=rounds):
            nxt += 1 if (nxt & 1) == 0 else 2
        prev = None
        if n > 2:
            cand = n - 1
            while cand >= 2 and not _is_prime(cand, rounds=rounds):
                cand -= 1
            prev = cand if cand >= 2 else None
        out["next_prime"] = str(nxt) if nxt > 10**15 else nxt
        out["prev_prime"] = str(prev) if (prev is not None and prev > 10**15) else prev
    return out


def _tool_factorize(args: dict[str, Any]) -> dict[str, Any]:
    n = _req_int(args.get("n"), "n")
    if n < 2:
        raise ValueError("n must be an integer >= 2")
    if n.bit_length() > 80:
        raise ValueError("n exceeds safe 80-bit limit for offline Pollard rho")
    factors = _factorize(n)
    div_count = 1
    div_sum = 1
    for p, e in factors.items():
        div_count *= e + 1
        div_sum *= (p ** (e + 1) - 1) // (p - 1)
    phi = _totient_from_factors(factors)
    return {
        "n": n,
        "is_prime": len(factors) == 1 and next(iter(factors.values())) == 1,
        "factors": {str(p): e for p, e in factors.items()},
        "divisor_count": div_count,
        "divisor_sum": div_sum,
        "euler_totient": phi,
    }


def _tool_extended_gcd(args: dict[str, Any]) -> dict[str, Any]:
    if args.get("values") is not None:
        raw_vals = args["values"]
        if not isinstance(raw_vals, list) or not raw_vals:
            raise ValueError("values must be a non-empty list of integers")
        vals = [_req_int(v, f"values[{i}]") for i, v in enumerate(raw_vals)]
        g = abs(vals[0])
        lcm = abs(vals[0])
        for v in vals[1:]:
            g = math.gcd(g, abs(v))
            lcm = (lcm // math.gcd(lcm, abs(v))) * abs(v) if (lcm and v) else 0
        return {"values": vals, "gcd": g, "lcm": lcm}

    a = _req_int(args.get("a"), "a")
    b = _req_int(args.get("b"), "b")
    g, x, y = _egcd(a, b)
    lcm = (abs(a) // g) * abs(b) if g > 0 else 0
    res: dict[str, Any] = {
        "a": a,
        "b": b,
        "gcd": g,
        "lcm": lcm,
        "bezout_x": x,
        "bezout_y": y,
        "check_identity": (a * x + b * y) == g,
    }
    if args.get("mod_inverse", False):
        if b <= 1:
            raise ValueError("modulus b must be > 1 for mod_inverse")
        res["mod_inverse"] = (x % b) if g == 1 else None
    return res


def _tool_solve_crt(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get("congruences")
    if not isinstance(raw, list) or not raw:
        raise ValueError("congruences must be a non-empty list of [remainder, modulus] pairs")
    r_cur = 0
    m_cur = 1
    parsed: list[list[int]] = []
    for idx, pair in enumerate(raw):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError(f"congruences[{idx}] must be [remainder, modulus]")
        ri = _req_int(pair[0], f"congruences[{idx}][0]")
        mi = _req_int(pair[1], f"congruences[{idx}][1]")
        if mi <= 0:
            raise ValueError(f"congruences[{idx}] modulus must be > 0")
        ri %= mi
        parsed.append([ri, mi])
        g, s, _ = _egcd(m_cur, mi)
        if (ri - r_cur) % g != 0:
            return {
                "solvable": False,
                "error": f"incompatible congruence at index {idx}: x == {ri} (mod {mi})",
                "x": None,
                "modulus": None,
            }
        step = mi // g
        k = ((ri - r_cur) // g * s) % step
        r_cur = r_cur + m_cur * k
        m_cur = m_cur * step
        r_cur %= m_cur

    return {
        "solvable": True,
        "x": r_cur,
        "modulus": m_cur,
        "verified": all((r_cur % mi) == ri for ri, mi in parsed),
    }


def _tool_mod_pow(args: dict[str, Any]) -> dict[str, Any]:
    base = _req_int(args.get("base"), "base")
    exp = _req_int(args.get("exp"), "exp")
    mod = _req_int(args.get("modulus"), "modulus")
    if mod <= 0:
        raise ValueError("modulus must be > 0")
    if exp < 0:
        g, inv, _ = _egcd(base, mod)
        if g != 1:
            raise ValueError("base is not invertible modulo modulus for negative exponent")
        result = pow(inv % mod, -exp, mod)
    else:
        result = pow(base, exp, mod)

    out: dict[str, Any] = {
        "base": base,
        "exp": exp,
        "modulus": mod,
        "result": result,
        "coprime": math.gcd(abs(base), mod) == 1,
    }
    if mod <= 10**12:
        phi = _totient_from_factors(_factorize(mod)) if mod >= 2 else 1
        out["euler_totient"] = phi
        if args.get("compute_order", False):
            if math.gcd(abs(base), mod) != 1:
                out["multiplicative_order"] = None
            elif mod == 1:
                out["multiplicative_order"] = 1
            else:
                # Test divisors of phi(mod)
                phi_factors = _factorize(phi)
                order = phi
                for p, e in phi_factors.items():
                    for _ in range(e):
                        if pow(base, order // p, mod) == 1:
                            order //= p
                        else:
                            break
                out["multiplicative_order"] = order
    return out


_DISPATCH = {
    "check_prime": _tool_check_prime,
    "factorize": _tool_factorize,
    "extended_gcd": _tool_extended_gcd,
    "solve_crt": _tool_solve_crt,
    "mod_pow_ops": _tool_mod_pow,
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
    parser = argparse.ArgumentParser(prog="bigint_prime_lab")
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
