# Design Token Compiler (`superai-css-tok-compiler`)

Offline W3C DTCG-lite design-token JSON compiler producing CSS custom properties, Sass variables, and ES module exports.
离线将 W3C DTCG-lite 设计令牌 JSON 编译为 CSS 自定义属性、Sass 变量与 JS 常量，支持别名解析与主题差异对比。

## Features / 核心功能

- Flatten nested DTCG-lite token trees (`$value`, `$type`, `$description`) and resolve `{group.token}` alias references.
- Detect missing alias targets and circular reference chains cleanly.
- Compile resolved tokens into `:root` CSS custom properties, `$scss` Sass variables, or `export const` JS modules.
- Diff light vs dark (or base vs brand) token themes for added, removed, and changed values.
- Audit foreground/background color token pairs for WCAG 2.1 AA/AAA contrast compliance.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `resolve_tokens` | Flatten DTCG-lite token JSON, resolve `{alias}` references, and flag circular or missing refs. |
| `compile_tokens` | Compile DTCG-lite token JSON into `css`, `scss`, or `js` output formats. |
| `diff_token_themes` | Compare two token theme trees and report added, removed, and modified tokens. |
| `audit_token_contrast` | Evaluate WCAG 2.1 contrast ratios for pairs of color token paths. |
| `token_compiler_summary` | Produce resolved counts, alias/cycle health, CSS output, and contrast summary. |

## CLI Usage / 命令行用法

```bash
python -m src.css_tok_compiler --list-tools
python -m src.css_tok_compiler --tool compile_tokens --args '{"tokens": {"color": {"brand": {"$value": "#2563eb", "$type": "color"}}}, "format": "css"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

tokens = {
    "color": {
        "blue": {"500": {"$value": "#2563eb", "$type": "color"}},
        "primary": {"$value": "{color.blue.500}", "$type": "color"},
    }
}
res = handle_tool("compile_tokens", {"tokens": tokens, "format": "css"})
assert res["ok"] is True
print(res["result"]["output"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
