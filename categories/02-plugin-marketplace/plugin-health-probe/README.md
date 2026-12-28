# Plugin Health Probe / 插件健康与上架就绪检查器

Pure-Python 3.12 stdlib offline plugin health and marketplace readiness auditor checking manifests, package files, doc-vs-code tool drift, and readiness scores.
纯 Python 3.12 标准库离线插件健康与上架就绪检查插件，覆盖清单校验、文件完整性、文档与代码漂移检测以及就绪评分。

- Homepage: <https://superai.fan/plugins/plugin-health-probe>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Manifest Contract Check**: Validate the 14-key `superai-plugin.json` specification, bilingual summaries, tag budgets, license, and execution mode.
  **清单契约校验**：校验 14 键清单结构、双语简介长度、标签数量与执行模式。
- **Doc-vs-Code Tool Drift**: Compare tool names declared in `TOOL_SPEC` against tools listed in `README.md` to spot undocumented or stale entries.
  **文档与代码漂移检测**：比对 `README.md` 与 `TOOL_SPEC`，识别未记录或过时的工具名。
- **Package File Hygiene**: Verify required layout files (`superai-plugin.json`, `LICENSE`, `README.md`, `src/__init__.py`, module, tests, optional `SKILL.md`) and flag dotfiles or unwanted data files.
  **包文件卫生检查**：检查必备目录与文件，标记隐藏文件或异常数据文件。
- **Weighted Readiness Score**: Produce a 0–100 marketplace listing readiness score, grade (`A`–`F`), and verdict (`ready` / `needs_work` / `blocked`).
  **就绪评分报告**：输出 0–100 分加权评分、等级与上架裁决。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `check_manifest_health` | Strictly validate a `superai-plugin.json` manifest dict. |
| `check_doc_tool_drift` | Detect undocumented or stale tool names between README and `TOOL_SPEC`. |
| `audit_package_files` | Verify required plugin files and flag suspicious filenames. |
| `compute_readiness_score` | Compute weighted 0–100 listing readiness score and verdict. |
| `probe_plugin_snapshot` | Run end-to-end health probe over a plugin snapshot object. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_health_probe --list-tools
python -m src.plugin_health_probe --tool audit_package_files --args '{"files": ["superai-plugin.json", "LICENSE", "README.md", "src/__init__.py", "src/demo.py", "tests/test_demo.py"], "slug": "demo"}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_health_probe import handle_tool

out = handle_tool("check_doc_tool_drift", {
    "readme": "| `ping` | Check health. |\n",
    "tool_spec": [{"name": "ping", "description": "Check health."}],
})
print(out["ok"], out["result"]["in_sync"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
