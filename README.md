<div align="center">

# SuperAI Community Plugins

**SuperAI Official Community Plugin Hub — 23 Categories of Audited Open-Source Plugins**

**SuperAI 官方社区插件总仓 · 23 大官方全品类覆盖 · 6 重零信任隐私安全审计认证**

[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg?style=flat-square)](./LICENSE)
[![Categories: 23 Official](https://img.shields.io/badge/Categories-23%2F23%20Official-111111.svg?style=flat-square)](https://github.com/superai-fan/superai-plugin-registry)
[![Live Plugins: 601](https://img.shields.io/badge/Community%20Plugins-601%20Audited-222222.svg?style=flat-square)](#23-official-categories--23-大官方分类总览)
[![Website](https://img.shields.io/badge/Website-superai.fan-000000.svg?style=flat-square)](https://superai.fan)

[Official Website](https://superai.fan) · [Download Desktop Clients](https://superai.fan/#clients) · [Official Plugin Registry](https://github.com/superai-fan/superai-plugin-registry) · [Desktop Plugin SDK](https://github.com/superai-fan/superai-desktop) · [Flagship 40 Plugins](https://github.com/superai-fan/superai-flagship-plugins)

</div>

---

## Overview / 总仓简介

**English**: The official community plugin monorepo for the **SuperAI** open-source ecosystem, organized cleanly into all **23 official plugin categories** (`categories/01-...` through `categories/23-...`). Every plugin ships with a strict Schema-v2 `superai-plugin.json` manifest (compatible with **SuperAI**, **MCP**, **SKILL.md**, and **DSH** runtimes), pure open-source code, and automated unit tests, verified through our 6-layer Zero-Trust privacy and security gate.

**中文**：**SuperAI** 官方开源社区插件总仓，完整覆盖全部 **23 大官方分类**（`categories/01-...` 至 `categories/23-...`）。每款插件均自带标准 `superai-plugin.json` 清单（统一兼容 **SuperAI / MCP / SKILL.md / DSH**）、纯洁净室源码与单元测试，并经过 6 重隐私安全与零信任投毒门禁核验。

---

## 23 Official Categories / 23 大官方分类总览

| # | Directory / 分类目录 | 中文分类 | English Category | Live Plugins |
| :---: | :--- | :--- | :--- | :---: |
| 01 | [`categories/01-security-permissions/`](./categories/01-security-permissions/) | **安全与权限** | Security & Permissions | `26` |
| 02 | [`categories/02-plugin-marketplace/`](./categories/02-plugin-marketplace/) | **插件市场与管理** | Plugin Marketplace & Management | `26` |
| 03 | [`categories/03-tools-capabilities/`](./categories/03-tools-capabilities/) | **工具与能力** | Tools & Capabilities | `26` |
| 04 | [`categories/04-workflow-automation/`](./categories/04-workflow-automation/) | **工作流与自动化** | Workflow & Automation | `26` |
| 05 | [`categories/05-sessions-messaging/`](./categories/05-sessions-messaging/) | **会话与消息** | Sessions & Messaging | `26` |
| 06 | [`categories/06-memory/`](./categories/06-memory/) | **记忆** | Memory | `26` |
| 07 | [`categories/07-skill-packs/`](./categories/07-skill-packs/) | **技能包** | Skill Packs | `26` |
| 08 | [`categories/08-dev-runtime/`](./categories/08-dev-runtime/) | **开发与运行时** | Development & Runtime | `26` |
| 09 | [`categories/09-browser-web/`](./categories/09-browser-web/) | **浏览器与网页** | Browser & Web | `26` |
| 10 | [`categories/10-models-accounts/`](./categories/10-models-accounts/) | **模型与账号接入** | Models & Account Access | `26` |
| 11 | [`categories/11-identity-comms/`](./categories/11-identity-comms/) | **身份与通信** | Identity & Communications | `25` |
| 12 | [`categories/12-vision-multimodal/`](./categories/12-vision-multimodal/) | **视觉与多模态** | Vision & Multimodal | `26` |
| 13 | [`categories/13-notifications-integrations/`](./categories/13-notifications-integrations/) | **通知与集成** | Notifications & Integrations | `25` |
| 14 | [`categories/14-docs-rendering/`](./categories/14-docs-rendering/) | **文档与渲染** | Docs & Rendering | `30` |
| 15 | [`categories/15-usage-billing/`](./categories/15-usage-billing/) | **用量与计费** | Usage & Billing | `25` |
| 16 | [`categories/16-entertainment/`](./categories/16-entertainment/) | **娱乐** | Entertainment | `25` |
| 17 | [`categories/17-voice-audio/`](./categories/17-voice-audio/) | **语音与音频** | Voice & Audio | `25` |
| 18 | [`categories/18-remote-mobile/`](./categories/18-remote-mobile/) | **远程与移动端** | Remote & Mobile | `25` |
| 19 | [`categories/19-themes-appearance/`](./categories/19-themes-appearance/) | **主题与外观** | Themes & Appearance | `25` |
| 20 | [`categories/20-agi-architecture/`](./categories/20-agi-architecture/) | **AGI 架构探索** | AGI Architecture Exploration | `30` |
| 21 | [`categories/21-git-code-review/`](./categories/21-git-code-review/) | **Git 与代码评审** | Git & Code Review | `30` |
| 22 | [`categories/22-ui-enhancements/`](./categories/22-ui-enhancements/) | **UI 增强** | UI Enhancements | `25` |
| 23 | [`categories/23-wsl-windows-interop/`](./categories/23-wsl-windows-interop/) | **WSL 与 Windows 互操作** | WSL & Windows Interop | `25` |

**Current Live Batch Total**: **`601` audited plugins across all `23/23` official categories** (with continuous scheduled community waves rolling out).

---

## Quick Start / 快速使用

```bash
git clone https://github.com/superai-fan/superai-community-plugins.git
cd superai-community-plugins/categories/01-security-permissions/<plugin-slug>
python -m src.<module_name> --list-tools
pytest -q
```

## Ecosystem Links & License / 生态链接与开源协议

- **Official Portal / 官网**: [https://superai.fan](https://superai.fan)
- **Plugin Registry / 总注册表**: [https://github.com/superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)
- **Desktop SDK / 插件开发套件**: [https://github.com/superai-fan/superai-desktop](https://github.com/superai-fan/superai-desktop)
- **License / 开源许可**: [MIT License](./LICENSE)
