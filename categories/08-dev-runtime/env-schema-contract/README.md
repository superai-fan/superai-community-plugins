# Environment Schema Contract Validator / 环境变量契约校验与文档生成器

Pure-Python 3.12 stdlib offline environment variable configuration validator, diff checker, and typed documentation generator. Operates strictly on passed text strings and never reads host files.
纯 Python 3.12 标准库离线环境变量配置契约校验、差异比对与文档生成插件；仅处理传入文本，绝不读取宿主机文件。

- Homepage: <https://superai.fan/plugins/env-schema-contract>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Key-Value Config Parser**: Parses `KEY=value`, `export KEY=value`, quoted strings, inline comments, and flags duplicate keys or malformed lines.
  **配置文本解析**：支持 `export` 前缀、引号包裹、行内注释及重复键与语法错误检测。
- **Typed Schema Validation**: Validates `str`, `int`, `float`, `bool`, `port`, `url`, `enum`, `pattern`, numeric min/max bounds, and required sensitive-key checks.
  **强类型契约校验**：覆盖整数、浮点、布尔、端口、URL、枚举、正则与必填项校验。
- **Insecure Default Checks**: Flags debug flags left enabled, wildcard host binds, weak placeholder credentials, and plain HTTP URLs in production profiles.
  **不安全默认值审计**：识别调试开关未关、占位凭据、通配符监听及明文 HTTP 服务地址。
- **Diff & Docs Generator**: Compares two config texts for missing/added/changed keys and emits Markdown documentation plus clean placeholder templates.
  **差异与文档生成**：对比两份配置差异，并自动生成类型说明表与安全模板。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_env_text` | Parse key-value environment config text and report duplicates or syntax issues. |
| `validate_config` | Validate parsed config text against a typed schema contract. |
| `audit_defaults` | Detect insecure defaults, placeholder credentials, and production risks. |
| `diff_configs` | Compare baseline and candidate config texts (masking sensitive values). |
| `generate_docs` | Emit Markdown contract documentation and a safe example template. |

## CLI Usage / 命令行用法

```bash
python -m src.env_schema_contract --list-tools
python -m src.env_schema_contract --tool parse_env_text --args '{"content": "PORT=8080\nDEBUG=false\n"}'
```

## Python API Example / Python 调用示例

```python
from src.env_schema_contract import handle_tool

out = handle_tool("validate_config", {"content": "PORT=8080\n", "schema": {"PORT": {"type": "port", "required": True}}})
print(out["ok"], out["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
