# SVG Icicle Partition Explorer / SVG 冰柱层级空间分布图

Pure-Python top-down partitioned icicle tree-map and disk/memory explorer SVG generator with zero network calls and zero third-party dependencies.
纯 Python 自顶向下冰柱层级分区图与磁盘/内存占比浏览 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Proportional Tree Partition / 等比例树分区**: Computes recursive subtree totals, shares, depths, and `(x_frac, w_frac)` spans with optional `min_pct` pruning.
- **Heavy-Subtree Ranking / 重型子树排行**: Identifies top-K largest directories/modules and concentration share.
- **Tree Balance Diagnostics / 层级均衡分析**: Measures max depth, average branching factor, leaf count, and largest/smallest leaf skew.
- **Accessible SVG / 无障碍 SVG**: Renders top-down horizontal icicle bars colored by depth or top branch with truncated labels and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Outputs a top-partition inventory table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_icicle_partition` | Compute proportional `(x_frac, w_frac, depth)` spans from a tree. / 计算层级树的等比例分区坐标。 |
| `find_heavy_subtrees` | Rank top-K largest non-root subtrees and leaves. / 排序前 K 个最大子树与叶节点。 |
| `summarize_tree_balance` | Compute max depth, leaf count, branching factor, and skew. / 计算树最大深度、叶数、分支度与偏态。 |
| `render_icicle_svg` | Render accessible dark/light top-down icicle explorer SVG. / 渲染明暗主题无障碍冰柱空间分布图 SVG。 |
| `export_icicle_markdown` | Export top partitions as a Markdown table. / 导出主要分区占比 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_icicle_flame --list-tools
python -m src.svg_icicle_flame --tool find_heavy_subtrees --args '{"tree":{"name":"root","children":[{"name":"src","size":120},{"name":"assets","size":80}]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

tree = {
    "name": "repo",
    "children": [
        {"name": "src", "children": [{"name": "core", "size": 120}, {"name": "ui", "size": 80}]},
        {"name": "assets", "size": 140},
        {"name": "tests", "size": 60},
    ],
}
result = handle_tool("render_icicle_svg", {"tree": tree, "title": "Repo Footprint", "theme": "dark"})
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
