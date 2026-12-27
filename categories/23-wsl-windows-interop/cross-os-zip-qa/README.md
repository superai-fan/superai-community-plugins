# cross-os-zip-qa — Release Archive Layout & Permission Audit / 跨系统发布压缩包结构与权限位审计器

Clean-room, zero-dependency Python 3.12 MCP plugin for auditing zip and tar release archive manifests across Windows, macOS, and WSL Linux targets.

无外部依赖的纯 Python 3.12 MCP 插件，用于审计跨 Windows、macOS 与 WSL Linux 的 zip/tar 发布压缩包条目结构、权限位与路径兼容性。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `audit_release_archive` | Inspect archive entries for tar-bomb layout, path traversal, Windows reserved names, case collisions, OS junk files, and mode bits. / 检查压缩包是否存在散包、路径穿越、保留名、大小写冲突、垃圾文件与权限位异常。 |
| `check_root_wrapping` | Verify whether all entries share a single clean top-level folder and optionally match an expected prefix. / 校验所有条目是否位于单一顶层目录下并可选匹配预期前缀。 |
| `audit_archive_permissions` | Validate octal file modes for expected executable scripts/binaries, over-permissive 0777 bits, and missing read bits. / 校验八进制文件权限位中的可执行标记、过宽 0777 权限与缺失读权限。 |
| `suggest_archive_cleanup` | Produce a clean release entry plan excluding OS junk and unsafe entries while recommending permission fixes. / 生成剔除垃圾与不安全条目并附带权限修复建议的发布包清单。 |

## CLI Usage / 命令行用法

```bash
python -m src.cross_os_zip_qa --list-tools

python -m src.cross_os_zip_qa --tool audit_release_archive --args '{"entries":[{"path":"app-1.0/bin/cli.sh","mode":"0755"},{"path":"app-1.0/README.md","mode":"0644"}],"expected_root":"app-1.0"}'

python -m src.cross_os_zip_qa --tool check_root_wrapping --args '{"paths":["pkg-1.0/README.md","pkg-1.0/src/main.py"]}'

python -m src.cross_os_zip_qa --tool audit_archive_permissions --args '{"entries":[{"path":"pkg/bin/run","mode":"0644"},{"path":"pkg/data.json","mode":"0777"}]}'

python -m src.cross_os_zip_qa --tool suggest_archive_cleanup --args '{"entries":[{"path":"pkg/README.md","mode":"0644"},{"path":"pkg/.DS_Store","mode":"0644"}]}'
```
