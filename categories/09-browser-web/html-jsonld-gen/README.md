# JSON-LD Snippet Generator / JSON-LD 结构化片段生成器

Pure-Python 3.12 stdlib generator and safe escaper for Schema.org JSON-LD rich-result snippets.
纯 Python 3.12 标准库 Schema.org JSON-LD 富摘要代码片段生成与安全转义插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Six Schema Builders**: Generates structured objects for `Article`, `Product`, `FAQPage`, `BreadcrumbList`, `SoftwareApplication`, and `HowTo`.
  **六大类型生成器**：内置 `Article`、`Product`、`FAQPage`、`BreadcrumbList`、`SoftwareApplication` 与 `HowTo` 模板。
- **HTML-Safe Escaping**: Escapes `</`, `<`, `>`, `&`, and Unicode line separators so embedded JSON-LD never prematurely closes enclosing markup.
  **安全嵌入转义**：转义 `</`、`<`、`>`、`&` 及行分隔符，防止破坏宿主 HTML。
- **`@graph` Bundling**: Combines multiple generated nodes into a single unified `@graph` payload for clean single-tag injection.
  **`@graph` 打包**：支持将多个实体节点合并为单一 `@graph` 结构。
- **Template & Field Inspection**: Returns required/recommended fields and example skeletons for each supported type.
  **模板与必填校验**：内置各类型必填/推荐属性清单与示例骨架。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_jsonld` | Build a validated, safely escaped JSON-LD node for one of the 6 supported types. |
| `build_howto_jsonld` | Build a structured `HowTo` guide with ordered `HowToStep` entries. |
| `build_faq_jsonld` | Build an `FAQPage` from concise `{question, answer}` pairs. |
| `bundle_jsonld_graph` | Combine multiple JSON-LD nodes into a single `@graph` HTML block. |
| `get_schema_template` | Return required, recommended, and sample fields for a supported type. |

## CLI Usage / 命令行用法

```bash
python -m src.html_jsonld_gen --list-tools
python -m src.html_jsonld_gen --tool get_schema_template --args '{"schema_type": "HowTo"}'
```

## Python API Example / Python 调用示例

```python
from src.html_jsonld_gen import handle_tool

out = handle_tool("build_faq_jsonld", {"items": [{"question": "Offline?", "answer": "Yes."}]})
print(out["ok"], "FAQPage" in out["result"]["html_block"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
