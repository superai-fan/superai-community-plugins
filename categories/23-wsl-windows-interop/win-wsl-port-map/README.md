# win-wsl-port-map — Multi-Project Port Allocation & Env Spec / 多项目端口分配表与服务发现映射器

Clean-room, zero-dependency Python 3.12 MCP plugin for deterministic non-overlapping port-range allocation across projects and WSL distros, emitting `localhost`-only service-discovery maps and environment variable snippets.

无外部依赖的纯 Python 3.12 MCP 插件，用于为多项目及多 WSL 发行版分配确定性、无重叠的端口区间，审计冲突并导出仅使用 `localhost` 的服务发现映射表与环境变量配置片段。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `allocate_project_ports` | Assign deterministic non-overlapping port blocks to projects and named services starting from `base_port`. / 从起始端口 `base_port` 为多个项目及其服务分配无重叠的确定性端口块。 |
| `audit_port_allocations` | Audit existing port allocation records for duplicate ports, overlapping project ranges, privileged ports, and non-`localhost` bind hosts. / 审计现有端口分配表中的端口重复、区间重叠、特权端口与非 `localhost` 绑定主机。 |
| `export_service_config` | Export clean `KEY=VALUE` configuration lines and structured service URLs (`localhost` only) for a project or distro. / 导出指定项目或发行版的整洁 `KEY=VALUE` 配置行与 `localhost` 服务 URL 清单。 |
| `plan_distro_port_blocks` | Partition a contiguous port pool across multiple WSL distros with reserve buffers and capacity stats. / 在多 WSL 发行版之间按步长与预留缓冲区切分连续端口池并输出容量统计。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_wsl_port_map --list-tools

python -m src.win_wsl_port_map --tool allocate_project_ports --args '{"base_port":31000,"block_size":20,"projects":[{"name":"alpha","distro":"ubuntu-dev","services":["web","api","db"]}]}'

python -m src.win_wsl_port_map --tool audit_port_allocations --args '{"allocations":[{"project":"alpha","service":"web","port":31000,"host":"localhost"},{"project":"beta","service":"api","port":31000,"host":"localhost"}]}'

python -m src.win_wsl_port_map --tool export_service_config --args '{"project":"alpha","services":[{"name":"web","port":31000,"scheme":"http"},{"name":"api","port":31001,"scheme":"http"}]}'

python -m src.win_wsl_port_map --tool plan_distro_port_blocks --args '{"distros":["ubuntu-dev","alpine-qa"],"base_port":32000,"block_size":500}'
```
