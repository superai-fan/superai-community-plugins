# Global Localization & RTL/CJK Launch Skill / 全球本地化与 RTL/CJK 上线评审技能包

Offline global localization and RTL/CJK launch-readiness skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线全球本地化与 RTL/CJK 上线评审技能包，零网络调用，覆盖日期/数字/货币/复数格式、UI 膨胀预留、RTL 逻辑布局、CJK 字体覆盖、法务文案与多语言 QA 矩阵。

## Features / 核心特性
- **Locale format auditor**: Verify locale-aware date, number, currency, pluralization, and timezone handling without brittle string concatenation.
- **RTL & CJK layout check**: Validate logical CSS properties, bidi isolation, CJK fallback fonts, line-height headroom, and expansion allowance.
- **String expansion estimator**: Project translated lengths across `de-DE`, `fr-FR`, `es-ES`, `ru-RU`, `ar`, `he`, `ja-JP`, `zh-CN`, and `ko-KR`.
- **Legal & QA matrix auditor**: Check localized Terms/Privacy docs, pseudo-l10n runs, in-context screenshot QA, and native-speaker approval per locale.
- **Markdown sign-off report**: Combine all sections into a concise global launch-readiness report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_locale_formats` | Audit locale-aware date, number, currency, pluralization, and concatenation safety. |
| `audit_ui_expansion_rtl` | Check RTL logical properties, bidi isolation, CJK font fallback, and expansion room. |
| `compute_string_expansion` | Estimate translated string lengths vs UI container limits across locales. |
| `audit_legal_and_qa_matrix` | Verify localized legal copy, pseudo-l10n, screenshot QA, and native reviews. |
| `render_i18n_review` | Render a Markdown global localization launch-readiness report. |

## CLI Usage / 命令行用法
```text
python -m src.i18n_launch_skill --list-tools
python -m src.i18n_launch_skill --tool compute_string_expansion --args '{"source_text":"Download report","max_container_chars":20,"target_locales":["de-DE","ja-JP","zh-CN"]}'
```

## Python API / Python 调用示例
```python
from src.i18n_launch_skill import handle_tool

res = handle_tool(
    "audit_locale_formats",
    {"locale_aware_dates": True, "locale_aware_numbers": True, "locale_aware_currency": True, "uses_icu_plurals": True, "no_string_concat": True},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
