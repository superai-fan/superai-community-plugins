# Bilingual Glossary & Terminology Auditor / 中英文术语表一致性校验器

**Plugin ID:** `superai-glossary-term-lint`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library terminology QA engine for bilingual English and Chinese technical documentation: checks documents against controlled glossaries for deprecated terms and variant translations, verifies first-use acronym expansions, generates safe rewrite suggestions with auto-normalized previews, and builds audited Markdown glossary indexes.

纯 Python 3.12 标准库实现的中英文术语一致性校验工具，支持对照受控术语表检测废弃词与不一致译法、核查缩略语首次出现是否展开全称、输出规范化替换建议与预览文本，以及校验并生成排序后的双语 Markdown 术语表索引。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_terminology` | Check EN/ZH text for deprecated terms, inconsistent variants, and casing mismatches. | 校验中英文文档中的废弃术语、译法不统一与大小写偏差并评分。 |
| `check_acronym_expansion` | Detect uppercase acronyms missing a first-use full-form expansion. | 检测文档中首次出现但未展开全称的大写缩略语。 |
| `suggest_preferred_replacements` | Emit line-level replacement suggestions and a normalized text preview. | 输出逐行替换建议与自动规范化后的文本预览。 |
| `build_glossary_index` | Validate glossary entries and render a sorted bilingual Markdown glossary. | 校验术语表条目重复/缺失问题并生成双语 Markdown 术语索引。 |

## CLI Usage / 命令行用法

```bash
python -m src.glossary_term_lint --list-tools

python -m src.glossary_term_lint --tool audit_terminology --args '{"text":"Use blacklist rules.","glossary":[{"en":"denylist","zh":"拒绝列表","deprecated":["blacklist"]}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
