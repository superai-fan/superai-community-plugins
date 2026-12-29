# Prompt Chain Evaluator / 提示词链评估器

Offline multi-step prompt-chain pipeline simulator built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线多步提示词链流水线仿真插件，零网络依赖。

## Features / 核心功能

- Validate intermediate input/output variable contracts and detect missing bindings, unused outputs, or circular dependencies.
- Simulate end-to-end chain execution with per-step failure/fallback modeling and cumulative reliability estimation.
- Quantify cumulative truncation loss across bounded token windows and highlight bottleneck stages.
- Compute step-level latency and cost waterfalls with sequential vs critical-path savings.

- 校验步骤间输入/输出变量契约，检测缺失绑定、未使用输出与循环依赖。
- 仿真端到端链式执行，支持单步失败与回退建模及累计可靠性估算。
- 量化各步骤上下文窗口截断造成的累计信息损耗，定位瓶颈步骤。
- 计算步骤级耗时与成本瀑布，并对比串行与关键路径开销。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_chain_contracts` | Verify variable bindings, types, and topological order across chain steps. | 校验提示词链步骤的变量绑定、类型兼容性与拓扑顺序。 |
| `simulate_chain` | Estimate end-to-end success probability, error propagation, and fallback coverage. | 估算端到端成功率、错误传播路径与回退覆盖率。 |
| `analyze_truncation_loss` | Compute per-step and cumulative token truncation loss against step limits. | 计算每步及累计 Token 截断损耗与高风险阶段。 |
| `compute_waterfall` | Generate step latency and cost waterfall metrics with critical-path totals. | 生成步骤耗时与成本瀑布数据及关键路径汇总。 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_chain_eval --list-tools
python -m src.prompt_chain_eval --tool validate_chain_contracts --args '{"initial_inputs": ["query"], "steps": [{"id": "s1", "inputs": ["query"], "outputs": ["summary"]}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "validate_chain_contracts",
    {
        "initial_inputs": ["doc"],
        "steps": [
            {"id": "extract", "inputs": ["doc"], "outputs": ["facts"]},
            {"id": "answer", "inputs": ["facts"], "outputs": ["reply"]},
        ],
    },
)
assert res["ok"] is True
print(res["result"]["valid"], res["result"]["execution_order"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
