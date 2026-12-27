# Debate Argument Mapper / 讨论论证图谱提取器

Pure-Python 3.12 stdlib argument-map extractor, rhetorical fallacy checker, and balanced discussion synthesizer.
纯 Python 3.12 标准库讨论论证图谱提取、逻辑谬误检测与平衡综合总结插件。

- Homepage: <https://superai.fan/plugins/debate-arg-mapper>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Structured Argument Extraction**: Classifies EN/ZH discussion turns into `claim`, `evidence`, `counterargument`, and `assumption` nodes with speaker attribution.
  **论证要素分类**：将中英文讨论拆分为论点、论据、反驳与隐含假设。
- **Rhetorical Fallacy Hints**: Flags common cues for false dilemma, hasty generalization, ad hominem, slippery slope, appeal to authority, and strawman framing.
  **逻辑谬误提示**：检测二元对立、以偏概全、人身攻击、滑坡谬误与诉诸权威等表达。
- **Debate Balance Scoring**: Measures evidence-to-claim ratio, counterargument coverage, and participant balance across the discussion.
  **讨论均衡度评分**：评估论据支撑比、反驳覆盖率与多方发言平衡度。
- **Balanced Synthesis Export**: Emits structured Markdown or JSON synthesis briefs summarizing pros, cons, assumptions, and cautions.
  **平衡综合导出**：输出涵盖支持/反对理由、假设与风险提示的 Markdown 或 JSON 总结。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_argument_map` | Extract claims, evidence, counterarguments, and assumptions from a discussion. |
| `detect_rhetorical_fallacies` | Scan discussion turns for common rhetorical fallacy patterns. |
| `score_debate_balance` | Compute evidence ratio, counterargument share, and balance score. |
| `synthesize_discussion` | Produce a balanced synthesis summarizing key positions, evidence, and fallacies. |
| `render_argument_report` | Format an argument map or synthesis as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.debate_arg_mapper --list-tools
python -m src.debate_arg_mapper --tool extract_argument_map --args '{"transcript": "Alice: We should migrate because benchmarks show 35% lower latency.\nBob: However, migration assumes zero downtime."}'
```

## Python API Example / Python 调用示例

```python
from src.debate_arg_mapper import handle_tool

out = handle_tool(
    "synthesize_discussion",
    {
        "transcript": (
            "Alice: I propose adopting queue batching.\n"
            "Alice: Data shows 40% lower CPU usage.\n"
            "Bob: On the other hand, batching increases tail latency."
        ),
    },
)
print(out["ok"], out["result"]["balance"]["balance_score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
