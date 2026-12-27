# deep-link-builder

**UTM, Campaign & App Deep-Link Studio / 渠道参数 UTM 与应用深链合规生成器**

Pure Python 3.12 stdlib plugin (no `urllib` import, no network access) that constructs canonical campaign URLs with normalized UTM tags, validates length/charset/PII hygiene, checks batches of campaign links for tag collisions, and strips tracking parameters cleanly.

纯 Python 3.12 标准库插件（无 `urllib` 导入、无网络请求）：构建参数规范化与字典序排列的 UTM 渠道与应用深链 URL，执行长度/字符集/敏感信息检查、批量链接冲突检测以及跟踪参数清洗。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `build_utm_link` | Build a canonical campaign/deep-link URL with normalized UTM parameters and hygiene checks. / 生成规范化 UTM 渠道/深链 URL 并输出长度与合规检查结果。 |
| `audit_campaign_url` | Audit an existing campaign URL for missing UTMs, casing drift, length overflow, duplicate keys, and PII-like values. / 审计现有活动链接的缺失参数、大小写漂移、超长、重复键与敏感信息风险。 |
| `detect_campaign_collisions` | Scan a batch of campaign specs for colliding canonical URLs or ambiguous UTM tuples. / 批量检测活动链接配置中的规范 URL 重复或 UTM 组合冲突。 |
| `strip_tracking_params` | Remove known tracking query params from a URL while preserving functional parameters and fragments. / 清洗 URL 中的追踪参数，保留业务查询参数与锚点。 |

## CLI Usage / 命令行用法

```bash
python -m src.deep_link_builder --list-tools

python -m src.deep_link_builder --tool build_utm_link --args '{"base_url":"https://app.example.com/pricing","utm_source":"Newsletter","utm_medium":"Email","utm_campaign":"Summer Launch 2026"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
