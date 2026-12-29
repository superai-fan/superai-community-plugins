# Rule Decision Table Engine / DMN 规则决策表引擎

Pure-Python 3.12 stdlib DMN-inspired decision table validator, runner, conflict detector, and trace explainer.
纯 Python 3.12 标准库 DMN 风格规则决策表引擎，支持规则校验、批量求值、冲突与遮蔽检测以及触发追踪解释。

- Homepage: <https://superai.fan/plugins/rule-decision-table>
- License: MIT

## Features / 核心功能

- **Typed Condition Matching**: Supports `eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `in`, `between`, `regex`, and `any` on flat or nested dot-path fields.
  **类型化条件匹配**：支持 10 种常用比较、集合、区间与正则条件，兼容嵌套点路径字段。
- **DMN Hit Policies**: Supports `first`, `collect`, `priority`, and `unique` with optional default fallback outputs.
  **多命中策略**：支持 `first`、`collect`、`priority` 与 `unique` 策略及默认兜底输出。
- **Conflict & Shadowing Analysis**: Detects unreachable/shadowed rules, duplicate condition signatures, conflicting outputs, and `unique` policy overlap candidates.
  **冲突与遮蔽检测**：静态识别不可达规则、重复规则、输出冲突与唯一性策略违规风险。
- **Explainable Firing Trace**: Outputs condition-by-condition evaluation details explaining why each rule matched, missed, or short-circuited.
  **可解释触发追踪**：逐规则逐条件展示实际值、期望约束与命中/短路原因。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_table` | Validate decision table schema, operators, regex patterns, and rule IDs. |
| `evaluate_record` | Run a single record against a decision table under its hit policy. |
| `evaluate_batch` | Run multiple records and summarize hit distribution and unmatched rows. |
| `analyze_conflicts` | Detect shadowed, duplicate, conflicting, and overlapping rules. |
| `explain_trace` | Produce step-by-step condition matching trace for a record. |

## CLI Usage / 命令行用法

```bash
python -m src.rule_decision_table --list-tools
python -m src.rule_decision_table --tool evaluate_record --args '{"table": {"hit_policy": "first", "rules": [{"id": "r1", "when": {"score": {"gte": 80}}, "output": {"tier": "gold"}}]}, "record": {"score": 92}}'
```

## Python API Example / Python 调用示例

```python
from src.rule_decision_table import handle_tool

table = {
    "hit_policy": "first",
    "rules": [
        {"id": "vip", "when": {"spend": {"gte": 1000}}, "output": {"discount": 0.2}},
        {"id": "std", "when": {"spend": {"any": True}}, "output": {"discount": 0.05}},
    ],
}
out = handle_tool("evaluate_record", {"table": table, "record": {"spend": 1500}})
print(out["ok"], out["result"]["output"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
