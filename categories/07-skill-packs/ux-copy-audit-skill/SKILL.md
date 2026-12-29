---
name: ux-copy-audit-skill
description: Product UX microcopy and accessibility wording skill for auditing error, empty, confirmation, and CTA strings for clarity, actionability, jargon, tone consistency, length bounds, and suggesting crisp bilingual replacements. / 产品 UX 微文案与无障碍用语审查技能包。
---

# UX Copy Audit Skill / UX 文案与无障碍审查技能包

Use this skill when writing or reviewing UI microcopy—errors, empty states, confirmation dialogs, button CTAs, tooltips, and accessible link labels.
在撰写或评审产品界面微文案（报错提示、空状态、确认弹窗、按钮 CTA、无障碍链接文本）时使用本技能。

## Copywriting Principles / 文案原则

1. **Clear & Actionable Errors / 报错清晰可执行**: State what happened, why (without raw stack jargon), and what the user can do next.
2. **Helpful Empty States / 空状态有引导**: Never stop at `"No data"`—explain what appears here and offer the primary next step.
3. **Specific CTAs / 按钮动作明确**: Prefer `"Save changes"` or `"Delete project"` over vague `"OK"`, `"Submit"`, or `"Click here"`.
4. **Inclusive & Accessible / 无障碍友好**: Never rely solely on color (`"click the red button"`) or screen position (`"on the left"`). Keep link text self-explanatory for screen readers.
5. **Consistent Tone & Bounds / 语气与长度一致**: Use consistent button casing, avoid exclamation overuse, and stay inside character budgets.

## Recommended Workflow / 推荐工作流

1. **Audit Microcopy (`audit_microcopy`)**: Evaluate strings by `kind` (`error`, `empty`, `confirmation`, `cta`, `label`, `tooltip`) for length bounds, jargon, blame tone, vague CTAs, and missing next actions.
2. **Check Tone Consistency (`check_tone_consistency`)**: Detect mixed button casing, trailing periods in CTAs, exclamation spikes, and register drift.
3. **Check Accessibility Wording (`check_a11y_wording`)**: Catch color-only cues, directional-only cues, generic link text, and ambiguous destructive buttons.
4. **Suggest Bilingual Rewrites (`suggest_rewrites`)**: Generate crisp EN/ZH replacements for flagged patterns.
5. **Render Audit Report (`render_copy_audit_report`)**: Export a complete Markdown UX copy review report ready for design/eng handoff.

## Length Budgets / 长度参考上限

| UI Element | EN Max Chars | ZH Max Chars |
| --- | --- | --- |
| `cta` | 28 | 12 |
| `label` | 40 | 18 |
| `empty` | 140 | 70 |
| `error` | 160 | 80 |
| `confirmation` | 180 | 90 |
| `tooltip` | 120 | 60 |

## Example / 示例

```python
from src.ux_copy_audit_skill import handle_tool

out = handle_tool(
    "audit_microcopy",
    {
        "entries": [
            {"id": "err_1", "kind": "error", "text": "Error 500: Invalid input.", "locale": "en"},
            {"id": "btn_1", "kind": "cta", "text": "Click here", "locale": "en"},
        ]
    },
)
print(out["result"]["overall_score"], len(out["result"]["findings"]))
```

## Anti-Patterns to Avoid / 应避免的反模式

- Blaming users (`"You entered an invalid value"` -> `"Enter a valid email address"`).
- Exposing raw internal exceptions or opaque hex codes directly in UI errors.
- Using `"Learn more"` repeatedly on the same screen without differentiating context.
