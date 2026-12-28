# i18n ICU & Plural Linter / i18n 复数与 ICU 消息校验器

Pure-Python 3.12 stdlib validator, locale catalog differ, preview renderer, and UI expansion-risk analyzer for CLDR pluralization and ICU-lite message strings.
纯 Python 3.12 标准库 CLDR 复数规则与 ICU-lite 消息格式校验、多语言词条对比、渲染预览与界面膨胀风险分析工具。

- Homepage: <https://superai.fan/plugins/i18n-plural-lint>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **ICU-Lite Message Parsing**: Parses nested `{var}`, `{count, plural, ...}`, and `{g, select, ...}` syntax with balanced-brace validation.
  **ICU-lite 语法解析**：解析嵌套占位符、`plural` 与 `select` 分支并校验括号平衡。
- **CLDR Plural Branch Auditing**: Enforces required `other` branches and checks locale-specific plural categories (`en`/`de`/`fr`, `zh`/`ja`/`ko`, `ru`/`pl`, `ar`).
  **CLDR 复数分支检查**：强制检查 `other` 兜底分支并按语系校验必要复数类别。
- **Cross-Locale Parity Diff**: Detects missing/extra keys, mismatched placeholder sets, invalid ICU syntax, and untranslated duplicates between source and target catalogs.
  **跨语言一致性对比**：识别缺失词条、占位符不匹配、语法错误与未翻译残留。
- **Preview & Expansion Risk**: Renders concrete sample messages and estimates translation length expansion risks against UI character budgets.
  **预览渲染与膨胀估算**：支持带值渲染预览及目标语言长度膨胀截断告警。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_icu_message` | Parse an ICU-lite message into AST, placeholders, and branch metadata. |
| `validate_icu_message` | Validate ICU syntax, `other` branch presence, and CLDR plural categories. |
| `compare_locale_catalog` | Compare source and target translation catalogs for parity and mismatches. |
| `render_icu_preview` | Render an ICU-lite message with concrete runtime values for preview. |
| `audit_expansion_risk` | Estimate target-locale length expansion and UI truncation risks. |

## CLI Usage / 命令行用法

```bash
python -m src.i18n_plural_lint --list-tools
python -m src.i18n_plural_lint --tool validate_icu_message --args '{"message": "{count, plural, one {# file} other {# files}}", "locale": "en"}'
```

## Python API Example / Python 调用示例

```python
from src.i18n_plural_lint import handle_tool

out = handle_tool("render_icu_preview", {"message": "{count, plural, =0 {No items} one {# item} other {# items}}", "values": {"count": 3}})
print(out["ok"], out["result"]["rendered"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
