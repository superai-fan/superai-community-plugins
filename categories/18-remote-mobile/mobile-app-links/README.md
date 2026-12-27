# mobile-app-links

**iOS/Android Route Conflict & Fallback QA** / **双端深链路由覆盖与降级网页审计器**

Pure Python 3.12 stdlib plugin (`superai-mobile-app-links`, category `远程与移动端`, mode `cloud_mcp`) for auditing route parity across iOS universal links, Android intent-filters, and web fallback pages.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_route_parity` | Cross-check sample paths across iOS, Android, and Web to flag mismatches and dead ends. | 跨 iOS、Android 与 Web 校验示例路径覆盖一致性与死链。 |
| `resolve_deep_link` | Match a single path against iOS, Android, and Web route rules. | 检查单条路径在双端与网页降级规则中的命中结果。 |
| `find_route_conflicts` | Detect shadowed or duplicate patterns within route lists. | 检测路由列表中的通配遮蔽与重复冲突。 |
| `render_route_matrix_md` | Export a Markdown cross-platform route coverage table. | 导出 Markdown 跨端深链覆盖矩阵表。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_app_links --list-tools
python -m src.mobile_app_links --tool audit_route_parity --args '{"ios_paths": ["/items/*"], "android_patterns": ["/items/.*"], "web_routes": ["/items/*"], "sample_paths": ["/items/42"]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
