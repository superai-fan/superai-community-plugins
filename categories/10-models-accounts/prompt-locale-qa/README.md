# Multilingual Prompt Pack QA / 多语言提示词包一致性检查器

Pure-Python 3.12 stdlib auditor for multilingual prompt packs (`en`, `zh`, `ja`, `es`, `de`, etc.): checks placeholder parity, prohibition/requirement polarity drift, forbidden-term leaks, and token-expansion ratios.
纯 Python 3.12 标准库多语言提示词包审计器，对比多种语言版本间的占位符一致性、约束极性漂移、禁用词泄漏与 Token 膨胀比。

- Homepage: <https://superai.fan/plugins/prompt-locale-qa>
- License: MIT

## Features / 核心功能

- **Placeholder Parity Check**: Compares `{var}`, `{{var}}`, and `$var` placeholder sets across all locales against the source locale.
  **占位符一致性校验**：跨语种比对占位符集合，防止翻译遗漏或拼写篡改变量名。
- **Constraint Polarity Drift**: Counts prohibition cues (`never`, `禁止`, `禁止`/`しないで`, `nunca`, `niemals`) and mandatory cues (`must`, `必须`, `必ず`, `debe`, `muss`) across languages to flag softened or dropped rules.
  **约束极性漂移检测**：统计各语种禁止与强制约束数量，定位翻译过程中弱化或丢失的安全规则。
- **Forbidden-Term Leak Check**: Flags untranslated source-language leaks or prohibited terms inside target locales.
  **禁用词与未翻译泄漏**：检测目标语种中残留的禁止术语或未翻译片段。
- **Token-Expansion Telemetry**: Estimates token count per locale and flags translations expanding beyond configured budgets relative to the baseline locale.
  **Token 膨胀统计**：估算各语种 Token 数与相对基准语种的膨胀倍率。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_prompt_pack` | Audit a `{locale: prompt_text}` map against a base locale for parity, polarity, leaks, and expansion. |
| `check_placeholder_parity` | Compare placeholder variable sets across locales. |
| `check_constraint_polarity` | Compare prohibition and mandatory directive counts across supported languages. |
| `estimate_locale_expansion` | Compute heuristic token counts and expansion ratios relative to the base locale. |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_locale_qa --list-tools
python -m src.prompt_locale_qa --tool audit_prompt_pack --args '{"pack": {"en": "You must never leak {{data}}.", "zh": "请总结 {{data}}。"}, "base_locale": "en"}'
```

## Python API Example / Python 调用示例

```python
from src.prompt_locale_qa import handle_tool

out = handle_tool("check_placeholder_parity", {"pack": {"en": "Hi {{name}}", "zh": "你好 {{name}}"}})
print(out["ok"], out["result"]["all_aligned"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
