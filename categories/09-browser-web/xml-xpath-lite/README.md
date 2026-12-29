# XML & XPath-Lite Workbench / XML 与 XPath 查询工作台

Pure-Python 3.12 stdlib safe XML parser, XPath-lite query engine, formatter, structural differ, and schema inferrer.
纯 Python 3.12 标准库安全 XML 解析、XPath-lite 查询、格式化、结构对比与模式推断插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Entity-Safe Parsing**: Rejects `<!DOCTYPE` and `<!ENTITY` declarations prior to parsing with stdlib `xml.etree.ElementTree`.
  **实体安全解析**：在调用标准库 `ElementTree` 前严格拒收 `DOCTYPE`/`ENTITY` 声明。
- **XPath-Lite Queries**: Supports descendant `//`, wildcards `*`, attribute filters `[@attr='val']`, positional predicates `[1]`, `/@attr` extraction, and `/text()`.
  **XPath-lite 查询**：支持后代路径 `//`、通配符 `*`、属性谓词、位置下标、属性提取与文本提取。
- **Formatting & Diff**: Pretty-prints or minifies XML deterministically and diffs two XML trees at element, attribute, and text granularity.
  **格式化与差异对比**：确定性美化或压缩 XML，并按节点路径对比元素、属性与文本差异。
- **Schema Inference**: Summarizes element nesting, cardinality bounds, attribute names, and inferred primitive types.
  **结构模式推断**：自动推断节点层级、出现次数范围、属性集合及值类型。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_xml_summary` | Safely parse XML and return root, namespaces, depth, tags, and attribute summary. |
| `query_xpath_lite` | Query XML using ElementTree XPath-lite expressions, `/@attr`, or `/text()`. |
| `format_xml` | Pretty-print or minify XML with optional attribute sorting. |
| `diff_xml_trees` | Compare two XML documents structurally for added, removed, or changed nodes. |
| `infer_xml_schema` | Infer element relationships, cardinalities, attributes, and value types. |

## CLI Usage / 命令行用法

```bash
python -m src.xml_xpath_lite --list-tools
python -m src.xml_xpath_lite --tool query_xpath_lite --args '{"xml": "<root><item id=\"1\">hi</item></root>", "xpath": "//item[@id=\"1\"]/text()"}'
```

## Python API Example / Python 调用示例

```python
from src.xml_xpath_lite import handle_tool

out = handle_tool("query_xpath_lite", {"xml": "<catalog><book id='a'>Guide</book></catalog>", "xpath": "//book/@id"})
print(out["ok"], out["result"]["values"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
