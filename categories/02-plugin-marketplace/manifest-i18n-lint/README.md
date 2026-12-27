# Manifest i18n Linter / 插件清单双语本地化检查器

Pure-Python 3.12 stdlib EN/ZH manifest localization auditor checking missing translations, glossary consistency, length ratios, brand casing, and exporting translation QA sheets.
纯 Python 3.12 标准库离线多插件清单双语本地化检查插件，支持术语一致性、长度比、品牌大小写检查与质检表导出。

- Homepage: <https://superai.fan/plugins/manifest-i18n-lint>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Localization Audit**: Verify `name_en`/`name_zh`, `summary_en`/`summary_zh`, and `intent_tags` completeness, Chinese script presence, and length-ratio bounds.
  **本地化体检**：核对双语标题、简介与标签完整性、中文占比及长度比例。
- **Glossary Consistency**: Enforce approved EN-to-ZH terminology across single or batched manifests.
  **术语一致性**：按内置与自定义术语表校验译文用词统一性。
- **Brand & Acronym Casing**: Catch inconsistent casing of `SuperAI`, `MCP`, `DSH`, `SemVer`, `JSON`, `SQL`, `AST`, and `SVG`.
  **品牌与缩写大小写**：识别常见品牌名与技术缩写的拼写大小写偏差。
- **Translation QA Sheet Export**: Produce structured Markdown QA review tables for editorial sign-off.
  **质检表导出**：生成便于审校签署的 Markdown 翻译质检清单。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_manifest_i18n` | Audit one manifest for missing translations, ratios, glossary, and casing. |
| `check_glossary_consistency` | Validate EN->ZH glossary terms inside manifest fields. |
| `check_brand_casing` | Detect brand/acronym casing mismatches in manifest copy. |
| `batch_audit_manifests_i18n` | Batch-audit a list of manifests and aggregate issue summaries. |
| `export_translation_qa_sheet` | Render a Markdown translation QA review table across manifests. |

## CLI Usage / 命令行用法

```bash
python -m src.manifest_i18n_lint --list-tools
python -m src.manifest_i18n_lint --tool check_brand_casing --args '{"text": "Works with superai and mcp using json."}'
```

## Python API Example / Python 调用示例

```python
from src.manifest_i18n_lint import handle_tool

out = handle_tool("check_brand_casing", {"text": "Built for SuperAI and MCP."})
print(out["ok"], out["result"]["consistent"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
