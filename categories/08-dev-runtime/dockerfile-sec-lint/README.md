# Dockerfile Security Linter / Dockerfile 安全与规范审计器

Pure-Python 3.12 stdlib offline Dockerfile security linter and multi-stage optimizer.
纯 Python 3.12 标准库离线 Dockerfile 安全审计与多阶段优化插件。

- Homepage: <https://superai.fan/plugins/dockerfile-sec-lint>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Multi-Stage Parser**: Parses continuations, directives, build stages, aliases, and `COPY --from=` stage graphs.
  **多阶段解析**：支持续行符、指令头、构建阶段、别名及 `COPY --from=` 依赖关系。
- **Security & Hardening Rules (`DF001`–`DF012`)**: Checks unpinned `:latest` tags, missing non-root `USER`, risky `ADD`/`COPY` wildcards, missing `HEALTHCHECK`, privileged ports, credential-like `ENV`/`ARG` keys, pipe-to-shell downloads, relative `WORKDIR`, and shell-form `CMD`.
  **安全规则检查**：检测未锁定标签、缺失非 root 用户、风险 `ADD`/`COPY`、缺失健康检查、特权端口、敏感变量键名与管道执行模式。
- **Layer Bloat Analyzer**: Detects consecutive `RUN` chains and uncleaned package-manager caches.
  **层膨胀分析**：识别连续 `RUN` 指令与未清理的包管理器缓存。
- **Hardened Generator**: Produces hardened multi-stage Dockerfile suggestions for Python, Node, Go, or generic workloads.
  **加固建议生成**：按技术栈生成带非 root 用户、健康检查与 exec 形式 `CMD` 的多阶段模板。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `lint_dockerfile` | Full security and best-practice lint with score, grade, and rule findings. |
| `parse_stages` | Parse multi-stage Dockerfile structure and stage copy graph. |
| `analyze_layers` | Estimate layer count, consecutive `RUN` merges, and cache bloat. |
| `suggest_hardened` | Generate a hardened multi-stage Dockerfile recommendation. |
| `explain_rule` | Explain one rule (`DF001`–`DF012`) or list all rules. |

## CLI Usage / 命令行用法

```bash
python -m src.dockerfile_sec_lint --list-tools
python -m src.dockerfile_sec_lint --tool lint_dockerfile --args '{"content": "FROM python:3.12-slim\nCMD [\"python\", \"app.py\"]\n"}'
```

## Python API Example / Python 调用示例

```python
from src.dockerfile_sec_lint import handle_tool

out = handle_tool("lint_dockerfile", {"content": "FROM python:latest\nCOPY . .\n"})
print(out["ok"], out["result"]["grade"], len(out["result"]["findings"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
