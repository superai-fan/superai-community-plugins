# Message Template i18n / 多语言消息模板引擎

Safe multi-language notification and chat template engine featuring strict `{var}` interpolation (no attribute/item traversal), pluralization rules, missing-key linting, and BCP-47 fallback-locale resolution.

安全的多语言通知与对话模板引擎，支持严格的 `{var}` 变量插值（阻止属性访问与越权表达式）、复数规则、缺失键与占位符检查及 BCP-47 回退语言解析。

## Features / 核心特性

- **Safe Interpolation**: Pure regex/scanner replacement for `{var}` and `{var|default}` — blocks dunder/attribute traversal completely.
- **Pluralization Support**: Resolves dict-based plural objects (`zero`/`one`/`other`) and inline `{count, plural, zero {...} one {...} other {...}}` expressions.
- **Catalog Linter**: Compares every locale against the base locale for missing keys, extra keys, placeholder mismatches, empty templates, and unbalanced braces.
- **Fallback-Locale Resolver**: Normalizes BCP-47 tags (e.g., `zh_CN` -> `zh-CN` -> `zh` -> `en`) and returns the exact resolution chain.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `render_template` | Render a localized message template with safe `{var}` interpolation, plural rules, and locale fallback. |
| `lint_templates` | Audit a multi-locale template catalog for missing keys, extra keys, placeholder mismatches, and syntax errors. |
| `resolve_locale_chain` | Resolve the best matching locale from available catalog locales using BCP-47 fallback rules. |

## CLI Usage / 命令行用法

```bash
python -m src.msg_template_i18n --list-tools
python -m src.msg_template_i18n --tool render_template --args '{"catalog":{"en":{"hello":"Hi {name}!"}},"key":"hello","locale":"en-US","variables":{"name":"Alice"}}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool(
    "render_template",
    {
        "catalog": {
            "en": {"alerts": {"one": "{count} alert", "other": "{count} alerts"}},
            "zh": {"alerts": "{count} 条告警"},
        },
        "key": "alerts",
        "locale": "en-GB",
        "variables": {"count": 3},
    },
)
assert res["ok"] is True
```

## Links & License

- Homepage: https://superai.fan/plugins/msg-template-i18n
- Community: https://github.com/superai-fan
- License: MIT
