# MCP Tool Catalog Token-Footprint Compressor / MCP 工具清单描述精简与省 Token 器

`superai-tool-schema-comp` is a pure-stdlib MCP plugin for measuring tool-catalog token footprint, losslessly compressing verbose descriptions and redundant metadata, and verifying contract parity.

本插件为纯 Python 3.12 标准库实现的 MCP 工具清单瘦身工具，支持单工具与全量 Token 开销分析、冗余元数据与描述精简以及压缩前后契约一致性校验。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `measure_footprint` | Reports per-tool and total estimated prompt tokens, highlighting top contributors and redundant keys. | 统计每个工具及总体的估算 Token 占用，定位高开销工具与冗余字段。 |
| `compress_catalog` | Compacts tool descriptions, strips `title`/`examples`/`$comment`, drops redundant `default` descriptions, and reports savings. | 精简工具描述、移除 `title`/`examples`/`$comment` 等非契约字段并统计节省比例。 |
| `verify_contract_parity` | Confirms tool names, property keys, types, enums, and `required` lists are 100% preserved after compression. | 验证压缩前后工具名、参数键、类型、枚举与 `required` 约束完全一致。 |
| `recommend_trim_targets` | Lists the highest-ROI tools to refactor or split to fit inside a target catalog token budget. | 针对目标 Token 预算给出最具性价比的拆分或瘦身工具建议列表。 |

## CLI Usage / 命令行用法

```bash
python -m src.tool_schema_comp --list-tools
python -m src.tool_schema_comp --tool measure_footprint --args '{"tools":[{"name":"ping","description":"Check health","inputSchema":{"type":"object","properties":{}}}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
