# Omni Format Convert · 全能格式互转器

Pure-Python 3.12 stdlib bidirectional converter for structured data formats: JSON, CSV, TSV, INI, XML, simple YAML, TOML, and Markdown tables.

纯 Python 3.12 标准库实现的结构化数据双向格式互转插件，支持 JSON、CSV、TSV、INI、XML、简易 YAML、TOML 与 Markdown 表格。

Homepage: [SuperAI Plugins](https://superai.fan) · Source: [SuperAI Open-Source Community](https://github.com/superai-fan)

## Features / 功能特性

- Bidirectional conversion across `json`, `csv`, `tsv`, `ini`, `xml`, `yaml`, `toml`, and `markdown` tables.
- Automatic format detection (`detect_format`) with confidence scores and reasons.
- Syntax validation (`validate_format`) returning structural summaries.
- Safe XML parsing that rejects DTD/ENTITY declarations.
- Zero external dependencies and zero network access.

- 支持 `json`、`csv`、`tsv`、`ini`、`xml`、`yaml`、`toml`、`markdown` 表格双向转换。
- 支持自动格式检测与置信度说明。
- 支持格式校验并返回结构摘要。
- XML 解析拒绝 DTD/ENTITY 声明，防止实体扩展风险。
- 零第三方依赖、零网络访问。

## MCP / SuperAI Tools

- `convert_format`: Convert data between two supported formats (`content`, `source_format`, `target_format`, `pretty`).
- `detect_format`: Detect the most likely format of input text (`content`).
- `validate_format`: Validate input text against a specified format (`content`, `format`).

## CLI Usage / 命令行用法

```bash
python -m src.omni_format_convert --list-tools
python -m src.omni_format_convert --tool convert_format --args '{"content":"name,age\nAlice,30","source_format":"csv","target_format":"json"}'
```

## Python API Example / Python API 示例

```python
from src import handle_tool

res = handle_tool(
    "convert_format",
    {
        "content": "a,b\n1,2\n3,4",
        "source_format": "csv",
        "target_format": "markdown",
    },
)
print(res["result"]["output"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
