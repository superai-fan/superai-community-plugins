# Reasoning Trace Redundancy & Step Pruner / 推理链冗余步骤剪枝与精简分析器

`superai-cot-step-pruner` is a pure-stdlib MCP plugin for pruning redundant premises, circular self-checks, and filler steps from chain-of-thought reasoning traces while preserving conclusion fidelity.

本插件为纯 Python 3.12 标准库实现的推理链冗余剪枝工具，可检测重复前提、循环核对与过渡废话，计算可压缩率并输出精简推理骨架。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `prune_trace` | Classifies reasoning steps (`essential`, `duplicate`, `filler`, `circular_recheck`), prunes redundancy, and reports token savings. | 将推理步骤分类为关键、重复、填充与循环自检，剪除冗余并输出 Token 节省比。 |
| `extract_skeleton` | Extracts a compact numbered reasoning skeleton containing only core premises, calculations, and final conclusion. | 提取仅保留核心前提、推导与最终结论的紧凑推理骨架。 |
| `analyze_redundancy` | Measures step-level Jaccard repetition matrix, filler ratio, and compressibility score across a reasoning trace. | 计算步骤间 Jaccard 重复度、填充词占比与整体可压缩性评分。 |
| `compare_traces` | Compares concise vs verbose reasoning traces on token cost, step count, redundancy, and conclusion parity. | 对比精简与冗长推理轨迹的 Token 成本、步数、冗余度及结论一致性。 |

## CLI Usage / 命令行用法

```bash
python -m src.cot_step_pruner --list-tools
python -m src.cot_step_pruner --tool prune_trace --args '{"steps":["Let me think carefully.","Revenue is 100 and cost is 60.","Revenue is 100 and cost is 60.","Therefore profit is 40."]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
