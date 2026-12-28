# mobile-deep-uri

**Mobile Deep-Link URI Template & Param QA** / **移动端深链 URI 模板与参数安全校验器**

Pure Python 3.12 stdlib plugin (`superai-mobile-deep-uri`, category `远程与移动端`, mode `cloud_mcp`) for expanding, matching, and security-auditing mobile deep-link URI templates and parameters without `urllib` or external packages.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `expand_uri_template` | Expand a deep-link URI template with validated typed parameters and query encoding. | 使用强类型校验后的参数安全展开深链 URI 模板并编码查询串。 |
| `match_uri_against_template` | Extract and validate path/query params from a concrete deep-link URI. | 从真实深链 URI 中提取并校验路径与查询参数。 |
| `audit_deeplink_uri` | Audit a URI against scheme/host allowlists, open-redirect keys, and traversal patterns. | 按协议/域名白名单审计 URI，识别开放重定向与路径穿越风险。 |
| `validate_template_catalog` | Audit a catalog of deep-link templates for duplicate names, collisions, and missing types. | 审计深链模板目录中的重名、冲突与参数类型缺口。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_deep_uri --list-tools
python -m src.mobile_deep_uri --tool audit_deeplink_uri --args '{"uri": "https://app.example.test/orders/42", "allowed_hosts": ["app.example.test"]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
