# SRI Hash Generator & Checker / SRI 完整性哈希校验器

Pure-Python 3.12 stdlib Subresource Integrity (SRI) hash generator, verifier, and HTML tag auditor.
纯 Python 3.12 标准库子资源完整性（SRI）哈希生成、校验与 HTML 标签审计插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **SRI Digest Generation**: Computes W3C SRI `integrity` values (`sha256`, `sha384`, `sha512`) and renders ready-to-paste HTML resource tags.
  **SRI 摘要生成**：计算 `sha256`/`sha384`/`sha512` 标准的 `integrity` 属性值并输出可直接使用的 HTML 引用标签。
- **Constant-Time Verification**: Verifies resource content against single or multi-hash `integrity` strings using `hmac.compare_digest`.
  **恒定时间校验**：使用 `hmac.compare_digest` 校验单个或多个候选 SRI 摘要，避免时序侧信道。
- **HTML Unpinned Asset Audit**: Scans HTML safely via `html.parser` to flag external assets missing `integrity` or `crossorigin`, weak/unknown algorithms, and malformed digest tokens.
  **HTML 未锁定资产审计**：通过 `html.parser` 检测缺失 `integrity`/`crossorigin`、弱算法或畸形哈希的外部资源。
- **Bundle Verification Matrix**: Verifies a map of `{url: content}` blobs against HTML declarations to catch tampered CDN assets offline.
  **批量内容比对**：对照 `{url: content}` 字典离线校验 HTML 声明的完整性哈希是否一致。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_sri_hash` | Compute `sha256`/`sha384`/`sha512` SRI integrity strings for content text. |
| `verify_sri_hash` | Verify content text against a declared SRI `integrity` attribute string. |
| `parse_integrity_attr` | Parse and validate tokens inside an HTML `integrity` attribute. |
| `audit_html_sri` | Scan HTML for external stylesheet/resource tags missing or misconfiguring SRI. |
| `verify_html_assets` | Verify HTML `integrity` values against a supplied `{url: content}` map. |

## CLI Usage / 命令行用法

```bash
python -m src.sri_hash_checker --list-tools
python -m src.sri_hash_checker --tool compute_sri_hash --args '{"content": "body { margin: 0; }", "algorithms": ["sha384"]}'
```

## Python API Example / Python 调用示例

```python
from src.sri_hash_checker import handle_tool

gen = handle_tool("compute_sri_hash", {"content": "console.log(1);", "algorithms": ["sha384"]})
print(gen["ok"], gen["result"]["integrity"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
