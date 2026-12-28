# Mobile PWA Monitor / 移动端 PWA 状态监控生成器

- **Plugin ID**: `superai-mobile-pwa-monitor`
- **Category**: `远程与移动端`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `SuperAI`
- **Homepage**: [https://superai.fan/plugins/mobile-pwa-monitor](https://superai.fan/plugins/mobile-pwa-monitor)

## Overview / 概述

**Mobile PWA Monitor** builds validated W3C Web App Manifest JSON documents, safe offline service-worker cache-policy blueprints (pure static strings), self-contained responsive HTML status-card views (zero external CDNs, scripts, links, or iframes), and metric alert threshold evaluations.

**移动端 PWA 状态监控生成器**纯离线构建合规的 W3C Web App Manifest JSON、安全静态 Service Worker 缓存策略蓝图、零外部 CDN 的响应式状态卡片 HTML 视图以及指标告警阈值检测报告。

## Tools / 工具列表

| Tool Name | Purpose |
|---|---|
| `build_pwa_manifest` | Validate and build a mobile Web App Manifest JSON object with relative-path safety checks. |
| `build_sw_policy` | Generate a declarative service-worker cache policy JSON and safe static JS blueprint. |
| `evaluate_metric_alerts` | Evaluate numeric service metrics against warning/critical threshold rules. |
| `render_status_cards_html` | Render self-contained responsive status cards with inline SVG sparklines and alert badges. |

## CLI Usage / 命令行用法

```bash
python src/mobile_pwa_monitor.py --list-tools
python src/mobile_pwa_monitor.py --tool build_pwa_manifest --args '{"name":"Node Monitor","short_name":"Monitor"}'
```

## License / 许可证

MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
