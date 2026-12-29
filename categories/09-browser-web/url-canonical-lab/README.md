# URL Canonicalizer Lab / URL 规范化实验室

Pure-Python 3.12 stdlib URL canonicalizer, tracking-parameter stripper, duplicate detector, and hreflang validator.
纯 Python 3.12 标准库 URL 规范化、追踪参数清理、重复聚类与 hreflang 校验插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **RFC 3986 Canonicalization**: Lowercases scheme and host, removes default ports (`:80`/`:443`), resolves dot segments, collapses slashes, normalizes percent-encoding, enforces trailing-slash policies, and sorts query parameters.
  **RFC 3986 规范化**：小写化协议与主机、剔除默认端口、消解点段与多余斜杠、标准化百分号编码并支持尾斜杠与参数排序策略。
- **Tracking Parameter Sanitization**: Strips `utm_*`, `fbclid`, `gclid`, `mc_cid`, `mc_eid`, and custom denylists while preserving functional parameters and reporting byte savings.
  **追踪参数清理**：剥离 `utm_*`、`fbclid`、`gclid` 等追踪参数，支持自定义白/黑名单并统计字节节省。
- **Duplicate URL Clustering**: Groups raw URL variants that collapse to the same canonical target and highlights case, slash, scheme, or tracking drift.
  **重复 URL 聚类**：聚合指向同一规范地址的变体 URL，识别大小写、斜杠、协议与追踪参数差异。
- **Hreflang Set Validation**: Checks BCP 47 language tags, duplicates, `x-default`, non-HTTPS URLs, missing self-references, and reciprocal links.
  **Hreflang 集合校验**：验证 BCP 47 语言代码、重复项、`x-default`、HTTPS 要求、自引用与双向互指。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `canonicalize_url` | Normalize a single URL with configurable slash, query, fragment, and tracking rules. |
| `strip_tracking_params` | Remove tracking query parameters and report kept vs stripped params and bytes saved. |
| `compare_url_duplicates` | Group URLs by canonical form and identify duplicate variant clusters. |
| `validate_hreflang_set` | Validate hreflang alternates for BCP 47 syntax, duplicates, self-refs, and reciprocity. |
| `batch_canonicalize_urls` | Batch-canonicalize URLs and return collapse ratio and error summary. |

## CLI Usage / 命令行用法

```bash
python -m src.url_canonical_lab --list-tools
python -m src.url_canonical_lab --tool canonicalize_url --args '{"url": "HTTPS://Example.COM:443/a/../b/?utm_source=mail&id=2"}'
```

## Python API Example / Python 调用示例

```python
from src.url_canonical_lab import handle_tool

out = handle_tool("strip_tracking_params", {"url": "https://example.com/item?id=7&utm_campaign=spring&fbclid=xyz"})
print(out["ok"], out["result"]["clean_url"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
