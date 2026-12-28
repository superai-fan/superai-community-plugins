# SuperAI Timeline Rewind / SuperAI 会话时间线回溯引擎

[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg?style=flat-square)](./LICENSE)
[![SuperAI Plugin](https://img.shields.io/badge/SuperAI-Native%20Core%20Plugin-111111.svg?style=flat-square)](./superai-plugin.json)
[![Website](https://img.shields.io/badge/Website-superai.fan-000000.svg?style=flat-square)](https://superai.fan)

- **English**: Clean-room branching turn checkpoint engine supporting immutable state digests, file-digest diffs, and safe timeline rewind planning.
- **中文**: 净室多分支对话时间线与检查点回溯引擎，支持不可变轮次摘要、工作区文件哈希比对与安全分支回滚规划。
- **Official Category / 官方分类**: `sessions-messaging` (会话与消息)
- **Compat / 兼容协议**: `superai`, `mcp`, `skill_md`

## Quick Start / 快速使用

```bash
python -m src.timeline_rewind --list-tools
pytest -q
```

See [`SKILL.md`](./SKILL.md) for agent integration instructions and [`superai-plugin.json`](./superai-plugin.json) for manifest metadata.

## Links & License

- Official Portal: [https://superai.fan](https://superai.fan)
- Official Plugin Registry: [https://github.com/superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)
- License: [MIT](./LICENSE)
