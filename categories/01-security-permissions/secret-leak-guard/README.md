# Secret Leak Guard / 密钥泄露防护器

Pure-Python 3.12 stdlib Shannon entropy and token prefix secret scanner & redactor.
纯 Python 3.12 标准库香农熵与令牌前缀密钥扫描脱敏插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Prefix & Entropy Scanner (`scan_secrets`)**: Detects provider token prefixes, PEM headers, JWTs, generic credential assignments, and high-entropy secret-like tokens with diff addition tracking and SHA-256 fingerprints.
  **前缀与熵值扫描**：识别常见令牌前缀、私钥块头、JWT、敏感赋值语句及高熵令牌，支持 diff 新增行标记与指纹输出。
- **Safe Redactor (`redact_secrets`)**: Replaces secrets with deterministic placeholders or partial masks without echoing raw secrets.
  **安全脱敏**：支持占位符替换或部分掩码模式。
- **Entropy Analyzer (`calculate_entropy`)**: Computes Shannon entropy (bits/char) and character class distribution.
  **香农熵分析**：计算字符串熵值与字符类别统计。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `scan_secrets` | Scan prompts, diffs, or configs for leaked secrets. |
| `redact_secrets` | Redact detected secrets using placeholders or masks. |
| `calculate_entropy` | Compute Shannon entropy for a candidate string. |

## CLI Usage / 命令行用法

```bash
python -m src.secret_leak_guard --list-tools
python -m src.secret_leak_guard --tool calculate_entropy --args '{"value": "aB3xK9pQ2mL7"}'
```

## Python API Example / Python 调用示例

```python
from src.secret_leak_guard import handle_tool

out = handle_tool("scan_secrets", {"text": "debug_mode = true"})
print(out["ok"], out["result"]["risk_level"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
