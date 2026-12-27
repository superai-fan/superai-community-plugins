# Masonry vs Equal-Height Card Grid Solver (`superai-card-layout-sim`)

## English

Pure Python 3.12 standard-library MCP plugin for simulating variable-height card packing under shortest-column masonry versus equal-height CSS Grid rows, comparing dead-space percentages, total height, above-the-fold card counts, and side-by-side zero-CDN SVG diagrams.

### Tools

- `pack_masonry_columns`: Place cards greedily into the shortest column returning coordinates, column height variance, and dead-space percentage.
- `pack_equal_height_rows`: Pack cards row-by-row with uniform row heights matching the tallest card in each row.
- `compare_card_layouts`: Compare masonry vs equal-height rows and recommend the optimal strategy with quantified savings.
- `render_layout_comparison_svg`: Export a zero-CDN side-by-side inline SVG showing both layouts.

### CLI Usage

```bash
python -m src.card_layout_sim --list-tools
python -m src.card_layout_sim --tool pack_masonry_columns --args '{"heights":[180,260,120,240,140,200],"columns":3,"gap_px":16}'
python -m src.card_layout_sim --tool pack_equal_height_rows --args '{"heights":[180,260,120,240,140,200],"columns":3,"gap_px":16}'
python -m src.card_layout_sim --tool compare_card_layouts --args '{"heights":[180,320,140,280,120,220],"columns":3}'
python -m src.card_layout_sim --tool render_layout_comparison_svg --args '{"heights":[180,320,140,280,120,220],"columns":3}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的瀑布流与等高卡片网格布局求解器，零外部依赖、零 CDN 资源。

### 工具列表

- `pack_masonry_columns`：按最短列贪心策略模拟瀑布流排布，输出卡片坐标、列高差与留白占比。
- `pack_equal_height_rows`：按行等高策略模拟 CSS Grid 排布，统计行内浪费面积与首屏可见卡片数。
- `compare_card_layouts`：量化对比两种布局方案的总高度、留白率与阅读顺序权衡并给出推荐。
- `render_layout_comparison_svg`：导出零 CDN、并排对照的内联 SVG 布局图。

### 命令行用法

```bash
python -m src.card_layout_sim --list-tools
python -m src.card_layout_sim --tool compare_card_layouts --args '{"heights":[120,280,150,240,110,190],"columns":3}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
