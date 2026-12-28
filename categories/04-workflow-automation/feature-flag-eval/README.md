# Feature Flag Rollout Evaluator / 特性开关与灰度发布评估器

Pure-Python 3.12 stdlib deterministic feature-flag engine with targeting rules, SHA-256 percentage bucketing, mutually exclusive experiment groups, prerequisite dependencies, and blast-radius audits.
纯 Python 3.12 标准库确定性特性开关引擎，支持定向规则、SHA-256 稳定百分比分桶、互斥实验组、前置依赖与爆炸半径审计。

- Homepage: <https://superai.fan/plugins/feature-flag-eval>
- License: MIT

## Features / 核心功能

- **Deterministic Targeting & Bucketing**: Uses SHA-256 hashing (`0..100`) to consistently assign percentage rollouts and weighted variants across users.
  **确定性定向与分桶**：使用 SHA-256 哈希稳定分配灰度比例与多变体权重。
- **Prerequisites & Mutual Exclusion**: Honors parent flag prerequisites and mutually exclusive experiment group allocations.
  **前置依赖与互斥实验**：自动校验父开关前置依赖与互斥实验组流量区间。
- **Distribution Verification**: Measures actual vs target bucket rates across synthetic user samples.
  **分桶均匀度校验**：基于合成用户样本验证实际命中率与目标比例的偏差。
- **Blast-Radius Audit & Config Diff**: Detects cyclic dependencies, over-allocated mutex groups, and rollout percentage deltas across revisions.
  **爆炸半径审计与配置差异**：识别循环依赖、互斥组超配以及版本间灰度放量差异。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_flag` | Evaluate a single flag for a user context with reason and bucket score. |
| `evaluate_batch` | Evaluate a catalog of flags across multiple user contexts. |
| `check_bucketing_distribution` | Verify SHA-256 rollout uniformity against a target percentage. |
| `audit_rollout_safety` | Audit flags for cycles, mutex over-allocation, and stale configs. |
| `diff_flag_configs` | Compare baseline vs candidate flag catalogs for rollout deltas. |

## CLI Usage / 命令行用法

```bash
python -m src.feature_flag_eval --list-tools
python -m src.feature_flag_eval --tool check_bucketing_distribution --args '{"flag_key": "new_ui", "rollout_pct": 25, "sample_size": 500}'
```

## Python API Example / Python 调用示例

```python
from src.feature_flag_eval import handle_tool

flags = {"new_ui": {"enabled": True, "rollout_pct": 50, "variants": [{"name": "on", "weight": 100}]}}
out = handle_tool("evaluate_flag", {"flags": flags, "flag_key": "new_ui", "context": {"user_id": "u-123"}})
print(out["ok"], out["result"]["served"], out["result"]["reason"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
