# Multilingual Notification Locale Parity / 多语种通知模板变量与复数规则审计器

`superai-notif-i18n-lint` is a pure Python 3.12 stdlib MCP plugin that audits multilingual notification catalogs for missing keys, `{var}`/`{{var}}` placeholder mismatches, plural-form gaps, and length expansion hazards (including RTL/CJK display checks).

`superai-notif-i18n-lint` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于审计多语种通知模板的词条完整性、占位符一致性、复数形态以及长度膨胀风险。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `audit_locale_parity` | Compares target locales against a base locale for missing keys, extra keys, and empty values. |
| `check_placeholder_consistency` | Extracts `{var}` / `{{var}}` placeholders and flags missing or unknown variables across locales. |
| `audit_plural_forms` | Checks plural-object entries for required CLDR-style forms (`one`/`other`, etc.). |
| `check_expansion_risks` | Flags translations whose visual width exceeds channel limits or base-text expansion ratios. |

## CLI Usage / 命令行用法

```bash
python -m src.notif_i18n_lint --list-tools
python -m src.notif_i18n_lint --tool audit_locale_parity --args '{"base_locale":"en","catalogs":{"en":{"welcome":"Hi {name}"},"zh":{"welcome":"你好 {name}"}}}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`json`, `argparse`, `re`, `unicodedata`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
