# deeplink-route-qa

**Universal Link, App Link & Scheme Auditor / 移动端深链与路由映射审计器**

Pure Python 3.12 stdlib plugin that audits mobile deep-link configurations: Apple `apple-app-site-association` (AASA), Android `assetlinks.json`, and app route tables for wildcard/shadowing collisions, missing fallback screens, custom-scheme collision risks, and open-redirect query parameters.

纯 Python 3.12 标准库插件：审计移动端深链配置（Apple AASA、Android `assetlinks.json` 及自定义 URI Scheme 路由表），识别通配路径遮蔽与冲突、缺少兜底页面、Scheme 劫持风险及开放重定向参数漏洞。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_aasa_config` | Validate Apple AASA `applinks` structure, appID format, component/path rules, and wildcard ordering. / 校验 Apple AASA 结构、appID 格式、路径组件与通配优先级风险。 |
| `audit_assetlinks` | Validate Android Digital Asset Links JSON statements, relation strings, package names, and SHA-256 fingerprints. / 校验 Android `assetlinks.json` 关系声明、包名与 SHA-256 指纹格式。 |
| `audit_route_table` | Check unified route mappings for collisions, shadowed patterns, missing web fallbacks, and open-redirect params. / 检查路由表冲突、遮蔽规则、缺少网页兜底与开放重定向风险参数。 |
| `match_deeplink_url` | Simulate matching a candidate deep-link URL against the route table and inspect captured params & fallback. / 模拟深链 URL 路由匹配，返回命中屏幕、提取参数与兜底行为。 |

## CLI Usage / 命令行用法

```bash
python -m src.deeplink_route_qa --list-tools

python -m src.deeplink_route_qa --tool audit_route_table --args '{"routes":[{"pattern":"/orders/:id","screen":"OrderDetail","fallback_url":"https://app.example.com/orders"}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
