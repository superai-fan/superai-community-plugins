# WSL Conf Optimizer / WSL 配置优化分析器

Pure Python 3.12 stdlib INI analyzer and generator for WSL `wsl.conf` and `.wslconfig` files. Validates settings offline and computes balanced host-vs-VM resource allocations.

纯 Python 3.12 标准库 INI 配置分析与优化插件，用于离线校验 `wsl.conf` 与 `.wslconfig`，计算宿主机与 WSL 虚拟机的合理资源分配并生成带注释配置与差异对比。

- Homepage: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT

## Tools / 工具列表

1. **`analyze_config`**: Parse `wsl.conf` or `.wslconfig` INI text, validate sections/keys/values, and report warnings or unknown keys.
2. **`compute_memory_split`**: Calculate recommended VM RAM, swap size, processor count, and memory reclaim mode from host capacity and workload profile.
3. **`optimize_config`**: Generate an annotated `.wslconfig` or `wsl.conf` along with a unified diff against an optional baseline config.

## CLI Usage / 命令行用法

```bash
python src/wsl_conf_optimizer.py --list-tools
python src/wsl_conf_optimizer.py --tool compute_memory_split --args '{"host_ram_gb":32,"host_cores":16,"workload":"dev"}'
```
