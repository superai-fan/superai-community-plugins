# BigInt Prime Lab / 大整数数论与素数工具箱

Pure-Python arbitrary-precision number-theory toolkit implementing deterministic/probabilistic Miller-Rabin primality testing, Pollard's rho factorization, extended Euclidean GCD/LCM and modular inverse, Chinese Remainder Theorem (CRT), Euler totient, and modular arithmetic helpers.

纯 Python 任意精度数论工具箱，提供 Miller-Rabin 素性检测、Pollard Rho 质因数分解、扩展欧几里得 GCD/LCM 与模逆元、中国剩余定理 (CRT)、欧拉函数及模运算辅助工具。

## Features / 核心功能

- **Primality Test (`check_prime`)**: Exact deterministic Miller-Rabin bases for integers below `3.317e24`, plus configurable rounds for huge integers and optional `next_prime` / `prev_prime` lookup.
- **Factorization (`factorize`)**: Trial division + Pollard's rho returning canonical prime factorization, divisor count `d(n)`, divisor sum `σ(n)`, and Euler totient `φ(n)`.
- **Extended GCD & Mod Inverse (`extended_gcd`)**: Multi-value GCD/LCM, Bézout coefficients `a*x + b*y = gcd(a, b)`, and modular inverse `a^-1 mod m`.
- **Chinese Remainder Theorem (`solve_crt`)**: Solves systems of congruences `x ≡ r_i (mod m_i)`, including non-coprime compatible systems with explicit contradiction diagnostics.
- **Modular Arithmetic (`mod_pow_ops`)**: Fast modular exponentiation `base^exp mod m`, Euler totient, and multiplicative order (for small moduli).

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `check_prime` | Miller-Rabin primality test and neighbor primes | Miller-Rabin 素性测试与相邻素数查找 |
| `factorize` | Prime factorization via trial division + Pollard rho | 质因数分解、约数个数与欧拉函数 |
| `extended_gcd` | GCD/LCM, Bézout coefficients, and modular inverse | 扩展欧几里得、贝祖系数与模逆元 |
| `solve_crt` | Solve general Chinese Remainder Theorem systems | 求解一般中国剩余定理同余方程组 |
| `mod_pow_ops` | Fast modular exponentiation and Euler totient | 快速模幂与欧拉函数/阶计算 |

## CLI Usage / 命令行用法

```bash
python -m src.bigint_prime_lab --list-tools
python -m src.bigint_prime_lab --tool solve_crt --args '{"congruences": [[2,3],[3,5],[2,7]]}'
```

## Python API Example / Python 调用示例

```python
from src.bigint_prime_lab import handle_tool

res = handle_tool("solve_crt", {"congruences": [[2, 3], [3, 5], [2, 7]]})
print(res["result"]["x"], res["result"]["modulus"])  # 23 105
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
