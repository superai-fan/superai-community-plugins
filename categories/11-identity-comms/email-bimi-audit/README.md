# Email BIMI Auditor / 邮件 BIMI 品牌标识审计器

Offline BIMI email brand-indicator DNS TXT and SVG Tiny PS validator built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线邮件 BIMI 品牌标识 DNS TXT 与 SVG Tiny PS 合规校验工具，零网络调用。

## Features / 核心特性

- **BIMI TXT record parsing / 记录解析**: Parses `v=BIMI1; l=...; a=...;` tags, checks version ordering, HTTPS URLs, and `.svg`/`.pem` extension cues.
- **SVG Tiny PS profile validator / 图标规范校验**: Validates `baseProfile="tiny-ps"`, square `viewBox`, `<title>` element presence, file-size budget (`<=32KB`), and flags disallowed interactive/external elements.
- **DMARC prerequisite gate / DMARC 前提校验**: Verifies `p=quarantine` or `p=reject` with `pct=100` before claiming BIMI readiness.
- **DNS record generator / 记录生成器**: Emits ready-to-publish `default._bimi.<domain>` TXT records.
- **Markdown readiness report / 报告导出**: Produces concise readiness scorecards in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_bimi_record` | Parse and validate a `v=BIMI1` DNS TXT record string. | 解析并校验 `v=BIMI1` DNS TXT 记录。 |
| `validate_bimi_svg` | Audit an SVG string against SVG Tiny PS BIMI requirements. | 按 SVG Tiny PS BIMI 规范审计 SVG 图标。 |
| `audit_bimi_readiness` | Score combined DMARC, BIMI TXT, VMC, and SVG readiness. | 综合评估 DMARC、BIMI 记录、VMC 与图标就绪度。 |
| `generate_bimi_record` | Generate a formatted `default._bimi` DNS TXT record. | 生成标准格式的 `default._bimi` DNS TXT 记录。 |
| `render_bimi_markdown` | Export a Markdown BIMI readiness audit scorecard. | 导出 Markdown 格式 BIMI 就绪度审计评分卡。 |

## CLI Usage / 命令行用法

```text
python src/email_bimi_audit.py --list-tools
python src/email_bimi_audit.py --tool parse_bimi_record --args '{"record":"v=BIMI1; l=https://example.com/logo.svg; a=https://example.com/cert.pem;"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "parse_bimi_record",
    {"record": "v=BIMI1; l=https://example.com/logo.svg; a=https://example.com/cert.pem;"},
)
print(res["ok"], res["result"]["valid"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
