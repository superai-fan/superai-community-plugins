# ReAct Thought-Action-Observation Grader / ReAct 推理行动轨迹质量评分器

`superai-react-trace-score` is a pure-stdlib MCP plugin for grading ReAct agent traces on tool validity, grounding against observations, redundancy, efficiency, and final-answer verification.

本插件为纯 Python 3.12 标准库实现的 ReAct 轨迹质量评分器，可核查工具名幻觉、结论与观察证据对齐度、重复调用、步骤效率并输出对比榜单。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `grade_react_trace` | Scores a ReAct trace across tool validity, grounding, duplicate calls, observation coverage, and step efficiency with detailed penalties. | 对单条 ReAct 轨迹从工具合法性、证据支撑、重复调用、观察覆盖与步数效率维度打分并列出扣分明细。 |
| `check_grounding` | Checks which numeric values, IDs, and key terms in a final answer are supported by recorded observation outputs. | 核验最终回答中的数值、标识符与关键术语是否出现在工具观察结果中。 |
| `parse_react_text` | Parses raw `Thought: ... Action: ... Observation: ... Final Answer: ...` text transcripts into structured step objects. | 将原始 ReAct 文本转录解析为结构化步骤列表与最终回答。 |
| `compare_trace_batch` | Grades multiple ReAct traces and ranks them by overall quality score, grounding, and step count. | 批量评分多条 ReAct 轨迹并按综合质量分、证据对齐率与步数进行排序对比。 |

## CLI Usage / 命令行用法

```bash
python -m src.react_trace_score --list-tools
python -m src.react_trace_score --tool parse_react_text --args '{"text":"Thought: look up\nAction: search(q=revenue)\nObservation: revenue is 42\nFinal Answer: Revenue is 42."}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
