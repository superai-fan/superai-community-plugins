# Toast, Snackbar & Banner A11y Spec Lab (`aria-toast-spec`)

轻提示与横幅无障碍定时与聚焦规范审计器。

Pure Python 3.12 stdlib auditor verifying notification specs (`toast`, `snackbar`, `banner`, `alert`) against **WCAG 2.2.1 Timing Adjustable**, **WCAG 4.1.3 Status Messages**, live-region politeness mapping (`status`/`polite` vs `alert`/`assertive`), pause-on-hover/focus controls, action-button reading-time buffers, and keyboard dismissal.

纯 Python 3.12 标准库审计工具，按 WCAG 2.2.1 与 4.1.3 标准校验轻提示、Snackbar 与横幅的自动关闭时长、悬停/聚焦暂停、实时播报角色、操作按钮阅读时间与键盘关闭体验。

## MCP Tools / 工具列表

1. **`audit_notification_spec`**: Evaluates a list of toast/snackbar/banner config objects for minimum dismiss duration (`>= 5000ms` base + reading time), pause-on-hover/focus, polite/assertive live-region matching, action persistence, and Escape/close-button support.
   全面校验通知配置列表的定时规则、暂停机制、播报礼貌度、操作按钮持久性与键盘关闭路径。
2. **`recommend_dismiss_timing`**: Computes accessible auto-dismiss duration based on message word/character count, action button presence, and severity (`info`, `success`, `warning`, `error`).
   按文案字数、操作按钮数量及严重程度计算无障碍友好的建议停留时长。
3. **`audit_toast_stack_policy`**: Checks stacking policy (max concurrent toasts, dedup key, focus stealing, placement overlap, assertive flooding).
   审计多条提示叠加策略（最大并发数、去重键、焦点抢占与断言风暴风险）。
4. **`render_accessible_toast_html`**: Emits clean zero-CDN HTML markup with proper `role="status"` / `role="alert"`, `aria-live`, `aria-atomic="true"`, and accessible dismiss button.
   生成零外部 CDN、符合 ARIA 规范的轻提示 HTML 片段。

## CLI Usage / 命令行用法

```bash
python -m src.aria_toast_spec --list-tools
python -m src.aria_toast_spec --tool audit_notification_spec --args '{"specs":[{"id":"saved","kind":"toast","severity":"success","message":"Changes saved.","duration_ms":5000,"pause_on_hover":true,"pause_on_focus":true,"dismissible":true,"escape_to_close":true,"role":"status","aria_live":"polite"}]}'
python -m src.aria_toast_spec --tool recommend_dismiss_timing --args '{"message":"Document exported successfully","has_action":true,"severity":"info"}'
python -m src.aria_toast_spec --tool render_accessible_toast_html --args '{"message":"Saved","severity":"success","dismissible":true}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
