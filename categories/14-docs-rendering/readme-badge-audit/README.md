# Open-Source README Structure & Quality QA / 开源项目 README 结构与完整度体检器

**Plugin ID:** `superai-readme-badge-audit`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library quality auditor for open-source README files: scores section coverage (`overview`, `installation`, `usage`, `features/API`, `testing`, `license`, bilingual EN/ZH balance), detects stale placeholders (`TODO`, `TBD`, `lorem ipsum`, `<your-`), checks badge/image alt text and relative file links against a repository file list, and generates clean bilingual README skeletons.

纯 Python 3.12 标准库实现的开源项目 README 结构与质量体检工具，评估简介、安装、用法、功能/API、测试、协议及双语完整度，检测遗留占位符、代码块语言标注与闭合、徽章/图片描述及失效相对链接，并支持生成双语 README 骨架。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_readme` | Score README structure, sections, placeholders, code fences, and bilingual balance. | 评估 README 结构完整度、占位符、代码块与双语平衡度。 |
| `audit_readme_links` | Check relative links, unsafe URLs, and missing image/badge alt text. | 校验相对路径链接有效性、不安全协议与图片/徽章描述。 |
| `generate_readme_skeleton` | Emit a clean bilingual README template for `python`, `cli`, or `mcp_plugin`. | 生成适用于 Python、CLI 或 MCP 插件的双语 README 骨架。 |
| `render_audit_report_markdown` | Render the README quality scorecard and fix checklist as Markdown. | 将 README 体检评分卡与整改清单渲染为 Markdown。 |

## CLI Usage / 命令行用法

```bash
python -m src.readme_badge_audit --list-tools

python -m src.readme_badge_audit --tool audit_readme --args '{"markdown":"# Demo\n## Usage\nRun demo.\n## License\nMIT"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
