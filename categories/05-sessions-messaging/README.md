# 05. 会话与消息 / Sessions & Messaging

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/05-sessions-messaging/`).

- **Official Category ID**: `sessions-messaging`
- **Live Plugins in This Category**: `53` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (53)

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
| [`faq-drift-watch`](./faq-drift-watch/) | FAQ知识漂移监测 / FAQ Drift Watch | `cloud_mcp` | `MIT` | 监测真实用户提问与现有 FAQ 知识库的漂移情况，识别新增未覆盖意图、过时术语、匹配度下滑并生成词条更新建议。 |
| [`faq-pair-extractor`](./faq-pair-extractor/) | 会话问答对提取器 / FAQ Pair Extractor | `cloud_mcp` | `MIT` | 从客服或团队对话中提取高质量问答对，自动剥离寒暄填充语、评估独立可读性得分、合并重复 FAQ，并导出 Markdown 或 JSON 知 |
| [`feedback-cluster-ai`](./feedback-cluster-ai/) | 用户反馈聚类分诊器 / Feedback Cluster AI | `cloud_mcp` | `MIT` | 离线对用户反馈与工单进行去重、TF-IDF 主题聚类、严重度与情感极性分类，识别上升趋势痛点并输出优先级分诊简报。 |
| [`feedback-nps-calc`](./feedback-nps-calc/) | NPS/CSAT 满意度分析器 / Feedback NPS Calculator | `cloud_mcp` | `MIT` | 分析 NPS、CSAT 与 CES 调查评分及原始反馈文本，计算指标分布、置信误差幅度、驱动主题聚类，并对比推荐者与贬损者的关键差异洞察 |
| [`feedback-triag-qa`](./feedback-triag-qa/) | 缺陷反馈完备度评分 / Feedback Triage QA | `cloud_mcp` | `MIT` | 评估缺陷反馈与客服工单的分诊完备度，校验复现步骤、预期与实际结果、版本环境信息、严重级别匹配度并生成追问草稿。 |
| [`glossary-extract`](./glossary-extract/) | 双语领域术语提取器 / Glossary Extract | `cloud_mcp` | `MIT` | 从多文档对话与逐字稿中提取中英文领域术语与缩略词，融合 PMI、C-value 与 TF-IDF 打分，配对候选释义并输出术语表草案。 |
| [`glossary-term-sync`](./glossary-term-sync/) | 术语表一致性检查器 / Glossary Term Sync | `cloud_mcp` | `MIT` | 从会话与文档中提取缩写和核心术语，识别大小写、连接符及双语别名变体，检测术语使用不一致项，推荐规范映射并导出术语表。 |
| [`handoff-brief-gen`](./handoff-brief-gen/) | 会话交接简报生成器 / Handoff Brief Generator | `cloud_mcp` | `MIT` | 将双语会话记录提炼为结构化交接与升级简报，覆盖目标、已定决策、当前状态、约束条件、待确认问题、下一步行动与风险项，并提供完整度评分与差异 |
| [`interview-guide`](./interview-guide/) | 结构化面试提纲规划 / Interview Guide | `cloud_mcp` | `MIT` | 规划结构化胜任力面试提纲：合理分配各环节时间预算、校验能力维度与评分标准覆盖度，并筛查带有偏见或违规风险的提问。 |
| [`interview-score-qa`](./interview-score-qa/) | 访谈与面试评分质检器 / Interview Score QA | `cloud_mcp` | `MIT` | 对结构化候选人或用户访谈进行质检评分，将原话证据映射到胜任力维度，检测诱导性、复合型或带偏见的提问，计算评委校准方差并输出质检报告。 |
| [`legal-clause-flag`](./legal-clause-flag/) | 合同条款风险提示器 / Legal Clause Flag | `cloud_mcp` | `MIT` | 面向合同与服务条款讨论的辅助提示工具（非法律意见）：识别自动续约、赔偿责任、责任上限、知识产权、仲裁与 SLA 提示并生成核查清单。 |
| [`meeting-agenda-gen`](./meeting-agenda-gen/) | 会议议程与超时模拟器 / Meeting Agenda Generator | `cloud_mcp` | `MIT` | 生成带时间盒排期的会议议程，校验负责人、目标与预读材料约束，按优先级重平衡超时议题，模拟超时风险并导出含纪要占位的 Markdown 议 |
| [`meeting-agenda-opt`](./meeting-agenda-opt/) | 周期会议合并优化器 / Meeting Agenda Opt | `cloud_mcp` | `MIT` | 分析周期性会议系列的议题与参会人重叠度，评估日程碎片化指标，识别适合转异步的例会并测算合并节省的参会工时。 |
| [`meeting-cost-calc`](./meeting-cost-calc/) | 会议成本与异步ROI计算器 / Meeting Cost Calculator | `cloud_mcp` | `MIT` | 按综合或分档时薪核算会议人力成本与准备开销，折算周期性会议年度消耗，评估决策密度与 ROI，并给出异步协作替代建议与节省估算。 |
| [`meeting-notes-lint`](./meeting-notes-lint/) | 会议纪要规范检查器 / Meeting Notes Linter | `cloud_mcp` | `MIT` | 校验 Markdown 会议纪要的日期、参会人、背景、决策、行动项负责人与截止日期及待议清单规范，评估完整度、排查残留占位符并自动补全缺 |
| [`meeting-rhythm-qa`](./meeting-rhythm-qa/) | 团队会议负荷体检 / Meeting Rhythm QA | `cloud_mcp` | `MIT` | 体检团队日历与会议负荷健康度，计算创造者最长连续专注块、碎片化时间比例、分角色会议密度、背靠背连轴转风险与调优建议。 |
| [`message-dedup-merge`](./message-dedup-merge/) | 多渠道消息去重合并 / Message Dedup Merge | `cloud_mcp` | `MIT` | 多渠道消息线程归一化、精确哈希与 64 位 SimHash 近似去重及带来源追踪的时间线合并工具。 |
| [`negotiation-batna`](./negotiation-batna/) | 谈判让步与筹码追踪器 / Negotiation BATNA Tracker | `cloud_mcp` | `MIT` | 追踪谈判会话中的立场、报价、交换条件与让步动作，计算让步差额与可能达成协议区间（ZOPA），标记单边让步并汇总未决条款。 |
| [`okr-checkin-miner`](./okr-checkin-miner/) | OKR周报进展提取器 / OKR Check-in Miner | `cloud_mcp` | `MIT` | 从团队周报与对话更新中提取 OKR 信心指数（0-1）、关键结果进度增量、阻塞项与求助事项，并汇总红黄绿健康度报告。 |
| [`onboarding-faq-sim`](./onboarding-faq-sim/) | FAQ 知识库覆盖率模拟器 / Onboarding FAQ Simulator | `cloud_mcp` | `MIT` | 使用双语 BM25 评分模拟 FAQ 知识库对样本提问的覆盖情况，统计命中/部分命中/未命中比例，聚类未覆盖盲区并排序建议新增的词条主题 |
| [`persona-voice-lint`](./persona-voice-lint/) | 人设与品牌语气一致性检查器 / Persona Voice Linter | `cloud_mcp` | `MIT` | 对照人设与品牌语气规范审核助手回复，校验正式度区间、禁用词规则、标点习惯、长度边界以及多轮回复的双语语体一致性。 |
| [`pii-safe-transcript`](./pii-safe-transcript/) | 会话隐私脱敏器 / PII-Safe Transcript | `local_bridge` | `MIT` | 对会话记录进行本地一致性脱敏与角色假名化，自动替换说话人、邮箱、URL、电话、令牌、IP 与证件编号，保留指代关系并生成仅存内存的可逆映 |
| [`policy-qa-matcher`](./policy-qa-matcher/) | 制度问答与版本匹配器 / Policy QA Matcher | `cloud_mcp` | `MIT` | 基于生效日期过滤与版本优先级匹配内部制度条款，高亮例外条款并生成严格带引用锁定的答复草稿。 |
| [`postmortem-miner`](./postmortem-miner/) | 事故复盘语料分析器 / Postmortem Miner | `cloud_mcp` | `MIT` | 分析多起事故复盘语料库，自动标记高频根因标签、识别反复故障的服务组合、追踪 MTTR 恢复时长趋势并对系统性风险排序。 |
| [`prd-comment-miner`](./prd-comment-miner/) | PRD评审评论汇总器 / PRD Comment Miner | `cloud_mcp` | `MIT` | 汇总 PRD 与设计评审评论，区分已解决、待处理与阻塞项，按章节聚合反馈、识别陈旧未决讨论并评估发布就绪度。 |
| [`press-copy-lint`](./press-copy-lint/) | 发布通稿清晰度审计 / Press Copy Lint | `cloud_mcp` | `MIT` | 审计版本发布公告与公关通稿的清晰度与可信度，检测空洞热词密度、无依据最高级用语、被动语态及缺少佐证的数字声明。 |
| [`superai-timeline-rewind`](./superai-timeline-rewind/) | SuperAI 会话时间线回溯引擎 / SuperAI Timeline Rewind | `local_bridge` | `MIT` | 净室多分支对话时间线与检查点回溯引擎，支持不可变轮次摘要、工作区文件哈希比对与安全分支回滚规划。 |
