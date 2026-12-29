# System Feedback, Toast & Banner Copy QA (`superai-toast-copy-audit`)

## English

Pure Python 3.12 standard-library MCP plugin for auditing toast, banner, and inline-alert microcopy against length limits, EN/CJK reading-time math, undo links, severity-tone alignment, and optimal UI surface selection.

### Tools

- `audit_feedback_message`: Audit a single toast, banner, or inline-alert message for length bloat, insufficient auto-dismiss duration, missing undo link on mutation notices, jargon, and tone mismatch.
- `batch_audit_feedback`: Audit multiple feedback messages at once and produce an aggregate health score and failure summary.
- `compute_reading_time`: Calculate English word + CJK character reading duration (ms) and recommended toast visibility window.
- `suggest_surface_upgrade`: Recommend `toast`, `inline_alert`, `banner`, or `modal` based on message length, severity, and action complexity.

### CLI Usage

```bash
python -m src.toast_copy_audit --list-tools
python -m src.toast_copy_audit --tool audit_feedback_message --args '{"message":"Message archived","surface":"toast","severity":"success","duration_ms":4000,"has_undo":true}'
python -m src.toast_copy_audit --tool batch_audit_feedback --args '{"messages":[{"message":"Saved","surface":"toast","severity":"success","duration_ms":3500}]}'
python -m src.toast_copy_audit --tool compute_reading_time --args '{"message":"文件已移入回收站，可点击撤销恢复","severity":"info"}'
python -m src.toast_copy_audit --tool suggest_surface_upgrade --args '{"message":"Your payment failed and your subscription will pause in 48 hours unless updated.","severity":"error","action_count":2}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的提示条与横幅微文案清晰度审计器，零外部依赖、零网络请求。

### 工具列表

- `audit_feedback_message`：检查提示条/横幅/行内告警的长度上限、自动关闭阅读时长、撤销按钮缺失、技术术语及严重等级一致性。
- `batch_audit_feedback`：批量审计多条反馈文案并汇总健康评分与问题列表。
- `compute_reading_time`：计算中英文混合消息的舒适阅读时长与推荐停留毫秒数。
- `suggest_surface_upgrade`：根据长度、等级与操作数推荐最合适的展示容器（提示条/行内告警/横幅/弹窗）。

### 命令行用法

```bash
python -m src.toast_copy_audit --list-tools
python -m src.toast_copy_audit --tool compute_reading_time --args '{"message":"Saved successfully","severity":"success"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
