# Layered Config Precedence Merger / 分层配置优先级合并与追踪器

Pure-Python 3.12 stdlib in-memory merger and override tracer for layered key=value, INI, and JSON configuration blobs with zero filesystem reads and zero network calls.
纯 Python 3.12 标准库分层键值对、INI 与 JSON 配置优先级合并与来源追踪工具，严格仅处理传入文本，零磁盘读取、零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Multi-Format Layer Merging**: Merges ordered `base`, environment, and override layers written in key=value, INI (`section.key`), or JSON format.
  **多格式分层合并**：按优先级顺序合并键值对、INI 与 JSON 配置层。
- **Exact Origin Tracking**: Records which layer won every key and captures the full override chain including shadowed and no-op identical overrides.
  **精确来源追踪**：记录每个配置键的最终生效层与完整覆盖历史。
- **Sensitive-Value Redaction**: Automatically masks values of keys containing sensitive markers (`TOKEN`, `PASSWORD`, `CREDENTIAL`, `KEY`, `PASS`) when emitting traces or diffs.
  **敏感值脱敏**：输出追踪与差异对比时自动掩码敏感字段。
- **Override Hygiene Audit**: Detects duplicate keys inside a single layer, redundant no-op overrides, empty values, and missing required keys.
  **覆盖卫生审计**：识别同层重复键、无效覆盖、空值及缺失必填键。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `merge_layers` | Merge ordered key=value/INI/JSON layers and return merged values with winning origins. |
| `trace_key_origin` | Trace full override history across layers for all keys or a selected key subset. |
| `diff_layers` | Compute a redacted semantic diff between two config layers or merged states. |
| `audit_overrides` | Audit duplicate keys, redundant overrides, inline-quote issues, and required keys. |
| `export_merged` | Merge layers and export cleanly as `kv`, `ini`, or `json`. |

## CLI Usage / 命令行用法

```bash
python -m src.ini_dotenv_merger --list-tools
python -m src.ini_dotenv_merger --tool merge_layers --args '{"layers": [{"name": "base", "content": "PORT=8000\nMODE=dev\n"}, {"name": "prod", "content": "MODE=prod\n"}]}'
```

## Python API Example / Python 调用示例

```python
from src.ini_dotenv_merger import handle_tool

out = handle_tool(
    "merge_layers",
    {"layers": [{"name": "base", "content": "HOST=localhost\nPORT=8080\n"}, {"name": "override", "content": "PORT=9090\n"}]},
)
print(out["ok"], out["result"]["origins"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
