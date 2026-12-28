# Plugin Tree Digest Verifier / 插件树摘要与防篡改校验器

Pure-Python 3.12 stdlib SHA-256 tree-manifest generator, tamper detector, manifest differ, and release-receipt verifier.
纯 Python 3.12 标准库离线插件包完整性校验插件，支持规范化树摘要生成、篡改检测、快照对比与确定性发布回执核验。

- Homepage: <https://superai.fan/plugins/plugin-sig-verify>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Canonical Tree Manifests**: Normalize relative POSIX paths, hash each file with SHA-256, and compute a deterministic root digest.
  **规范化树清单**：统一相对路径并生成逐文件 SHA-256 与根摘要。
- **Tamper Verification**: Compare manifests against live file maps to detect modified, missing, or unexpected extra files.
  **防篡改校验**：精确识别被修改、缺失或额外注入的文件。
- **Release Receipts**: Issue and verify deterministic SHA-256 sealed release receipts binding `plugin_id`, `version`, and root tree digest.
  **发布回执签发与核验**：生成绑定版本与根摘要的可追溯回执。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_tree_manifest` | Build a canonical SHA-256 tree manifest from a relative file map. |
| `verify_tree_manifest` | Verify a tree manifest against a snapshot, flagging modified, missing, and extra files. |
| `diff_tree_manifests` | Diff two tree manifests for added, removed, modified files, and byte delta. |
| `issue_release_receipt` | Issue a deterministic SHA-256 sealed release receipt for a tree manifest. |
| `verify_release_receipt` | Verify a release receipt seal against its tree manifest and metadata. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_sig_verify --list-tools
python -m src.plugin_sig_verify --tool build_tree_manifest --args '{"files": {"README.md": "# Demo\n", "src/app.py": "x = 1\n"}}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_sig_verify import handle_tool

files = {"README.md": "# Demo\n", "src/app.py": "x = 1\n"}
manifest = handle_tool("build_tree_manifest", {"files": files})["result"]
check = handle_tool("verify_tree_manifest", {"manifest": manifest, "files": files})
print(check["ok"], check["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
