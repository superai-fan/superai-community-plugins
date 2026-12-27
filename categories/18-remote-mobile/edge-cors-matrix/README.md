# edge-cors-matrix

**Multi-Origin CORS Preflight & Header QA** / **多源站 CORS 预检与响应头合规审计器**

Pure Python 3.12 stdlib plugin (`superai-edge-cors-matrix`, category `远程与移动端`, mode `cloud_mcp`) for auditing multi-origin CORS configurations, simulating browser `OPTIONS` preflight checks, and building origin × method matrices.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_cors_policy` | Detect wildcard+credentials violations, null/HTTP origins, unsafe methods, and excessive max-age. | 检测 `*` 与凭证共存漏洞、null/HTTP 源、危险方法与过大缓存时长。 |
| `simulate_preflight` | Simulate an OPTIONS preflight returning allow/deny decision and emitted `Access-Control-*` headers. | 仿真单次 OPTIONS 预检并返回放行结论与完整 CORS 响应头。 |
| `build_cors_matrix` | Evaluate an origin × method preflight matrix across a policy. | 生成源站 × HTTP 方法的批量预检矩阵。 |
| `render_cors_report_md` | Export a Markdown CORS security audit and preflight matrix report. | 导出包含安全审计结论与预检矩阵的 Markdown 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.edge_cors_matrix --list-tools
python -m src.edge_cors_matrix --tool simulate_preflight --args '{"policy": {"allowed_origins": ["https://app.example.test"], "allowed_methods": ["GET", "POST"], "allowed_headers": ["Content-Type"], "allow_credentials": true}, "origin": "https://app.example.test", "method": "POST", "request_headers": ["Content-Type"]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
