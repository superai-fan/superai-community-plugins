# Persona Voice Linter / 人设与品牌语气一致性检查器

Pure-Python 3.12 stdlib auditor verifying assistant tone, formality, punctuation, prohibited phrases, and bilingual register consistency.
纯 Python 3.12 标准库助手人设、品牌语气、正式度、标点习惯与禁用词一致性审核插件。

- Homepage: <https://superai.fan/plugins/persona-voice-lint>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Voice Profile Linting**: Checks single or multi-turn assistant replies against configurable formality bounds, exclamation caps, prohibited/preferred phrases, and length ceilings.
  **品牌语气合规审核**：校验正式度范围、感叹号上限、禁用/推荐措辞与长度限制。
- **Formality & Contraction Ratio**: Measures formal vs casual vocabulary, EN contractions (`don't`, `we're`), and ZH register markers (`您` vs `你`, `您好` vs `哈喽`).
  **正式度与语体比例**：量化中英文正式与口语化表达占比。
- **Cross-Turn Drift Check**: Compares multiple assistant responses to flag sudden formality swings, punctuation spikes, or language mixing drift.
  **跨轮语体漂移检测**：识别多轮对话中语气突然变随性或生硬的波动。
- **Preset Profiles & Report**: Ships ready-made profiles (`enterprise`, `developer`, `friendly_support`, `concise_ops`) and renders Markdown/JSON audit reports.
  **内置预设与报告导出**：提供四类常见语气预设并输出 Markdown 或 JSON 审核报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `measure_voice_metrics` | Measure formality ratio, contractions, punctuation habits, and ZH register markers. |
| `lint_persona_voice` | Audit a response against a custom or preset brand-voice profile. |
| `check_multi_turn_consistency` | Detect tone/formality drift across a sequence of assistant replies. |
| `list_voice_presets` | Return built-in voice preset profiles and their rules. |
| `render_voice_audit_report` | Format a voice audit result as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.persona_voice_lint --list-tools
python -m src.persona_voice_lint --tool lint_persona_voice --args '{"text": "OMG!! We cant wait to fix that!!!", "preset": "enterprise"}'
```

## Python API Example / Python 调用示例

```python
from src.persona_voice_lint import handle_tool

out = handle_tool(
    "lint_persona_voice",
    {
        "text": "Thank you for contacting support. We will verify your invoice by Friday.",
        "preset": "enterprise",
    },
)
print(out["ok"], out["result"]["passed"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
