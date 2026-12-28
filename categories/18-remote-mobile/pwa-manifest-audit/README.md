# pwa-manifest-audit

**PWA Web Manifest & Offline Readiness Auditor / PWA 清单与离线就绪审计器**

Pure Python 3.12 stdlib plugin that audits `manifest.webmanifest` definitions for installability, icon coverage (including maskable icons), `start_url`/`scope` alignment, color/display metadata, and generates a minimal Service Worker cache plan JSON ready to drop into static builds.

纯 Python 3.12 标准库插件：审计 `manifest.webmanifest` 清单的可安装性、图标尺寸与 `maskable` 覆盖矩阵、`start_url` 与 `scope` 作用域一致性、显示模式及配色属性，并输出可直接使用的精简 Service Worker 缓存策略 JSON。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_pwa_manifest` | Validate core manifest fields, colors, display mode, shortcuts, and compute an installability score (0–100). / 校验核心清单字段、颜色格式、显示模式、快捷方式并计算可安装评分（0–100）。 |
| `analyze_icon_matrix` | Check icon sizes, MIME types, duplicate declarations, and `any`/`maskable` coverage for 192px & 512px targets. / 审计图标尺寸、MIME 类型、重复声明以及 192px/512px 的 `any`/`maskable` 覆盖率。 |
| `check_scope_alignment` | Verify `start_url`, `scope`, `id`, and shortcut URLs share the same origin and remain inside `scope`. / 校验 `start_url`、`scope`、`id` 与快捷方式链接的同源性及作用域包含关系。 |
| `generate_sw_cache_plan` | Emit a ready-to-paste minimal Service Worker cache plan JSON with precache, runtime strategies, and budget. / 生成精简的 Service Worker 缓存策略 JSON，含预缓存、运行时策略与容量预算。 |

## CLI Usage / 命令行用法

```bash
python -m src.pwa_manifest_audit --list-tools

python -m src.pwa_manifest_audit --tool audit_pwa_manifest --args '{"manifest":{"name":"Field Console","short_name":"Field","start_url":"/app/","scope":"/app/","display":"standalone","theme_color":"#1b4332","background_color":"#f4f7f5","icons":[{"src":"/icons/192.png","sizes":"192x192","type":"image/png","purpose":"any"},{"src":"/icons/512.png","sizes":"512x512","type":"image/png","purpose":"maskable"}]}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
