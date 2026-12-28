# HTML DOM Structural Differ / HTML DOM 结构对比器

Pure-Python 3.12 stdlib structural HTML DOM tree parser, normalizer, and differ.
纯 Python 3.12 标准库 HTML DOM 结构树解析、归一化与差异对比插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Whitespace & Attr-Order Normalization**: Builds canonical DOM trees via stdlib `html.parser`, sorting attributes and class tokens while collapsing insignificant whitespace.
  **空白与属性顺序归一化**：通过标准库 `html.parser` 构建规范 DOM 树，排序属性与类名并折叠无关空白。
- **Structural Tree Diff**: Detects added, removed, and moved nodes, attribute additions/removals/updates, and text modifications.
  **结构化树对比**：识别新增、删除与移动节点，以及属性与文本变更明细。
- **Ignore Filters**: Optionally strips specified attributes (e.g., `data-reactid`, `nonce`) or tags (e.g., comments, `<style>`) before diffing.
  **忽略规则过滤**：支持忽略动态属性或指定标签，减少快照比对噪音。
- **Markdown Diff & Equivalence Check**: Computes structural similarity ratio and renders crisp JSON or Markdown diff summaries.
  **相似度与 Markdown 报告**：输出结构相似度评分及可读的 JSON/Markdown 差异报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `normalize_dom` | Canonicalize HTML into a deterministic DOM tree and formatted string. |
| `diff_html_dom` | Compare two HTML documents structurally and report all node, attr, and text diffs. |
| `check_dom_equivalent` | Check whether two HTML snippets are structurally identical after normalization. |
| `render_diff_markdown` | Format structural HTML DOM diffs as a readable Markdown report. |
| `dom_stats` | Compute element counts, depth, tag histogram, and text length for HTML. |

## CLI Usage / 命令行用法

```bash
python -m src.html_diff_dom --list-tools
python -m src.html_diff_dom --tool check_dom_equivalent --args '{"html_a": "<div class=\"b a\" id=\"x\">hi</div>", "html_b": "<div id=\"x\" class=\"a b\"> hi </div>"}'
```

## Python API Example / Python 调用示例

```python
from src.html_diff_dom import handle_tool

out = handle_tool("diff_html_dom", {"html_a": "<div><p>Old</p></div>", "html_b": "<div><p>New</p></div>"})
print(out["ok"], out["result"]["summary"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
