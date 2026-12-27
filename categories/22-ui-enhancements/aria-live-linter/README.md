# Dynamic Status, Alert & Live-Region QA (`superai-aria-live-linter`)

## English

Pure Python 3.12 standard-library MCP plugin for statically auditing HTML ARIA live regions (`role="status"`, `alert`, `log`, `marquee`, `timer`, and `aria-live`), catching assertive overload, conflicting attributes, and generating copy-ready live-region markup.

### Tools

- `extract_live_regions`: Discover explicit and implicit live regions from HTML markup with effective politeness levels.
- `audit_live_regions`: Flag invalid `aria-live`/`aria-atomic`/`aria-relevant` values, multiple `assertive` regions, conflicting `role` + `aria-live` pairs, and `aria-hidden="true"` traps.
- `recommend_live_region_attrs`: Recommend exact ARIA attributes for common update scenarios (`validation_error`, `toast_success`, `chat_message`, `loading_status`, `countdown_timer`, `critical_failure`).
- `render_live_region_snippet`: Render copy-ready accessible HTML live-region markup with bilingual EN/ZH guidance.

### CLI Usage

```bash
python -m src.aria_live_linter --list-tools
python -m src.aria_live_linter --tool extract_live_regions --args '{"html":"<div role=\"status\" aria-live=\"polite\">Saved</div>"}'
python -m src.aria_live_linter --tool audit_live_regions --args '{"html":"<div role=\"alert\" aria-live=\"polite\">Conflict</div>"}'
python -m src.aria_live_linter --tool recommend_live_region_attrs --args '{"scenario":"toast_success"}'
python -m src.aria_live_linter --tool render_live_region_snippet --args '{"scenario":"chat_message","element_id":"chat-feed"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的动态状态区与 ARIA Live-Region 审计器，零外部依赖、零网络请求。

### 工具列表

- `extract_live_regions`：提取 HTML 中的显式与隐式 live region 及其生效的礼貌等级（`polite`/`assertive`/`off`）。
- `audit_live_regions`：检查非法属性取值、多处 `assertive` 打断过载、角色与 `aria-live` 冲突及 `aria-hidden="true"` 隐藏陷阱。
- `recommend_live_region_attrs`：针对校验错误、成功提示、聊天消息、加载状态等场景推荐精确的 ARIA 属性组合。
- `render_live_region_snippet`：生成即拷即用的无障碍 HTML 片段与双语说明。

### 命令行用法

```bash
python -m src.aria_live_linter --list-tools
python -m src.aria_live_linter --tool audit_live_regions --args '{"html":"<div role=\"alert\">Error</div><div aria-live=\"assertive\">Warn</div>"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
