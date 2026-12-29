# In-App Banner & Outage Notice HTML Kit (`superai-status-banner-kit`)

Pure Python 3.12 standard-library generator for accessible zero-CDN in-app status banners. Compiles outage, maintenance, warning, and info notices into semantic HTML/CSS with proper ARIA live roles, dismiss policies, RFC 2606 links, and dark-mode parity.

基于 Python 3.12 纯标准库的应用内公告横幅与降级提示组件套件，生成零外部 CDN、符合无障碍 ARIA 规范并适配深浅色模式的状态横幅 HTML/CSS。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `render_status_banner` | Compile one banner spec into accessible zero-CDN HTML and CSS | 将单条公告规格编译为无障碍零 CDN 的 HTML/CSS 横幅 |
| `audit_banner_spec` | Validate banner copy length, dismiss safety, ARIA role, and URL scheme | 审计横幅文案长度、关闭策略安全、ARIA 角色与链接协议 |
| `render_banner_stack` | Compose multiple active banners ordered by severity with stacking cap | 按严重度排序并受上限控制地组合多条生效横幅 |
| `build_banner_theme_css` | Emit reusable light and dark-mode CSS custom properties for all severities | 导出四类严重度在浅色与深色模式下的可复用 CSS 变量 |

## CLI Usage / 命令行用法

```bash
python -m src.status_banner_kit --list-tools

python -m src.status_banner_kit --tool render_status_banner --args '{"level":"outage","title":"Payment degradation","message":"Some transactions are delayed.","cta_label":"Status","cta_url":"https://status.example.test/incidents/1"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
