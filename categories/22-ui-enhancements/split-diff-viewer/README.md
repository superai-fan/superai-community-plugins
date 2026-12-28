# Side-by-Side Split Diff Viewer / 双栏分屏 Diff 对比视图

Part of the [SuperAI](https://superai.fan) open-source plugin ecosystem ([GitHub](https://github.com/superai-fan)).

## English

Pure-Python 3.12 stdlib MCP plugin that generates side-by-side split diffs with zero external dependencies:

- **`compute_split_diff`**: Aligns left/right lines (`equal`, `insert`, `delete`, `replace`), computes intraline character diff spans, and supports context folding.
- **`render_split_html`**: Outputs a 100% self-contained HTML split-diff table with line-number gutters, intraline `<mark>` highlighting, dark/light CSS custom properties, and strictly escaped content.
- **`diff_stats`**: Returns counts of added, deleted, modified, and unchanged lines plus hunk count and similarity ratio.

### CLI Usage

```bash
python -m src.split_diff_viewer --list-tools
python -m src.split_diff_viewer --tool diff_stats --args '{"old_text":"a\nb\n","new_text":"a\nc\n"}'
```

## 中文

纯 Python 3.12 标准库实现的双栏分屏 Diff 对比 MCP 插件，零外部依赖：

- **`compute_split_diff`**：对齐左右两栏文本行（`equal`、`insert`、`delete`、`replace`），计算行内字符级变更区间并支持上下文折叠。
- **`render_split_html`**：输出完全自包含的 HTML 双栏差异表，内置行号槽、行内 `<mark>` 高亮、深浅色 CSS 变量并严格转义内容。
- **`diff_stats`**：汇总新增、删除、修改、未变更行数、hunk 数量与相似度比例。

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
