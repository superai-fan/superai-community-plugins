# Destructive Action Dialog & Confirmation QA (`superai-modal-copy-linter`)

## English

Pure Python 3.12 standard-library MCP plugin for auditing destructive-action confirmation dialogs, preventing vague/unsafe UX copy, recommending bilingual EN/ZH confirmation phrasing, verifying button focus separation, and rendering zero-CDN `role="alertdialog"` previews.

### Tools

- `audit_confirmation_dialog`: Flag vague button labels (`OK`, `Yes`, `Confirm`, `确定`), missing consequence details, double negatives, title/CTA verb mismatches, and missing irreversibility or type-to-confirm safeguards.
- `suggest_safe_copy`: Generate safe bilingual EN/ZH confirmation copy for `delete`, `revoke`, `archive`, `overwrite`, `publish`, and `reset` actions.
- `check_button_separation`: Audit danger/cancel styling differentiation, default focus placement, and label clarity for accidental-click prevention.
- `render_dialog_preview_html`: Render a self-contained zero-CDN accessible HTML5 `role="alertdialog"` preview card.

### CLI Usage

```bash
python -m src.modal_copy_linter --list-tools
python -m src.modal_copy_linter --tool audit_confirmation_dialog --args '{"title":"Are you sure?","body":"Proceed?","confirm_label":"OK","cancel_label":"Cancel","reversible":false,"severity":"critical"}'
python -m src.modal_copy_linter --tool suggest_safe_copy --args '{"action":"delete","resource_name":"Production cluster","reversible":false}'
python -m src.modal_copy_linter --tool check_button_separation --args '{"confirm_label":"Delete project","cancel_label":"Keep project","confirm_style":"danger","default_focus":"cancel"}'
python -m src.modal_copy_linter --tool render_dialog_preview_html --args '{"title":"Delete project?","body":"This permanently deletes the project and all logs.","confirm_label":"Delete project","cancel_label":"Keep project"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的高危操作确认弹窗文案与防误触质检器，零外部依赖、零 CDN 资源。

### 工具列表

- `audit_confirmation_dialog`：检查模糊按钮文案（`OK`、`Yes`、`确定` 等）、缺失后果说明、双重否定、标题与按钮动词不一致以及高危不可逆操作缺乏防误触机制。
- `suggest_safe_copy`：针对删除、吊销、归档、覆盖、发布与重置操作生成安全明确的中英双语确认文案。
- `check_button_separation`：校验危险/取消按钮视觉区分、默认聚焦位置及防误触间距。
- `render_dialog_preview_html`：生成零 CDN、自包含、符合无障碍规范的 `role="alertdialog"` HTML 预览卡片。

### 命令行用法

```bash
python -m src.modal_copy_linter --list-tools
python -m src.modal_copy_linter --tool suggest_safe_copy --args '{"action":"revoke","resource_name":"API Token","reversible":false}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
