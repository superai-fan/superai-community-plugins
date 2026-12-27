# 05. 会话与消息 / Sessions & Messaging

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/05-sessions-messaging/`).

- **Official Category ID**: `sessions-messaging`
- **Live Plugins in This Batch**: `26` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (26)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`action-sync-diff`](./action-sync-diff/) | 会议行动项追踪与差异对比器 / Action Sync Diff | `cloud_mcp` | `MIT` | 跨多次会议快照追踪行动项演变，按 ID 或相似度匹配延续任务，识别已完成、新增、逾期、停滞与改派项，计算完成速率并输出跟进简报。 |
| [`agenda-timer-coach`](./agenda-timer-coach/) | 议程节奏与发言教练 / Agenda Timer Coach | `cloud_mcp` | `MIT` | 对比会议议程计划与实际耗时，计算发言时长基尼系数，识别超时成因并评估复盘纪要质量与改进建议。 |
| [`changelog-from-chat`](./changelog-from-chat/) | 会话变更日志提取器 / Changelog From Chat | `cloud_mcp` | `MIT` | 从研发与客服会话中挖掘新功能、缺陷修复、破坏性变更、废弃通知及已知问题，输出置信度并去重，生成符合 Keep-a-Changelog 规 |
| [`chat-auto-compact`](./chat-auto-compact/) | 长对话自动压缩器 / Chat Auto Compact | `cloud_mcp` | `MIT` | 基于滑动窗口与抽取式要点评分的长对话压缩工具，在 token 预算内保留关键决策、待办事项与核心实体。 |
| [`chat-branch-rewind`](./chat-branch-rewind/) | 对话分支与安全回溯 / Chat Branch Rewind | `cloud_mcp` | `MIT` | 树状对话分支管理工具，支持 SHA-256 检查点快照、创建分支、分支差异对比以及自动保留备份的安全回溯。 |
| [`chat-decision-log`](./chat-decision-log/) | 会话决策记录与替代台账 / Chat Decision Log | `cloud_mcp` | `MIT` | 从双语会话记录中提取含理由、备选方案、决策人与日期的结构化决策记录，检测被推翻或替代的历史决议，查询生效结论并导出 Markdown 决 |
| [`chat-entity-track`](./chat-entity-track/) | 对话实体与属性追踪 / Chat Entity Track | `cloud_mcp` | `MIT` | 在多轮对话中维护实体状态账本，追踪人员、项目、版本与日期，支持别名消解、提及时间线构建与跨轮属性漂移告警。 |
| [`chat-export-studio`](./chat-export-studio/) | 会话多格式导出工坊 / Chat Export Studio | `local_bridge` | `MIT` | 安全离线会话导出工具，支持生成排版 Markdown、内置样式且全面转义的可打印 HTML 以及结构化 CSV 文件。 |
| [`chat-sentiment-arc`](./chat-sentiment-arc/) | 对话情绪曲线分析 / Chat Sentiment Arc | `cloud_mcp` | `MIT` | 按轮次分析双语对话的词典情绪与共情变化曲线，识别挫败低谷、情绪回升斜率、升级冲突轮次与收尾满意度得分。 |
| [`chat-summary-diff`](./chat-summary-diff/) | 对话滚动摘要审计 / Chat Summary Diff | `cloud_mcp` | `MIT` | 审计滚动摘要与完整对话原文之间的差异，检测遗漏决策与日期、数值漂移、无依据数字、极性翻转与压缩质量。 |
| [`clarify-q-planner`](./clarify-q-planner/) | 需求澄清追问规划器 / Clarifying Question Planner | `cloud_mcp` | `MIT` | 检测模糊需求或工单中缺失的范围、约束、指标、输出格式、截止时间、受众与边界条件，评估模糊度维度并输出按优先级排序的双语澄清问题清单。 |
| [`conv-eval-pairwise`](./conv-eval-pairwise/) | 对话回复成对评测器 / Conv Eval Pairwise | `cloud_mcp` | `MIT` | 对成对的助手回复进行指令遵循与格式一致性评分，检测冗长偏好、位置交换翻转现象并生成胜率汇总表。 |
| [`conv-read-level`](./conv-read-level/) | 双语会话可读性与认知负荷分析器 / Conversation Readability Level | `cloud_mcp` | `MIT` | 分析中英文会话的可读性与认知负荷，测量句长与分句长度、被动语态、黑话术语及缩写密度，估算阅读等级并给出通俗平实改写建议。 |
| [`copy-compliance`](./copy-compliance/) | 文案合规与无障碍审计 / Copy Compliance | `cloud_mcp` | `MIT` | 审计文档与营销文案的合规与无障碍质量，检测模糊链接文本、非包容性用语以及金融/医疗/AI/测试版缺少的免责声明。 |
| [`cross-chat-search`](./cross-chat-search/) | 跨会话全文检索引擎 / Cross Chat Search | `local_bridge` | `MIT` | 支持 BM25 相关性排序、角色/日期/标签过滤与上下文高亮片段的跨会话聊天记录检索引擎。 |
| [`customer-churn-qa`](./customer-churn-qa/) | 客户流失信号提取器 / Customer Churn QA | `cloud_mcp` | `MIT` | 从客服与客户沟通逐字稿中提取流失风险信号，识别竞品提及、预算削减、活跃度下降、关键推动者离职并输出挽留动作清单。 |
| [`debate-arg-mapper`](./debate-arg-mapper/) | 讨论论证图谱提取器 / Debate Argument Mapper | `cloud_mcp` | `MIT` | 从讨论记录中提取论点、支撑论据、反驳意见与隐含假设，识别常见逻辑谬误提示，评估正反方均衡度并生成客观的 Markdown 综合结论。 |
| [`decision-matrix-chat`](./decision-matrix-chat/) | 对话决策矩阵提取 / Decision Matrix Chat | `cloud_mcp` | `MIT` | 从团队讨论中提取备选方案、评估维度、优缺点与成员立场，计算加权得分、共识指数以及权重敏感性排名翻转。 |
| [`dialog-intent-route`](./dialog-intent-route/) | 多轮意图识别与路由 / Dialog Intent Route | `cloud_mcp` | `MIT` | 中英双语多轮对话意图与槽位识别器，输出置信度评分、上下文继承结果及标准化的 SuperAI 插件路由建议。 |
| [`dialog-state-track`](./dialog-state-track/) | 多轮对话状态追踪器 / Dialog State Tracker | `hybrid` | `MIT` | 跨多轮对话追踪意图、槽位取值、用户确认及中途修正覆盖，校验必填槽位与类型约束，生成澄清追问提示并输出完成态摘要。 |
| [`dialog-turn-budget`](./dialog-turn-budget/) | 对话轮次预算裁剪器 / Dialog Turn Budget | `hybrid` | `MIT` | 面向中英文混合对话的 Token 预算规划与裁剪插件，支持角色与工具开销估算、工具调用配对不变量校验、四种安全裁剪策略及压缩遥测统计。 |
| [`dialogue-branch-qa`](./dialogue-branch-qa/) | 对话流程分支图质检器 / Dialogue Branch QA | `cloud_mcp` | `MIT` | 校验机器人与 IVR 对话状态机流程图，检测不可达节点、死胡同、失效跳转目标、无限提示循环及缺失兜底分支，统计路径深度与覆盖率并模拟用户 |
| [`doc-qa-flashcards`](./doc-qa-flashcards/) | 对话转复习闪卡生成器 / Doc QA Flashcards | `cloud_mcp` | `MIT` | 将逐字稿与文档转为间隔复习闪卡组：自动提取问答对、生成完形填空卡片、抽取关键日期与数值并导出结构化卡组 JSON。 |
| [`email-reply-guard`](./email-reply-guard/) | 外发回复防错守卫 / Email Reply Guard | `cloud_mcp` | `MIT` | 外发邮件与消息发送前防错检查器，识别漏带附件提示、残留模板占位符、过激或高压语气、全员回复风险与长度超限。 |
| [`escalation-trig-kit`](./escalation-trig-kit/) | 会话升级触发与分诊器 / Escalation Trigger Kit | `cloud_mcp` | `MIT` | 从紧急度、情绪挫败、法务合规、流失风险与重复报障信号中评估会话升级触发分值，路由 P1-P4 优先级，批量排序队列并生成热交接摘要。 |
| [`exec-brief-gen`](./exec-brief-gen/) | 高管一页纸BLUF简报 / Exec Brief Gen | `cloud_mcp` | `MIT` | 将长讨论串提炼为结论前置（BLUF）的高管一页纸简报，包含关键指标、决策、求助项、风险、附录出处并严格执行字数上限。 |
