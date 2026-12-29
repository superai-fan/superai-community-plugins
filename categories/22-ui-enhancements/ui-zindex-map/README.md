# CSS Stacking-Context & Z-Index Scale Map (`ui-zindex-map`)

CSS 层叠上下文与 Z-Index 标尺映射器。

Pure Python 3.12 stdlib CSS analyzer that extracts `z-index` declarations and stacking-context triggers (`transform`, `opacity < 1`, `filter`, `isolation: isolate`, `position: fixed/sticky`, `will-change`, `contain`, `backdrop-filter`), detects magic numbers (`9999`, `99999`), duplicate layer collisions, and `z-index` without positioning, and maps selectors onto a clean design-token scale.

纯 Python 3.12 标准库实现的 CSS 层级分析工具，提取 `z-index` 与层叠上下文触发属性，定位魔法数字、同层冲突与无效定位，并生成推荐的 `:root` `--z-*` 变量标尺。

## MCP Tools / 工具列表

1. **`extract_stacking_map`**: Scans CSS text for all rules declaring `z-index` or creating a new stacking context, returning line numbers, values, trigger properties, and positioning status.
   扫描 CSS 中所有声明 `z-index` 或触发层叠上下文的规则，返回行号、层级值、触发属性及定位状态。
2. **`audit_zindex_risks`**: Audits CSS for magic-number z-index inflation, duplicate non-zero collisions, negative z-index traps, `z-index` without positioning context, and modal/tooltip ordering issues.
   审计魔法数字膨胀、重复层级冲突、负值陷阱、未定位的无效 `z-index` 及弹窗/提示层序倒置问题。
3. **`propose_zindex_scale`**: Maps extracted selectors onto semantic CSS custom property tokens (`--z-base`, `--z-dropdown`, `--z-sticky`, `--z-overlay`, `--z-modal`, `--z-popover`, `--z-toast`, `--z-tooltip`) and outputs a `:root` snippet.
   将现有选择器映射至语义化 `--z-*` 层级标尺并输出 `:root` 变量定义代码。
4. **`render_zindex_svg`**: Renders a zero-CDN inline SVG layer ladder visualizing active selectors sorted by z-index and highlighting collisions or magic numbers.
   生成零外部 CDN 的内嵌 SVG 层叠阶梯图，直观展示各选择器层级及冲突/魔法数标记。

## CLI Usage / 命令行用法

```bash
python -m src.ui_zindex_map --list-tools
python -m src.ui_zindex_map --tool extract_stacking_map --args '{"css":".modal { position: fixed; z-index: 9999; } .card { transform: translateZ(0); }"}'
python -m src.ui_zindex_map --tool audit_zindex_risks --args '{"css":".a { position: relative; z-index: 9999; } .b { z-index: 50; }"}'
python -m src.ui_zindex_map --tool propose_zindex_scale --args '{"css":".dropdown { position: absolute; z-index: 42; } .toast { position: fixed; z-index: 9999; }"}'
python -m src.ui_zindex_map --tool render_zindex_svg --args '{"css":".header { position: sticky; z-index: 20; } .modal { position: fixed; z-index: 500; }"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
