# SVG Icon Optimizer / SVG 图标优化器

Pure-Python 3.12 standard-library SVG sanitizer and optimizer that removes unsafe elements and attributes, rounds floating-point coordinates, normalizes `viewBox`, minifies whitespace, and reports byte savings.

纯 Python 3.12 标准库实现的 SVG 安全清洗与优化器：自动剥离危险标签/事件属性/外链，舍入浮点坐标、补齐 `viewBox`、压缩空白并统计字节压缩率。

## Features / 核心特性

- **Security Sanitization (`optimize_svg`)**: Strips active elements (`script`, `foreignObject`, `iframe`, `object`, `embed`), `on*` event handler attributes, and unsafe/external `href` references.
- **Optimization & Normalization**: Removes comments and metadata, rounds numeric coordinates to configurable precision, derives missing `viewBox` from `width`/`height`, and minifies whitespace.
- **Audit Inspection (`audit_svg`)**: Reports potentially risky elements/attributes without modifying the input SVG.

## Tools / 工具规范 (SuperAI / MCP / DSH)

| Tool | Description |
|---|---|
| `optimize_svg` | Sanitize, normalize, and minify an SVG string with byte-savings statistics. |
| `audit_svg` | Inspect an SVG string for unsafe elements, event handlers, external links, and viewBox status. |

## CLI Usage / 命令行用法

```bash
python src/svg_icon_optimizer.py --list-tools
python src/svg_icon_optimizer.py --tool optimize_svg --args '{"svg": "<svg width=\"24\" height=\"24\"><rect x=\"1.2345\" y=\"2.3456\" width=\"20\" height=\"20\"/></svg>"}'
```

## Python API Example / Python 调用示例

```python
from svg_icon_optimizer import handle_tool

res = handle_tool("optimize_svg", {"svg": '<svg width="24" height="24"><circle cx="12.345" cy="12" r="8"/></svg>', "precision": 1})
assert res["ok"]
print(res["result"]["svg"], res["result"]["savings_pct"])
```

## License & Links / 许可证与链接

- License: MIT
- Homepage: [https://superai.fan](https://superai.fan)
- Repository: [https://github.com/superai-fan](https://github.com/superai-fan)
