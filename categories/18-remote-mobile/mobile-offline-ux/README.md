# mobile-offline-ux

**Offline Banner, Queue & Conflict UX Spec** / **移动端弱网断网状态与冲突交互规范审计器**

Pure Python 3.12 stdlib plugin (`superai-mobile-offline-ux`, category `远程与移动端`, mode `hybrid`) for auditing mobile screen offline readiness, pending-sync queue indicators, destructive-action guards, conflict UX copy, and rendering zero-CDN readiness boards.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_offline_screen_specs` | Audit screen specs for banners, cache reads, queues, timestamps, retries, and conflict guards. | 审计页面规格的断网横幅、缓存读、队列提示、时间戳、重试按钮与冲突防护。 |
| `score_offline_readiness` | Compute an overall L0–L4 offline maturity tier and capability coverage matrix. | 计算整体 L0–L4 离线就绪等级与各能力覆盖率矩阵。 |
| `generate_ux_copy_pack` | Generate canonical bilingual EN/ZH offline, queued, retrying, and conflict microcopy. | 生成双语标准断网、排队中、重试中、冲突与恢复文案包。 |
| `render_offline_spec_html` | Render a zero-CDN, zero-JS HTML offline readiness dashboard. | 渲染零 CDN 零脚本的离线交互就绪度看板 HTML。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_offline_ux --list-tools
python -m src.mobile_offline_ux --tool generate_ux_copy_pack --args '{"app_name": "SuperAI"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
