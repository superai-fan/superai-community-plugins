# app-store-meta-qa

**iOS/Android Store Listing Metadata Auditor / 应用商店上架文案与素材规范审计器**

Pure Python 3.12 stdlib plugin that audits iOS App Store and Google Play listing metadata: title/subtitle/description char limits, iOS 100-byte keyword packing, duplicate keyword pruning, bilingual release-note checks, screenshot count/resolution validation, and prohibited placeholder detection.

纯 Python 3.12 标准库插件：审计 iOS App Store 与 Google Play 上架元数据，涵盖标题/副标题/描述字数限制、iOS 100 字节关键词上限与去重优化、双语更新日志校验、截图数量/尺寸验证及占位符检查。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_store_listing` | Validate store metadata limits, placeholders, policy URLs, and compute a readiness score (0–100). / 校验商店元数据上限、占位符与隐私链接并计算上架就绪分（0–100）。 |
| `optimize_ios_keywords` | Deduplicate comma-separated iOS keywords, remove title overlaps, and pack within the 100-byte UTF-8 cap. / 对 iOS 关键词去重、剔除标题重复词并按 100 字节 UTF-8 上限打包。 |
| `audit_screenshot_specs` | Validate screenshot count, orientation consistency, and minimum dimensions per store platform. / 校验各平台截图数量、方向一致性及最小像素尺寸规范。 |
| `check_release_notes_parity` | Check bilingual release notes length limits, bullet hygiene, and placeholder tokens across locales. / 校验多语言版本更新日志长度上限、条目规范及占位符残留。 |

## CLI Usage / 命令行用法

```bash
python -m src.app_store_meta_qa --list-tools

python -m src.app_store_meta_qa --tool optimize_ios_keywords --args '{"title":"Pulse Note","keywords":"note,notes,sync,pulse,offline,sync,markdown"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
