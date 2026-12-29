# remote-config-qa

**Feature-Flag & Remote-Config Rollout QA** / **远程配置与特性开关依赖及过期审计器**

Pure Python 3.12 stdlib plugin (`superai-remote-config-qa`, category `远程与移动端`, mode `cloud_mcp`) for auditing feature-flag registries, detecting dependency cycles, simulating deterministic rollout bucketing, and generating cleanup backlogs.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_feature_flags` | Flag stale 100%-rolled-out flags, expired flags, dead segments, missing owners, and kill-switch gaps. | 检查陈旧全量开关、过期开关、失效分群、负责人缺失与熔断开关缺口。 |
| `detect_flag_cycles` | Detect circular `depends_on` references, missing prerequisites, and deep dependency chains. | 检测开关循环依赖、缺失前置依赖与过深调用链。 |
| `simulate_flag_eval` | Deterministically evaluate a flag for a user ID and segment using SHA-256 bucketing. | 按确定性 SHA-256 分桶规则模拟指定用户与分群的开关求值。 |
| `render_flag_cleanup_md` | Render a Markdown cleanup summary report for audited flags. | 输出 Markdown 开关清理与整改优先级报表。 |

## CLI Usage / 命令行用法

```bash
python -m src.remote_config_qa --list-tools
python -m src.remote_config_qa --tool detect_flag_cycles --args '{"flags": [{"key": "a", "depends_on": ["b"]}, {"key": "b", "depends_on": ["a"]}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
