# Unit/Integration/E2E Test Pyramid Auditor (`test-pyramid-audit`)

单元测试金字塔比例与耗时审计器 — Pure Python stdlib MCP plugin classifying test cases into unit, integration, and E2E tiers, detecting healthy pyramid vs ice-cream-cone anti-patterns, flagging slow unit tests, and computing duration-balanced CI shard allocations (LPT bin-packing).

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `analyze_test_pyramid` | Classify tests into unit/integration/e2e tiers and score pyramid balance (0–100). | 将测试分为单元/集成/E2E 层级，评估比例与反模式（如倒三角）并评分。 |
| `flag_slow_tests` | Detect unit, integration, and E2E tests exceeding tier-specific latency thresholds. | 检测超过各层级耗时阈值的慢测试并估算拖慢比例。 |
| `plan_ci_shards` | Partition tests across N CI workers using longest-processing-time-first balancing. | 使用 LPT 算法将测试按耗时均衡分配到 N 个 CI 分片。 |
| `render_pyramid_report` | Render a Markdown test-pyramid health summary with sharding plan and action items. | 生成含金字塔健康度、慢测试与分片建议的 Markdown 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.test_pyramid_audit --list-tools
python -m src.test_pyramid_audit --tool analyze_test_pyramid --args '{"tests":[{"id":"tests/unit/test_a.py","duration":0.1}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `typing`).
- Pure analytics and bin-packing over JSON inputs; zero network or subprocess access.
