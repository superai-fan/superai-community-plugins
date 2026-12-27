# CSS Color Tokens Consolidator (`superai-css-color-tokens`)

Offline CSS hardcoded-color extractor, near-duplicate clusterer, custom-property token proposer, and WCAG contrast helper.
离线提取 CSS 硬编码颜色、聚类近似色值、生成 CSS 自定义属性令牌并给出 WCAG 对比度评估。

## Features / 核心功能

- Parse hex (`#rgb`, `#rgba`, `#rrggbb`, `#rrggbbaa`), `rgb()`/`rgba()`, and `hsl()`/`hsla()` literals from CSS rules while ignoring existing `var(--*)` usages and comments.
- Cluster perceptually close colors via Euclidean RGB distance to expose accidental palette drift.
- Propose semantic CSS custom-property aliases (`:root { --color-*: ...; }`) and rewrite rules optionally.
- Compute WCAG 2.1 contrast ratios (AA/AAA) between foreground/background pairs or against white/dark surfaces.
- Produce a palette health summary with consolidation savings and drift recommendations.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `extract_css_colors` | Extract hardcoded hex, rgb/rgba, and hsl/hsla color values with occurrence counts and normalized hex. |
| `cluster_similar_colors` | Group near-identical colors using a configurable RGB Euclidean distance threshold. |
| `propose_color_tokens` | Generate semantic `:root` custom-property token definitions and a literal-to-token alias map. |
| `check_color_contrast` | Evaluate WCAG 2.1 contrast ratios for foreground/background color pairs (normal and large text). |
| `color_tokens_summary` | Combine extraction, clustering, token consolidation ratio, and contrast notes into a single report. |

## CLI Usage / 命令行用法

```bash
python -m src.css_color_tokens --list-tools
python -m src.css_color_tokens --tool extract_css_colors --args '{"css": "a { color: #3366cc; } b { color: rgb(52, 102, 203); }"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

css = ".btn { background: #2563eb; color: #ffffff; } .link { color: #2464ea; }"
res = handle_tool("color_tokens_summary", {"css": css, "distance_threshold": 12.0})
assert res["ok"] is True
print(res["result"]["proposed_token_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
