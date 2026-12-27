# mobile-bundle-qa

**App Asset Weight, Format & Dup Auditor** / **移动端静态资源体积格式与重复审计器**

Pure Python 3.12 stdlib plugin (`superai-mobile-bundle-qa`, category `远程与移动端`, mode `cloud_mcp`) for auditing declarative mobile asset inventories against weight budgets, modern format rules, and deduplication checks.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_asset_inventory` | Audit assets for oversized files, legacy formats, excessive dimensions, and duplicate blobs. | 审计资源清单中的超大文件、过时格式、过大像素与重复哈希。 |
| `find_duplicate_assets` | Group duplicate assets by hash and calculate reclaimable bytes. | 按哈希分组重复资源并计算可回收体积。 |
| `check_feature_budgets` | Compare per-feature asset totals against configured KB budgets. | 对比各业务模块资源总量与预设 KB 预算。 |
| `suggest_format_savings` | Estimate savings from converting legacy raster images to WebP/AVIF/SVG and emit Markdown report. | 估算迁移至现代格式的体积收益并生成 Markdown 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_bundle_qa --list-tools
python -m src.mobile_bundle_qa --tool audit_asset_inventory --args '{"assets": [{"path": "img/hero.png", "bytes": 420000, "sha256": "aaa", "feature": "home"}]}'
python -m src.mobile_bundle_qa --tool find_duplicate_assets --args '{"assets": [{"path": "a.png", "bytes": 10000, "sha256": "h1"}, {"path": "b.png", "bytes": 10000, "sha256": "h1"}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
