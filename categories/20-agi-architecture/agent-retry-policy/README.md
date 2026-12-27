# Agent Tool Failure Taxonomy & Retry Planner / 智能体工具失败分类与重试策略规划器

`superai-agent-retry-policy` is a pure-stdlib MCP plugin for classifying agent tool failures, recommending safe retry/fallback policies, simulating exponential backoff with deterministic jitter, and evaluating circuit-breaker state transitions.

本插件为纯 Python 3.12 标准库实现的智能体工具失败分类与重试规划器，支持错误归类、退避抖动模拟、熔断状态机推演与重试预算审计。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `classify_failure` | Classifies a tool error message/status code into a canonical failure class and recommends retry/repair/fallback actions. | 将工具错误消息或状态码归类为标准故障类型，并推荐重试、修参、降级或终止动作。 |
| `simulate_backoff` | Simulates exponential backoff with deterministic seeded full/equal jitter and checks cumulative retry latency budgets. | 模拟带确定性抖动的指数退避序列，并核验累计耗时是否超出预算。 |
| `evaluate_circuit_breaker` | Steps a `closed`/`open`/`half_open` circuit breaker through an event stream to verify trip and recovery transitions. | 在成功/失败事件流上推演熔断器状态机，核验熔断与半开恢复时机。 |
| `build_policy_matrix` | Compiles a declarative failure-to-policy matrix for an agent tool suite and audits unsafe retry configurations. | 生成工具集故障策略矩阵，并审计针对不可重试/非幂等错误的危险配置。 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_retry_policy --list-tools
python -m src.agent_retry_policy --tool classify_failure --args '{"error_message":"429 rate limit exceeded","idempotent":true}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
