# cross-os-path-map — Multi-Root Host/WSL/Container Path Mapper / 多根目录宿主机/WSL/容器路径映射器

Clean-room, zero-dependency Python 3.12 MCP plugin that translates and audits declarative multi-root path mappings across Windows drive paths (normalized forward slashes), WSL `/mnt/<drive>/...`, native ext4 roots, and container bind-mount targets.

无外部依赖的纯 Python 3.12 MCP 插件，用于在 Windows 盘符路径、WSL `/mnt/<drive>/...` 挂载、原生 ext4 根目录与容器挂载目标之间执行确定性路径转换与映射冲突审计。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `translate_mapped_path` | Translate a path from `host`, `wsl`, or `container` coordinate space into all configured layers using longest-prefix matching. / 基于最长前缀匹配在 `host`、`wsl` 与 `container` 三层空间之间转换路径。 |
| `audit_mount_mappings` | Audit mount mapping tables for duplicate targets, nested overlaps, relative roots, and DrvFs bind-mount performance hints. / 审计挂载映射表中的目标冲突、嵌套重叠、相对根路径与 DrvFs 性能提示。 |
| `batch_translate_paths` | Batch-translate a list of paths into a chosen target space reporting mapped vs unmapped entries. / 批量将路径列表转换至目标空间并报告已映射与未映射项。 |
| `export_compose_volumes` | Render clean declarative `source:target:mode` bind-mount volume strings for WSL or host layers. / 导出面向 WSL 或宿主机层的整洁 `source:target:mode` 挂载卷清单。 |

## CLI Usage / 命令行用法

```bash
python -m src.cross_os_path_map --list-tools

python -m src.cross_os_path_map --tool translate_mapped_path --args '{"path":"e:/workspace/app/src/main.py","from_layer":"host","mappings":[{"host":"e:/workspace/app","wsl":"/mnt/e/workspace/app","container":"/workspace"}]}'

python -m src.cross_os_path_map --tool audit_mount_mappings --args '{"mappings":[{"host":"e:/app","wsl":"/mnt/e/app","container":"/workspace"}]}'

python -m src.cross_os_path_map --tool batch_translate_paths --args '{"paths":["/workspace/a.py","/other/b.py"],"from_layer":"container","to_layer":"wsl","mappings":[{"host":"e:/app","wsl":"/mnt/e/app","container":"/workspace"}]}'

python -m src.cross_os_path_map --tool export_compose_volumes --args '{"mappings":[{"host":"e:/app","wsl":"/opt/app","container":"/workspace","mode":"ro"}],"source_layer":"wsl"}'
```
