# CSS Selector Lab / CSS 选择器实验室

Pure-Python 3.12 stdlib CSS selector parser, specificity calculator, HTML matcher, and cascade resolver.
纯 Python 3.12 标准库 CSS 选择器解析、权重计算、HTML 匹配与层叠裁决插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Selector Parsing & Specificity**: Parses combinators (` `, `>`, `+`, `~`), IDs, classes, tags, attribute selectors, pseudo-classes (including `:not()`, `:is()`, `:where()`, `:nth-child()`), and pseudo-elements, computing `(ID, class, element)` specificity tuples.
  **选择器解析与权重**：解析组合符、ID、类、标签、属性与伪类/伪元素，计算 `(ID, class, element)` 权重三元组。
- **HTML-Subset DOM Matching**: Builds a safe DOM tree using stdlib `html.parser` and matches CSS selectors offline with zero external dependencies.
  **HTML 子集匹配**：基于标准库 `html.parser` 构建 DOM 树并离线执行 CSS 选择器匹配。
- **Stylesheet Auditing**: Detects duplicate selectors, over-qualified rules, deep chains, `!important` usage, and unused selectors against provided HTML.
  **样式表审计**：检测重复选择器、过度限定、过深层级、`!important` 滥用及未匹配 HTML 的冗余规则。
- **Cascade Conflict Resolution**: Resolves winning CSS declarations per matched element using `!important`, specificity, and source order.
  **层叠冲突裁决**：综合 `!important`、权重与书写顺序计算元素各属性的最终生效值。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_selector` | Parse a CSS selector or selector list into compound tokens and combinators. |
| `calculate_specificity` | Compute and rank `(id, class, element)` specificity tuples for selectors. |
| `match_selector` | Match a CSS selector against raw HTML and return matching elements. |
| `audit_stylesheet` | Audit CSS rules for duplicates, over-qualification, `!important`, and unused selectors. |
| `resolve_cascade_winner` | Determine winning CSS property declarations across competing rules for HTML elements. |

## CLI Usage / 命令行用法

```bash
python -m src.css_selector_lab --list-tools
python -m src.css_selector_lab --tool calculate_specificity --args '{"selectors": ["#app .card > a:hover", "div a"]}'
```

## Python API Example / Python 调用示例

```python
from src.css_selector_lab import handle_tool

out = handle_tool("match_selector", {"selector": "ul > li.active", "html": "<ul><li class='active'>One</li><li>Two</li></ul>"})
print(out["ok"], out["result"]["match_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
