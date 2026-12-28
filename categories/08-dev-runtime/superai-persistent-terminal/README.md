# SuperAI Persistent Terminal / SuperAI 持久化终端会话管理器

[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg?style=flat-square)](./LICENSE)
[![SuperAI Plugin](https://img.shields.io/badge/SuperAI-Native%20Core%20Plugin-111111.svg?style=flat-square)](./superai-plugin.json)
[![Website](https://img.shields.io/badge/Website-superai.fan-000000.svg?style=flat-square)](https://superai.fan)

- **English**: Clean-room workspace terminal state tracker with dangerous-command guards, sensitive environment redaction, and shell-free argv execution.
- **中文**: 净室工作区持久化终端状态管理器，支持高危命令拦截、敏感环境变量自动脱敏及无 shell 注入风险的 argv 安全执行。
- **Official Category / 官方分类**: `dev-runtime` (开发与运行时)
- **Compat / 兼容协议**: `superai`, `mcp`, `skill_md`

## Quick Start / 快速使用

```bash
python -m src.persistent_terminal --list-tools
pytest -q
```

See [`SKILL.md`](./SKILL.md) for agent integration instructions and [`superai-plugin.json`](./superai-plugin.json) for manifest metadata.

## Links & License

- Official Portal: [https://superai.fan](https://superai.fan)
- Official Plugin Registry: [https://github.com/superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)
- License: [MIT](./LICENSE)
