# SSH Config Auditor / SSH 客户端配置安全审计器

- **Plugin ID**: `superai-ssh-config-auditor`
- **Category**: `远程与移动端`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `SuperAI`
- **Homepage**: [https://superai.fan/plugins/ssh-config-auditor](https://superai.fan/plugins/ssh-config-auditor)

## Overview / 概述

**SSH Config Auditor** parses raw OpenSSH client configuration text offline and lints it for security hardening issues: weak ciphers, MACs, and key-exchange algorithms, agent/X11 forwarding risks, password authentication, missing keepalives, legacy key types, disabled host-key checking, and duplicate `Host` aliases. It never reads local key files or opens network connections.

**SSH 客户端配置安全审计器**纯离线解析 OpenSSH 客户端配置文本，检测弱加密算法/MAC/KEX、代理与 X11 转发风险、密码认证、缺失保活参数、老旧密钥类型、关闭主机密钥校验及重复 `Host` 别名，并生成可复制的安全加固模板。不读取本地密钥文件、不发起网络连接。

## Tools / 工具列表

| Tool Name | Purpose |
|---|---|
| `parse_ssh_config` | Parse SSH client config text into structured global and `Host` blocks plus duplicate aliases. |
| `audit_ssh_config` | Run security hardening checks with severity levels, line numbers, score (0-100), and remediations. |
| `suggest_hardened_config` | Synthesize a hardened client config block preserving non-conflicting host entries. |

## CLI Usage / 命令行用法

```bash
python src/ssh_config_auditor.py --list-tools
python src/ssh_config_auditor.py --tool audit_ssh_config --args '{"config_text":"Host web\n  HostName host.example.test\n  ForwardAgent yes\n"}'
```

## License / 许可证

MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
