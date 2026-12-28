# SVG Flame Graph / SVG 火焰图与冰柱图

Pure-Python folded-stack profiling flamegraph and icicle chart SVG generator with zero network calls and zero third-party dependencies.
纯 Python 折叠调用栈火焰图与冰柱图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Folded-Stack Parsing / 折叠栈解析**: Parses `frameA;frameB;frameC 42` folded-stack lines into a hierarchical sample tree with self and total counts.
- **Flame & Icicle Layouts / 火焰与冰柱双布局**: Produces width-proportional frames in either bottom-up `flame` or top-down `icicle` mode with `min_pct` pruning.
- **Search Highlighting / 搜索高亮**: Highlights matching frames by substring, dims non-matches, and reports total/matched sample percentages.
- **Hotspot Summary / 热点函数分析**: Ranks top-K self-time hotspot functions and deepest call stacks.
- **Accessible SVG / 无障碍 SVG**: Renders warm flame or cool icicle palettes, truncated labels, and `<title>` tooltips in `light`/`dark` themes.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `parse_folded_stacks` | Parse folded-stack profiling lines into a sample tree. / 解析折叠调用栈文本为采样树。 |
| `build_flame_frames` | Compute proportional frame layout for `flame` or `icicle` mode. / 计算火焰图或冰柱图的等比例帧布局。 |
| `search_stack_frames` | Highlight matching frames and report matched sample share. / 搜索匹配帧并统计采样占比。 |
| `summarize_hotspots` | Rank top-K self-time hotspots and deepest stack paths. / 排序自身耗时前 K 热点与最深调用链。 |
| `render_flame_svg` | Render accessible dark/light flamegraph or icicle SVG. / 渲染明暗主题无障碍火焰图或冰柱图 SVG。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_flame_graph --list-tools
python -m src.svg_flame_graph --tool summarize_hotspots --args '{"folded":"main;render;draw 30\nmain;parse 20"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

folded = "main;handle;db_query 45\nmain;handle;serialize 15\nmain;gc_sweep 10"
result = handle_tool(
    "render_flame_svg",
    {"folded": folded, "layout": "flame", "search": "db_", "title": "CPU Profile", "theme": "dark"},
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
