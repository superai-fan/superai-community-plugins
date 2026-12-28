# Long-Context Risk Auditor / 长上下文衰减审计器

Pure-Python 3.12 stdlib analyzer for diagnosing long-context "lost-in-the-middle" exposure, duplicate context rot, recency bias, and weak structural anchors.
纯 Python 3.12 标准库长上下文风险审计器，检测“中间迷失”位置分布、重复段落腐烂、近因偏差及结构锚点缺失并输出重排建议。

- Homepage: <https://superai.fan/plugins/model-context-audit>
- License: MIT

## Features / 核心功能

- **Lost-in-the-Middle Scoring**: Locates critical instructions and target needles along the 0.0–1.0 context depth curve and flags buried middle-zone items (0.25–0.75).
  **中间迷失评分**：计算关键指令与检索目标在上下文中的相对深度，标出落在中间低注意力区的内容。
- **Duplicate & Context-Rot Audit**: Detects exact and near-duplicate paragraphs (Jaccard similarity) that dilute attention and waste window budget.
  **重复与腐烂审计**：识别精确或近似重复段落，估算冗余 Token 占比。
- **Attention-Anchor Density**: Measures markdown headings, XML delimiters, numbered rules, and explicit boundary markers per 1k tokens.
  **注意力锚点密度**：统计标题、分隔标签与编号规则的分布密度。
- **U-Curve Reordering Plan**: Proposes a bookend layout placing critical rules at the head and task/query/reminders at the tail.
  **U 型曲线重排方案**：自动将高重要性规则置顶、参考资料居中、核心提问与校验提醒置尾。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_context` | Audit a long prompt text for middle-zone depth, duplicates, anchors, and rot score. |
| `locate_needles` | Find exact relative depth and U-curve attention weight for target phrases/keywords. |
| `detect_duplicates` | Identify exact and near-duplicate paragraphs and compute wasted tokens. |
| `suggest_reorder` | Reorder labeled context segments into an attention-optimal bookend layout. |

## CLI Usage / 命令行用法

```bash
python -m src.model_context_audit --list-tools
python -m src.model_context_audit --tool audit_context --args '{"text": "# Rules\nAlways cite sources.\n\nData block A.\n\nData block A."}'
```

## Python API Example / Python 调用示例

```python
from src.model_context_audit import handle_tool

out = handle_tool("audit_context", {"text": "Intro.\n\nMiddle filler.\n\nMiddle filler.\n\nFinal rule."})
print(out["ok"], out["result"]["context_rot_score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
