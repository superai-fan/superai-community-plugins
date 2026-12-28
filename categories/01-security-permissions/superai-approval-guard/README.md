# SuperAI Approval Guard / SuperAI 自动授权与风险审查引擎

[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg?style=flat-square)](./LICENSE)
[![SuperAI Plugin](https://img.shields.io/badge/SuperAI-Native%20Core%20Plugin-111111.svg?style=flat-square)](./superai-plugin.json)
[![Website](https://img.shields.io/badge/Website-superai.fan-000000.svg?style=flat-square)](https://superai.fan)

- **English**: Clean-room least-privilege authorization policy engine classifying tool calls into ALLOW, PROMPT, or DENY with workspace path-boundary enforcement.
- **中文**: 净室最小权限自动授权审查引擎，基于工作区路径沙盒与高危规则将工具调用分为放行、确认与硬阻断三档。
- **Official Category / 官方分类**: `security-permissions` (安全与权限)
- **Compat / 兼容协议**: `superai`, `mcp`, `skill_md`

## Quick Start / 快速使用

```bash
python -m src.approval_guard --list-tools
pytest -q
```

See [`SKILL.md`](./SKILL.md) for agent integration instructions and [`superai-plugin.json`](./superai-plugin.json) for manifest metadata.

## Links & License

- Official Portal: [https://superai.fan](https://superai.fan)
- Official Plugin Registry: [https://github.com/superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)
- License: [MIT](./LICENSE)
