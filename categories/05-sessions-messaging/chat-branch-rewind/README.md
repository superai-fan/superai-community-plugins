# Chat Branch Rewind / 对话分支与安全回溯

Tree-structured conversation branch manager with deterministic SHA-256 checkpointing, branch diffing, and non-destructive rewind.

树状对话分支管理工具，支持确定性 SHA-256 检查点快照、分支差异对比与自动备份的安全回溯。

## Features / 核心特性

- **Deterministic Checkpoints**: Every node carries a SHA-256 hash chained from its parent node for integrity verification.
- **Branch Management**: Create named branches from any historical node or checkpoint and inspect full linear paths.
- **Branch Diff**: Find the lowest common ancestor (LCA) and list unique messages added on each branch.
- **Safe Rewind**: Rewind a branch head to an earlier node or checkpoint while preserving discarded turns in a backup branch.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `apply_branch_ops` | Initialize a conversation tree and apply append, checkpoint, branch, and checkout operations. |
| `diff_branches` | Compare two branches from their common ancestor and report added/diverged turns. |
| `rewind_to_checkpoint` | Safely rewind a branch to a named checkpoint or node ID with an automatic backup branch. |

## CLI Usage / 命令行用法

```bash
python -m src.chat_branch_rewind --list-tools
python -m src.chat_branch_rewind --tool apply_branch_ops --args '{"ops":[{"op":"append","role":"user","content":"Start"}]}'
```

## Python API Example

```python
from src import handle_tool

built = handle_tool(
    "apply_branch_ops",
    {
        "ops": [
            {"op": "append", "role": "user", "content": "Draft v1"},
            {"op": "checkpoint", "name": "cp-v1"},
            {"op": "append", "role": "assistant", "content": "Reply v1"},
        ]
    },
)
assert built["ok"] is True
```

## Links & License

- Homepage: https://superai.fan/plugins/chat-branch-rewind
- Community: https://github.com/superai-fan
- License: MIT
