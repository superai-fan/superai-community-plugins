# TOML YAML INI Config Kit / 多格式配置转换与校验工具

Pure-Python 3.12 stdlib configuration converter, normalizer, flattener, schema validator, and semantic differ across TOML, YAML-subset, INI, and JSON.
纯 Python 3.12 标准库多格式配置转换、规范化、扁平化、Schema 校验与跨格式语义差分插件，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Cross-Format Conversion**: Reads TOML (via stdlib `tomllib`), YAML-subset, INI (via `configparser`), and JSON, and writes clean canonical output in any of the four formats.
  **跨格式互转**：支持 TOML、YAML 子集、INI 与 JSON 之间的解析与序列化。
- **Dotted-Key Flatten & Unflatten**: Converts nested dicts/lists into flat dotted paths or reconstructs nested config trees cleanly.
  **点号键扁平与还原**：在嵌套结构与扁平键值映射间无损切换。
- **Schema Validation**: Validates required fields, primitive/container types, enums, numeric bounds, and string regex patterns.
  **Schema 校验**：检查必填字段、类型约束、枚举、数值范围及正则模式。
- **Semantic Cross-Format Diff**: Compares two configs even when written in different formats, reporting added, removed, changed, and type-changed keys.
  **跨格式语义对比**：支持直接对比不同格式的两份配置并分类输出变更。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `convert_config` | Convert configuration text across `json`, `toml`, `yaml`, and `ini`. |
| `flatten_config` | Flatten nested config objects to dotted keys or unflatten dotted keys to objects. |
| `validate_config_schema` | Validate config content against a declarative type/required/bounds schema. |
| `diff_configs` | Compute semantic diff between two configs (same or different formats). |
| `normalize_config` | Parse and re-emit canonical sorted config with structural statistics. |

## CLI Usage / 命令行用法

```bash
python -m src.toml_yaml_ini_kit --list-tools
python -m src.toml_yaml_ini_kit --tool convert_config --args '{"content": "[app]\nport = 8080\n", "from_format": "toml", "to_format": "yaml"}'
```

## Python API Example / Python 调用示例

```python
from src.toml_yaml_ini_kit import handle_tool

out = handle_tool(
    "convert_config",
    {"content": '{"server": {"host": "localhost", "port": 8080}}', "from_format": "json", "to_format": "toml"},
)
print(out["ok"], out["result"]["output"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
