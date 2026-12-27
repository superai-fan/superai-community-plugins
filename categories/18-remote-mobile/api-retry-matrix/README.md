# api-retry-matrix

**Mobile Flaky-Network Retry & Circuit Planner / 弱网重试退避与熔断策略规划器**

Pure Python 3.12 stdlib plugin that helps mobile and edge clients design safe retry policies: evaluates retry eligibility across HTTP methods and status codes with idempotency checks, generates deterministic backoff/jitter schedules, simulates circuit-breaker (`closed` / `open` / `half_open`) transitions, and calculates retry amplification under cellular packet loss.

纯 Python 3.12 标准库插件：辅助移动端与边缘客户端制定安全重试策略，覆盖 HTTP 方法/状态码可重试矩阵与幂等键检查、退避抖动计划生成、熔断器三态仿真以及弱网重试风暴放大估算。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `evaluate_retry_decision` | Decide whether a given HTTP method + status code should retry and enforce idempotency rules. / 判断指定 HTTP 方法与状态码是否应重试及是否必须携带幂等键。 |
| `build_backoff_schedule` | Generate an attempt-by-attempt exponential backoff schedule with optional jitter and `Retry-After` floor. / 生成带抖动与 `Retry-After` 下限的逐次退避等待表。 |
| `simulate_circuit_breaker` | Simulate circuit-breaker `closed`/`open`/`half_open` transitions over a stream of call outcomes. / 模拟调用结果序列下熔断器的 `closed`/`open`/`half_open` 状态转移轨迹。 |
| `estimate_retry_amplification` | Calculate expected request amplification and retry-budget usage across failure probabilities. / 计算丢包失败率下的预期流量放大倍数与重试预算消耗。 |

## CLI Usage / 命令行用法

```bash
python -m src.api_retry_matrix --list-tools

python -m src.api_retry_matrix --tool evaluate_retry_decision --args '{"method":"POST","status_code":503,"has_idempotency_key":false}'
```

## Testing / 测试

```bash
python -m pytest -q
```
