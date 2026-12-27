# Catalog I18n Gap Auditor / 目录双语本地化审计器

Cross-registry EN/ZH localization completeness and glossary-consistency auditor. Pure Python 3.12 standard library, zero network calls.

跨注册表中英双语本地化完整度与术语一致性审计器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Audit individual plugin manifests for EN/ZH field parity (`name_en`/`name_zh`, `summary_en`/`summary_zh`, bilingual `intent_tags`).
- Aggregate localization completeness per marketplace category and identify weakest categories.
- Enforce canonical EN->ZH glossary mappings to catch terminology drift across entries.
- Detect untranslated fields (ASCII-only ZH fields, CJK leakage inside EN fields, leftover placeholder tokens).
- Render structured Markdown localization completeness reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_plugin_i18n` | Check EN/ZH completeness and tag balance for one manifest. | 检查单个插件清单的双语字段与标签平衡度。 |
| `scan_catalog_i18n_gaps` | Roll up localization completeness per category. | 按分类汇总目录双语本地化完整度与缺口。 |
| `check_glossary_consistency` | Verify EN terms align with canonical ZH glossary entries. | 核查英文术语对应的中文译法是否符合术语表。 |
| `detect_untranslated_fields` | Flag ASCII-only ZH fields, CJK in EN, or placeholder copy. | 检测未翻译字段、语种串扰及占位符残留。 |
| `render_i18n_gap_report` | Render a Markdown EN/ZH localization audit report. | 输出 Markdown 格式的双语完整度与术语报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.catalog_i18n_gap --list-tools
python -m src.catalog_i18n_gap --tool audit_plugin_i18n --args '{"manifest": {"slug": "demo", "name_en": "Demo", "name_zh": "示例", "summary_en": "Offline demo utility.", "summary_zh": "离线示例工具。", "intent_tags": ["demo", "示例"]}}'
```

## Python API / Python 调用示例

```python
from src.catalog_i18n_gap import handle_tool

res = handle_tool(
    "check_glossary_consistency",
    {
        "entries": [{"slug": "demo", "summary_en": "Plugin manifest auditor", "summary_zh": "插件清单审计工具"}],
        "glossary": {"manifest": "清单"},
    },
)
print(res["ok"], res["result"]["summary"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
