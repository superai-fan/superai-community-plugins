# Unused CSS Scanner & Pruner / 冗余 CSS 扫描与裁剪器

Pure-Python 3.12 stdlib CSS-vs-HTML unused selector scanner, duplicate detector, and safe CSS pruner.
纯 Python 3.12 标准库 CSS 冗余选择器扫描、重复声明检测与安全裁剪插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **HTML Token Extraction**: Safely collects all tags, classes, and IDs across one or more HTML documents using stdlib `html.parser`.
  **HTML 标记提取**：基于 `html.parser` 提取单页或多页 HTML 中出现的标签、类名与 ID 集合。
- **Dead Selector Detection**: Identifies CSS rules whose class, ID, or element tokens never appear in HTML, honoring dynamic class safelist patterns.
  **死选择器扫描**：定位未在 HTML 中引用的类、ID 与元素选择器，支持动态类名白名单。
- **Duplicate Declaration Check**: Flags repeated property definitions inside the same CSS rule block and duplicate identical selector blocks.
  **重复声明检查**：识别同规则块内重复属性及重复选择器定义。
- **Pruning & Byte Savings**: Reports unused rule share, estimated UTF-8 byte savings, and outputs a cleaned pruned stylesheet.
  **安全裁剪与体积估算**：计算冗余比例、可节省字节数并生成精简后的 CSS。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_html_tokens` | Extract unique tags, classes, and IDs from one or more HTML documents. |
| `scan_unused_css` | Compare CSS selectors against HTML tokens and estimate unused byte savings. |
| `find_duplicate_declarations` | Detect repeated property declarations and duplicate selector blocks in CSS. |
| `prune_unused_css` | Emit a pruned CSS string keeping matched and safelisted rules. |
| `css_usage_summary` | Return compact usage ratio, unused selector count, and byte-saving metrics. |

## CLI Usage / 命令行用法

```bash
python -m src.css_unused_scan --list-tools
python -m src.css_unused_scan --tool scan_unused_css --args '{"css": ".used{color:red} .dead{color:blue}", "html": "<div class=\"used\">Hi</div>"}'
```

## Python API Example / Python 调用示例

```python
from src.css_unused_scan import handle_tool

out = handle_tool("scan_unused_css", {"css": ".a { margin: 0; } .b { padding: 0; }", "html": "<p class='a'>ok</p>"})
print(out["ok"], out["result"]["unused_selectors"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
