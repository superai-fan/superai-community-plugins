---
name: accessibility-skill
description: WCAG 2.2 AA/AAA product and engineering review skill: guide keyboard navigation, screen-reader semantics, color contrast, reduced-motion, reflow, and focus-visible audits with remediation plans. / WCAG 2.2 AA/AAA 产品与研发无障碍评审技能包。
---

# WCAG Accessibility Review Skill / 无障碍 WCAG 评审技能包

Use this skill during UI/UX reviews, pre-launch accessibility gates, and **WCAG 2.2 AA/AAA** remediation planning.
在 UI/UX 评审、上线前无障碍门禁及 **WCAG 2.2 AA/AAA** 整改规划时使用本技能。

## Six Audit Domains / 六大评审域

1. **Keyboard Navigation**: Every interactive element reachable and operable via keyboard with no focus traps.
2. **Focus Visible**: Clear, high-contrast focus indicator (`>= 3:1` against adjacent colors).
3. **Screen-Reader Semantics**: Native elements first, proper ARIA labels/roles, live regions for dynamic updates.
4. **Color Contrast**: WCAG 2.2 AA (`4.5:1` normal text, `3.0:1` large/UI) or AAA (`7.0:1` normal, `4.5:1` large).
5. **Reduced Motion**: Honor `prefers-reduced-motion` and provide pause/stop controls for auto-moving content.
6. **Reflow & Target Size**: Reflow cleanly at `320px` width without 2D scrolling and keep pointer targets `>= 24x24px` (AA).

## Recommended Workflow / 推荐工作流

1. **Build WCAG Checklist (`build_wcag_checklist`)**: Generate AA or AAA checklist items across all six domains.
2. **Check Contrast Ratio (`check_contrast_ratio`)**: Compute relative luminance and pass/fail for AA/AAA normal, large, and UI text.
3. **Audit Review Status (`audit_wcag_compliance`)**: Score `pass`/`partial`/`missing`/`na` checklist evaluations across domains.
4. **Prioritize Remediations (`build_remediation_plan`)**: Order defects by severity (`blocker`/`serious`/`moderate`/`minor`) into sprint waves.
5. **Render Audit Report (`render_a11y_report`)**: Export a clean Markdown accessibility sign-off & remediation report.

## Example / 示例

```python
from src.accessibility_skill import handle_tool

res = handle_tool("check_contrast_ratio", {"fg": "#1f2937", "bg": "#ffffff"})
print(res["result"]["ratio"], res["result"]["aa_normal"])
```
