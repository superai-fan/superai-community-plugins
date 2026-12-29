# Zero-Trust Scanner / 零信任静态扫描器

Pure-Python 3.12 stdlib static security scanner for plugins, scripts, and manifests.
纯 Python 3.12 标准库静态安全扫描器，用于插件、脚本与清单文件的零信任审计。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **AST Security Scan (`scan_python_source`)**: Detects dynamic code execution, OS command runners, unsafe deserialization, outbound network imports, silent broad exception handlers, and sensitive path literals.
  **AST 安全扫描**：检测动态代码执行、系统命令调用、不安全反序列化、外连网络模块导入、静默宽泛异常捕获及敏感路径字面量。
- **Trojan Unicode Scan (`scan_unicode_text`)**: Flags bidirectional override/isolate characters and zero-width invisible characters, with optional sanitization.
  **Trojan Unicode 扫描**：识别双向控制符与零宽不可见字符，并支持可选清洗。
- **Manifest Policy Audit (`audit_manifest_policy`)**: Checks `superai-plugin.json` objects against zero-trust policy (required keys, license, homepage origin, path leaks, high-risk domains, and secret prefixes).
  **清单策略审计**：校验插件清单是否符合零信任规范（必填字段、MIT 许可、官方域名、路径泄露、高危域名及密钥前缀）。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `scan_python_source` | Scan Python source code via `ast` and static rules. |
| `scan_unicode_text` | Detect (and optionally strip) bidi overrides and zero-width chars. |
| `audit_manifest_policy` | Audit a plugin manifest dictionary against zero-trust policy. |

## CLI Usage / 命令行用法

```bash
python -m src.zero_trust_scanner --list-tools
python -m src.zero_trust_scanner --tool scan_unicode_text --args '{"text": "hello"}'
```

## Python API Example / Python 调用示例

```python
from src.zero_trust_scanner import handle_tool

result = handle_tool("scan_python_source", {"source": "x = 1 + 2\n", "filename": "demo.py"})
print(result["ok"], result["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
