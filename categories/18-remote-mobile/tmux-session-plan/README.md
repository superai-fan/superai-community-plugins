# tmux-session-plan

**Remote Multiplexer Session Orchestrator / 远程终端多路复用编排器**

Pure Python 3.12 stdlib plugin that validates declarative remote workspace profiles, compiles them into safe `tmux` shell scripts or `zellij` KDL layouts, renders ASCII topology previews, and runs static command-safety checks. It never executes shell commands or opens network sockets.

纯 Python 3.12 标准库插件：将声明式远程工作区配置校验并编译为安全的 `tmux` 脚本或 `zellij` KDL 布局，支持 ASCII 分屏拓扑预览以及启动命令静态安全审计。本插件不执行任何外部命令，也不发起网络连接。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `validate_workspace_profile` | Validate session/window names, split proportions, minimum pane geometry, and safe environment keys. / 校验会话与窗口命名、分屏比例总和、最小窗格尺寸及安全环境变量键名。 |
| `compile_session_layout` | Compile a workspace profile to a strictly quoted `tmux` script or `zellij` KDL layout. / 将工作区配置编译为严格转义的 `tmux` 脚本或 `zellij` KDL 布局文本。 |
| `render_ascii_preview` | Render an ASCII box preview for each window showing pane titles, shares, and estimated size. / 按终端宽高渲染每个窗口的 ASCII 分屏预览，展示窗格标题、比例与预估尺寸。 |
| `lint_startup_commands` | Scan startup commands for destructive flags, pipe-to-shell, inline secrets, and risky expansions. / 静态检查启动命令中的高危删除、管道执行、硬编码口令与未加引号变量展开等风险。 |

## CLI Usage / 命令行用法

```bash
python -m src.tmux_session_plan --list-tools

python -m src.tmux_session_plan --tool validate_workspace_profile --args '{"profile":{"name":"ops-node","target":"tmux","windows":[{"name":"monitor","layout":"horizontal","panes":[{"id":"logs","title":"Logs","ratio":60,"cmd":"tail -n 100 /var/log/app.log"},{"id":"top","title":"Metrics","ratio":40,"cmd":"htop"}]}]}}'

python -m src.tmux_session_plan --tool compile_session_layout --args '{"profile":{"name":"ops-node","target":"zellij","windows":[{"name":"dev","layout":"vertical","panes":[{"id":"ed","ratio":70},{"id":"sh","ratio":30}]}]}}'

python -m src.tmux_session_plan --tool render_ascii_preview --args '{"profile":{"name":"ops-node","cols":80,"rows":24,"windows":[{"name":"main","layout":"horizontal","panes":[{"id":"left","title":"Editor","ratio":60},{"id":"right","title":"Shell","ratio":40}]}]}}'

python -m src.tmux_session_plan --tool lint_startup_commands --args '{"profile":{"name":"ops-node","windows":[{"name":"main","panes":[{"id":"p1","cmd":"rm -rf /"}]}]}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
