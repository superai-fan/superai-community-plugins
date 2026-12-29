# Prompt Version Diff Viewer / 提示词版本差异分析器

Pure-Python 3.12 stdlib tool for diffing prompt template revisions, flagging dropped safety guardrails, checking placeholder parity, and measuring token/tone shifts.
纯 Python 3.12 标准库提示词版本差异与风险分析工具，支持对比约束增删、护栏规则丢失、占位符一致性、语气变化与 Token 增减。

- Homepage: <https://superai.fan/plugins/prompt-diff-viewer>
- License: MIT

## Features / 核心功能

- **Constraint & Guardrail Audit**: Extracts normative directives (`must`, `never`, `do not`, `必须`, `禁止`, etc.) and flags accidental removals across revisions.
  **约束与护栏审计**：自动提取强制性与安全约束语句，标出被误删的护栏规则。
- **Placeholder Parity Check**: Detects added or removed `{var}` and `{{var}}` placeholders to prevent runtime formatting breaks.
  **变量占位符校验**：比对 `{var}` 与 `{{var}}` 集合，预防上线后变量缺失。
- **Tone & Token Delta**: Measures assertiveness, hedging, and formatting directives alongside English/CJK heuristic token deltas and unified diffs.
  **语气与 Token 变化**：分析指令强硬度、礼貌/保守措辞及 Token 变化，并生成统一文本差异。
- **Risk Scoring**: Assigns a 0–100 revision risk score and verdict (`low`, `medium`, `high`) to support prompt review gates.
  **风险评分**：生成 0–100 修订风险分与等级结论，便于提示词评审卡点。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `diff_prompts` | Compare baseline and revised prompts across constraints, placeholders, tone, tokens, and risk. |
| `check_placeholders` | Extract and compare `{var}` / `{{var}}` placeholder sets between two templates. |
| `extract_constraints` | List directive and guardrail sentences extracted from a prompt template. |
| `batch_diff_suite` | Compare multiple named prompt pairs and summarize suite-wide risk levels. |
| `render_review_markdown` | Render a `diff_prompts` output as a concise Markdown review note. |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_diff_viewer --list-tools
python -m src.prompt_diff_viewer --tool diff_prompts --args '{"before": "You must never share secrets. Hello {user}.", "after": "Hello {user}."}'
```

## Python API Example / Python 调用示例

```python
from src.prompt_diff_viewer import handle_tool

out = handle_tool(
    "diff_prompts",
    {"before": "You must reply in JSON for {topic}.", "after": "Reply about {topic}."},
)
print(out["ok"], out["result"]["risk_level"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
