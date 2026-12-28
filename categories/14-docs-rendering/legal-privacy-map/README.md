# Data Flow & Privacy Notice Checklist Kit / 数据流向与隐私声明合规核对套件

**Plugin ID:** `superai-legal-privacy-map`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library compliance documentation kit for product privacy notices and Records of Processing Activities (RoPA): audits declarative data-collection inventories for purpose, valid legal basis, retention duration, encryption, third-party sharing disclosures, and user deletion paths; summarizes flows; and renders bilingual EN/ZH privacy summary tables in Markdown or zero-CDN HTML.

纯 Python 3.12 标准库实现的隐私声明与数据流向合规文档套件，审计应用数据收集清单的目的说明、合法性依据、留存期限、加密状态、第三方共享披露与删除路径，输出流向汇总，并渲染中英文双语 Markdown 或零外链 HTML 隐私摘要表格。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_privacy_inventory` | Check purpose, legal basis, retention, encryption, and deletion path gaps. | 核查数据项的目的、合法依据、留存周期、加密与删除路径缺口。 |
| `summarize_data_flows` | Group inventory entries by category, legal basis, and retention tier. | 按类别、合法依据与留存档位汇总数据流向与加密覆盖率。 |
| `render_privacy_notice_markdown` | Render a bilingual EN/ZH privacy summary table as Markdown. | 生成适合对外发布的双语 Markdown 隐私声明摘要表。 |
| `render_privacy_notice_html` | Render a zero-CDN self-contained HTML privacy summary table. | 渲染含合规徽章与打印规则的零外链 HTML 隐私摘要页面。 |

## CLI Usage / 命令行用法

```bash
python -m src.legal_privacy_map --list-tools

python -m src.legal_privacy_map --tool audit_privacy_inventory --args '{"items":[{"data_type":"Email","purpose":"Account login","legal_basis":"contract","retention_days":365,"deletion_path":"Settings -> Delete","encrypted":true}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
