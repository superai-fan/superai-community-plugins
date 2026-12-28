# Handoff Brief Generator / 会话交接简报生成器

Pure-Python 3.12 stdlib synthesizer turning multi-turn transcripts into structured shift-handoff and escalation briefs.
纯 Python 3.12 标准库离线插件，将多轮双语会话转换为结构化交接与升级简报。

- Homepage: <https://superai.fan/plugins/handoff-brief-gen>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **7-Section Brief Extraction**: Extracts goal, current state, completed decisions, constraints, open questions, next actions, and risks from EN/ZH transcripts or message arrays.
  **七维交接简报提炼**：从双语文本或消息数组中提取目标、当前状态、已定决策、约束条件、开放问题、下一步行动与风险。
- **Completeness Scoring**: Evaluates brief quality with weighted section coverage, action-owner specificity, and concrete recommendations.
  **完整度评分**：按权重评估关键章节覆盖率与行动项清晰度，并输出改进建议。
- **Shift-to-Shift Diff**: Compares consecutive handoff briefs to highlight new/resolved questions, decisions, risks, and action items.
  **跨班次差异对比**：对比前后两份简报的新增与已解决项。
- **Escalation Packets & Rendering**: Emits concise escalation summaries and renders Markdown or JSON handoff documents.
  **升级包与多格式输出**：生成升级摘要并输出 Markdown 或 JSON 文档。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_handoff_brief` | Build a structured 7-section handoff brief from a transcript or messages list. |
| `score_brief_completeness` | Score completeness and highlight missing sections or quality gaps. |
| `diff_handoff_briefs` | Compare previous and current briefs for delta tracking. |
| `render_handoff_brief` | Render a brief object as Markdown or JSON. |
| `generate_escalation_summary` | Produce a focused escalation packet with risks, questions, and timeline. |

## CLI Usage / 命令行用法

```bash
python -m src.handoff_brief_gen --list-tools
python -m src.handoff_brief_gen --tool build_handoff_brief --args '{"transcript": "Alice: Goal is to stabilize checkout latency. Bob: Decided to pause rollout until p95 drops below 400ms."}'
```

## Python API Example / Python 调用示例

```python
from src.handoff_brief_gen import handle_tool

out = handle_tool(
    "build_handoff_brief",
    {
        "transcript": "Lead: Goal is to cut queue lag.\nOps: Status is currently draining backlog.\nDev: Next step Alice will verify retry backoff.",
        "audience": "incident",
    },
)
print(out["ok"], out["result"]["completeness"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
