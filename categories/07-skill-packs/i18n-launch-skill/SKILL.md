---
name: i18n-launch-skill
description: Bilingual global localization and RTL/CJK launch-readiness skill for auditing date/number/currency/plural formats, UI expansion bounds, font coverage, legal copy, and QA matrices.
---

# Global Localization & RTL/CJK Launch Skill / 全球本地化与 RTL/CJK 上线评审技能包

## When to Use / 适用场景
- Preparing a web, mobile, or desktop product for international launches across Latin, RTL (`ar`/`he`), and CJK (`zh`/`ja`/`ko`) locales.
- Reviewing string expansion overflow, hardcoded date/currency formatting, or missing localized legal documents.
- 在多语言出海发布前评审日期/数字/货币/复数格式、RTL 逻辑属性、CJK 字体回退与法务合规文案。

## Workflow / 标准评审流程
1. **Audit Locale Formats / 审计区域格式**: Call `audit_locale_formats` to verify CLDR/ICU formatting for dates, numbers, currencies, pluralization, and absence of sentence-concatenation bugs.
2. **Audit UI Expansion & RTL/CJK / 审计布局膨胀与 RTL/CJK**: Call `audit_ui_expansion_rtl` to check logical CSS properties (`margin-inline-start`), bidi isolation, CJK font stacks, and expansion buffers.
3. **Estimate String Expansion / 估算文本膨胀风险**: Call `compute_string_expansion` across target locales (`de-DE`, `fr-FR`, `es-ES`, `ar`, `ja-JP`, `zh-CN`) against container character limits.
4. **Audit Legal & QA Matrix / 审计法务与 QA 矩阵**: Call `audit_legal_and_qa_matrix` to confirm localized Terms/Privacy copy, pseudo-l10n tests, screenshot QA, and native-speaker sign-off.
5. **Render Launch Report / 输出上线报告**: Call `render_i18n_review` to generate a Markdown launch-readiness report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **No hardcoded formatting**: Dates, decimals, currencies, and plurals flow through locale-aware formatters (ICU/CLDR/Intl).
- [ ] **RTL & CJK ready**: Logical directional CSS properties used, bidi-safe interpolation enabled, CJK fallback fonts bundled/declared.
- [ ] **Expansion headroom**: Containers tolerate >= 30% text growth without truncation or overlapping buttons.
- [ ] **Legal & QA sign-off**: Privacy/Terms localized, pseudo-localization passed, and target locales reviewed by native speakers.

## Example / 调用示例
```json
{
  "tool": "compute_string_expansion",
  "args": {
    "source_text": "Save changes",
    "max_container_chars": 16,
    "target_locales": ["de-DE", "fr-FR", "ar", "ja-JP", "zh-CN"]
  }
}
```
