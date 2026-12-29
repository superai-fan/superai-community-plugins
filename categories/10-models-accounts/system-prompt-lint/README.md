# System Prompt Quality Linter / 系统提示词静态检查器

Pure-Python 3.12 stdlib static linter for system prompts: detects contradictory directives, missing output-format specs, vague hedges, untrusted-input delimiter gaps, and runaway length.
纯 Python 3.12 标准库系统提示词静态检查器，识别相互冲突指令、缺失输出格式说明、模糊措辞、不可信输入边界缺失与篇幅膨胀。

- Homepage: <https://superai.fan/plugins/system-prompt-lint>
- License: MIT

## Features / 核心功能

- **Contradiction Detection**: Checks paired directive poles (`concise` vs `exhaustive`, `json only` vs `conversational`, `never ask questions` vs `ask clarifying questions`, `strictly factual` vs `be creative`).
  **指令冲突检测**：识别互斥约束对（如简短 vs 详尽、仅输出 JSON vs 自然对话、不要提问 vs 主动反问）。
- **Boundary & Trust Separation**: Checks whether prompts accepting user/tool/retrieved inputs declare explicit delimiters (XML tags, fences, markers).
  **边界与信任隔离**：检查含占位符或外部输入说明的提示词是否使用明确分隔符。
- **Output-Format & Completeness Check**: Flags missing output schema/format guidance, vague hedge density, and runaway token counts.
  **输出格式与完整性**：检测是否缺失输出格式说明、模糊词密度及过长膨胀。
- **Actionable Checklist**: Emits prioritized remediation steps and a 0–100 lint score.
  **可执行整改清单**：输出分级整改建议与 0–100 质量评分。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `lint_system_prompt` | Run full clarity, conflict, format, boundary, and length lint on a system prompt. |
| `detect_conflicts` | Check a prompt strictly for contradictory directive pairs. |
| `check_boundaries` | Inspect whether untrusted input placeholders/sections have explicit delimiters. |
| `score_clarity` | Measure hedge density, imperative ratio, and readability metrics. |

## CLI Usage / 命令行用法

```bash
python -m src.system_prompt_lint --list-tools
python -m src.system_prompt_lint --tool lint_system_prompt --args '{"prompt": "Be concise. Provide an exhaustive essay. Output JSON only."}'
```

## Python API Example / Python 调用示例

```python
from src.system_prompt_lint import handle_tool

out = handle_tool("lint_system_prompt", {"prompt": "You are a helper. Summarize {{doc}} in JSON."})
print(out["ok"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
