# 06. 记忆 / Memory

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/06-memory/`).

- **Official Category ID / 官方分类 ID**: `memory`
- **Live Plugins / 收录插件数**: `78` (6-Layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Official Registry / 总注册中心**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins / 本分类插件清单 (78)

| Plugin | Name / 名称 | Mode | License | Summary / 简介 |
| :--- | :--- | :--- | :--- | :--- |
| [`b-tree-page-sim`](./b-tree-page-sim/) | B+树与LSM存储模拟器 / B+-Tree vs LSM Storage Simulator | `local_bridge` | `MIT` | 纯 Python B+ 树与 LSM 树存储引擎模拟器，支持页分裂模拟、分层与分级合并、写/读/空间放大分析、参数扫描与基于负载特征的选 |
| [`bkt-mastery-sim`](./bkt-mastery-sim/) | 贝叶斯知识追踪器 / BKT Skill Mastery Estimator | `cloud_mcp` | `MIT` | 贝叶斯知识追踪（BKT）技能掌握度评估工具，支持作答序列后验更新、达标练习次数预测、网格搜索参数拟合、拟合优度评估与多技能练习看板。 |
| [`bloom-filter-lab`](./bloom-filter-lab/) | 布隆与计数布隆过滤器实验器 / Bloom Filter Lab | `local_bridge` | `MIT` | 纯 Python 布隆与计数布隆过滤器工具包，按目标误判率计算最优位数组长度 m 与哈希数 k，支持插入、删除、查询、实测误判率与容量余 |
| [`bloom-quotient`](./bloom-quotient/) | 商过滤器概率集合 / Quotient Filter Memory Set | `local_bridge` | `MIT` | 纯 Python 轻量商过滤器（Quotient Filter）概率集合工具，支持商/余数分槽、三元数据位管理、簇碎片统计、免重哈希有序 |
| [`bm25-hybrid-recall`](./bm25-hybrid-recall/) | BM25 混合记忆检索器 / BM25 Hybrid Recall | `local_bridge` | `MIT` | 纯 Python 混合记忆检索插件，支持中英文双语分词、BM25 与字符 n-gram 及标签加权的 RRF 融合排序、时间衰减、分数解 |
| [`bm25f-field-index`](./bm25f-field-index/) | BM25F多字段加权索引 / BM25F Multi-Field Search Index | `local_bridge` | `MIT` | 纯 Python 多字段 BM25F 加权记忆搜索引擎，支持中英文双语与二元分词、分字段长度归一化与饱和控制、词项级得分拆解、字段权重调 |
| [`chunk-overlap-lab`](./chunk-overlap-lab/) | RAG 文档分块重叠实验器 / Chunk Overlap Lab | `cloud_mcp` | `MIT` | RAG 文档分块与重叠优化插件，提供定长词元、句子边界、Markdown 标题感知与递归分隔四种分块策略，并对比块大小分布、标题保留率、 |
| [`citation-graph-qa`](./citation-graph-qa/) | 知识引用图谱分析器 / Citation Graph QA | `cloud_mcp` | `MIT` | 笔记与知识引用图谱分析插件，支持计算 PageRank、HITS-lite 枢纽与权威得分、共引相似度配对、循环引用环路检测以及核心基石 |
| [`concept-map-bridge`](./concept-map-bridge/) | 跨文档概念桥接分析器 / Concept Map Bridge | `cloud_mcp` | `MIT` | 跨文档共享概念连接与桥接词分析插件，构建文档-概念二部矩阵，识别连接不同主题簇的桥接概念，统计主题覆盖率并推荐最短阅读路径。 |
| [`concept-prereq-dag`](./concept-prereq-dag/) | 知识前置依赖规划器 / Concept Prerequisite DAG Planner | `cloud_mcp` | `MIT` | 学习与记忆知识前置依赖 DAG 规划工具，支持最小拓扑学习路径计算、可学与阻塞概念识别、根因知识缺口诊断、按工时排期与课程环路审计。 |
| [`context-anchor-idx`](./context-anchor-idx/) | 长文档锚点跳转索引器 / Context Anchor Idx | `cloud_mcp` | `MIT` | 长文档地标、章节与实体锚点索引插件，构建紧凑跳转表骨架以支持选择性阅读，估算相对全文读取的 token 节省率并支持按锚点精准取段。 |
| [`context-pin-vault`](./context-pin-vault/) | 置顶上下文保险库 / Context Pin Vault | `local_bridge` | `MIT` | 支持全局与项目作用域的置顶事实保险库，提供优先级排序与 Token 预算上下文打包。 |
| [`cuckoo-filter-lab`](./cuckoo-filter-lab/) | 布谷鸟过滤器实验室 / Cuckoo Filter Simulator Lab | `local_bridge` | `MIT` | 纯 Python 布谷鸟过滤器概率集合模拟器，支持指纹插入、查询与删除、踢出重定位统计、负载因子压测、容量规划及与布隆过滤器的误判率对比 |
| [`dedupe-simhash-lab`](./dedupe-simhash-lab/) | SimHash 与 MinHash 近重复去重器 / Dedupe SimHash Lab | `local_bridge` | `MIT` | 纯 Python SimHash 与 MinHash/LSH 近重复记忆检测器，支持中英文 n-gram 切分、64 位指纹与汉明距离、 |
| [`entity-alias-vault`](./entity-alias-vault/) | 实体规范化与别名解析库 / Entity Alias Vault | `local_bridge` | `MIT` | 实体规范化与别名解析插件，支持 Jaro-Winkler、Levenshtein 与词元 Jaccard 模糊聚类、确定性规范 ID 分 |
| [`episodic-gap-find`](./episodic-gap-find/) | 情景记忆缺口与冗余分析器 / Episodic Gap Find | `local_bridge` | `MIT` | 情景记忆时间线覆盖与冗余分析插件，检测静默时间缺口、突发重复簇、缺失上下文要素（谁/何事/何地/结果）及标签漂移，并推荐记忆整合窗口。 |
| [`episodic-timeline`](./episodic-timeline/) | 情景记忆时间线 / Episodic Timeline Journal | `local_bridge` | `MIT` | 按时间顺序记录的情景记忆日志工具，支持时间范围检索与每日/每周摘要汇总。 |
| [`fact-conflict-merge`](./fact-conflict-merge/) | 记忆事实冲突消解器 / Fact Conflict Merge | `hybrid` | `MIT` | 记忆事实冲突检测与消解插件，支持 SPO 三元组归一化、别名去重、直接值冲突、时间覆盖与互斥谓词检测，提供多种合并策略并输出规范化事实与 |
| [`fact-expiry-audit`](./fact-expiry-audit/) | 易变记忆事实保鲜度审计器 / Fact Expiry Audit | `local_bridge` | `MIT` | 易变记忆事实保鲜度与 TTL 审计插件，将事实分为临时、版本化、策略与稳定四类，识别过期与临期记录，生成续期复核队列并计算整体保鲜度得分 |
| [`fenwick-2d-grid`](./fenwick-2d-grid/) | 二维树状数组前缀网格 / 2D Fenwick Prefix Grid | `local_bridge` | `MIT` | 纯 Python 二维树状数组（Fenwick/BIT）与坐标压缩稀疏前缀和矩阵，支持单点更新、对数级子矩形求和与密度查询、热点窗口挖掘 |
| [`flashcard-leech-qa`](./flashcard-leech-qa/) | 闪卡顽固词检测器 / Flashcard Leech Detector | `local_bridge` | `MIT` | 间隔重复顽固卡片（Leech）检测与牌组质检工具，支持识别反复遗忘卡片、聚簇薄弱主题、发现易混淆干扰卡对，并生成拆分、对比提示与助记修复 |
| [`graph-community-iq`](./graph-community-iq/) | 知识图谱社区发现分析器 / Graph Community IQ | `cloud_mcp` | `MIT` | 纯 Python 知识图谱社区发现工具包，采用确定性标签传播与模块度评分将实体划分为高内聚簇，识别跨社区桥接边并输出集群结构摘要。 |
| [`graph-path-recall`](./graph-path-recall/) | 知识图谱路径联想召回器 / Graph Path Recall | `local_bridge` | `MIT` | 轻量级知识图谱遍历与联想召回引擎，支持无权/加权最短路径查询、个性化 PageRank 扩散激活召回、k 跳邻域子图提取以及枢纽与桥接节 |
| [`hll-theta-sketch`](./hll-theta-sketch/) | Theta草图基数估计器 / Theta Sketch Cardinality Engine | `local_bridge` | `MIT` | 纯 Python Theta Sketch 基数估计引擎，支持精确到采样模式自动切换、草图级并集/交集/差集运算、Jaccard 相似度 |
| [`hnsw-lite-index`](./hnsw-lite-index/) | 轻量分层近似近邻索引器 / HNSW Lite Index | `local_bridge` | `MIT` | 纯 Python 轻量分层邻近图近似近邻索引器 (HNSW/NSW-lite)，支持余弦与 L2 向量建图检索、度数 M 与搜索宽度 e |
| [`hypergraph-mem`](./hypergraph-mem/) | 超图多元关系记忆库 / Hypergraph N-Ary Memory Store | `cloud_mcp` | `MIT` | 纯 Python 超图多元关系记忆库，支持多实体事件超边建模、星形与团展开图转换、共现关联检索、度分布与基数统计以及最短超路径查询。 |
| [`hyperloglog-sketch`](./hyperloglog-sketch/) | HyperLogLog 与 Count-Min 概率草图器 / HyperLogLog Sketch | `local_bridge` | `MIT` | 纯 Python 概率草图工具包，实现 HyperLogLog 基数估计与 Count-Min Sketch 热点频次统计，支持草图合并 |
| [`inverted-idx-lab`](./inverted-idx-lab/) | 布尔短语与邻近倒排索引器 / Inverted Idx Lab | `local_bridge` | `MIT` | 纯 Python 位置倒排索引实验室，支持布尔 (AND/OR/NOT)、精确短语与邻近度查询，提供倒排表差值编码统计及可解释的命中位置 |
| [`kd-tree-spatial`](./kd-tree-spatial/) | KD树高维近邻索引 / KD-Tree Spatial Embedding Index | `local_bridge` | `MIT` | 纯 Python N 维 KD 树空间与向量索引，支持循环轴或最大方差轴平衡建树、精确 k 近邻与半径查询、树平衡度审计及与暴力扫描的召 |
| [`kg-centrality-hub`](./kg-centrality-hub/) | 知识图谱中心性套件 / KG Centrality & k-Core Suite | `cloud_mcp` | `MIT` | 纯 Python 知识图谱中心性分析套件，实现 Brandes 介数中心性、接近中心性、特征向量与 Katz 中心性、k-核分解以及综合 |
| [`kg-cycle-breaker`](./kg-cycle-breaker/) | 知识图谱环路破除器 / KG Cycle Breaker | `cloud_mcp` | `MIT` | 知识图谱层级环路检测与 DAG 恢复工具，支持识别 is_a、part_of 等关系中的有向环、计算最小代价反馈弧割集、验证拓扑排序并生 |
| [`kg-infer-rules`](./kg-infer-rules/) | 知识图谱规则推理机 / KG Datalog Inference Engine | `cloud_mcp` | `MIT` | 纯 Python Datalog-lite 前向链知识图谱规则推理引擎，支持传递、对称、逆关系、子类及自定义规则不动点推导，并提供完整溯 |
| [`kg-link-predict`](./kg-link-predict/) | 知识图谱缺失链路预测器 / KG Link Predict | `cloud_mcp` | `MIT` | 纯 Python 知识图谱链路预测工具包，支持共同邻居、Adamic-Adar、Jaccard、优先连接与资源分配五种指标对缺失边打分并 |
| [`kg-path-explainer`](./kg-path-explainer/) | 知识图谱路径解释器 / KG Path Rationale Explainer | `cloud_mcp` | `MIT` | 多跳知识图谱推理路径解释器，将 (s,p,o) 三元组链路转化为清晰的中英双语自然语言解释，支持最弱环节、乘积与几何平均置信度传播及证据 |
| [`kg-schema-migrator`](./kg-schema-migrator/) | 知识图谱本体迁移规划器 / KG Schema Migrator | `local_bridge` | `MIT` | 知识图谱本体迁移规划插件，支持在 (s, p, o) 三元组上执行重命名、拆分、合并、删除与默认值回填变换，校验引用约束并自动生成逆向回 |
| [`kg-shacl-lite`](./kg-shacl-lite/) | SHACL轻量图约束校验器 / SHACL-Lite KG Shape Validator | `cloud_mcp` | `MIT` | 纯 Python SHACL-lite 知识图谱形状约束校验器，支持 minCount/maxCount、数据类型、类别、正则、枚举、长 |
| [`kg-sparql-lite`](./kg-sparql-lite/) | SPARQL轻量图查询引擎 / SPARQL-Lite KG Query Engine | `cloud_mcp` | `MIT` | 纯 Python SPARQL-lite 知识图谱三元组查询引擎，支持 SELECT/DISTINCT、WHERE 多模式连接、OPTI |
| [`kg-triple-audit`](./kg-triple-audit/) | 知识图谱三元组质量审计器 / KG Triple Audit | `local_bridge` | `MIT` | 知识图谱 (s, p, o) 三元组质量与本体一致性审计插件，校验基数约束、定义域/值域类型、缺失逆关系、对称与传递违规、悬空实体与孤立 |
| [`kv-ttl-evict-sim`](./kv-ttl-evict-sim/) | 记忆缓存淘汰策略模拟器 / KV TTL Evict Sim | `local_bridge` | `MIT` | 记忆与缓存淘汰策略模拟器，支持 LRU、LFU、FIFO、TTL 与 ARC-lite 访问轨迹回放，对比命中率、字节命中率、驱逐抖动与 |
| [`lru-2q-cache-sim`](./lru-2q-cache-sim/) | 多策略缓存淘汰模拟器 / LRU/2Q/TinyLFU Cache Simulator | `local_bridge` | `MIT` | 感知准入的缓存淘汰模拟器，在真实或混合 Zipf+顺序扫描轨迹上对比 LRU、FIFO、2Q 与 TinyLFU-lite 的命中率曲线 |
| [`lsh-cosine-index`](./lsh-cosine-index/) | 超平面LSH余弦检索索引 / Random-Hyperplane LSH Index | `local_bridge` | `MIT` | 纯 Python 随机超平面局部敏感哈希（LSH）近似余弦近邻索引，支持基于投影边界的多探测扩展、相对暴力检索的召回率评测、参数调优与哈 |
| [`lsm-bloom-tuner`](./lsm-bloom-tuner/) | LSM布隆与缓存调优器 / LSM Bloom & Cache Tuner | `local_bridge` | `MIT` | LSM 树布隆过滤器位数分配、块缓存与合并放大比解析调优器，支持 Monkey 非均匀位分配、读写放大与内存帕累托前沿扫描及策略对比。 |
| [`mem-quota-planner`](./mem-quota-planner/) | 分层记忆容量与压缩规划器 / Mem Quota Planner | `local_bridge` | `MIT` | 分层记忆存储容量与压缩规划插件，建模热/温/冷三级留存层、zlib 压缩率测量、驱逐阈值、按月增长预测曲线及存储成本与召回率权衡分析。 |
| [`memory-audit-trail`](./memory-audit-trail/) | 记忆变更防篡改审计账本 / Memory Audit Trail | `local_bridge` | `MIT` | 追加式记忆变更审计账本插件，记录增删改与置顶事件及操作者/原因与 SHA-256 哈希链，支持篡改检测、异常抖动突发识别与任意时刻状态重 |
| [`memory-compactor`](./memory-compactor/) | 记忆账本无损压缩整合器 / Memory Compactor | `hybrid` | `MIT` | 对话与记忆账本压缩整合插件，支持合并覆盖更新、折叠近重复条目、保护置顶锚点、严控 token 预算，并校验关键事实的无损保留率。 |
| [`memory-decay-prune`](./memory-decay-prune/) | 记忆衰减修剪规划器 / Memory Decay Prune | `local_bridge` | `MIT` | 记忆生命周期与遗忘曲线修剪规划插件，综合艾宾浩斯指数衰减、访问频次、置顶与重要性评分，模拟存储预算下的保留演化并生成保留、合并、归档或清 |
| [`memory-graph-diff`](./memory-graph-diff/) | 知识图谱快照差异对比器 / Memory Graph Diff | `local_bridge` | `MIT` | 知识图谱快照差异对比插件，比较前后两版节点、边与标签，识别新增、删除、重命名实体、簇合并与拆分、新引入孤立节点并生成有序迁移补丁操作。 |
| [`memory-merge-3way`](./memory-merge-3way/) | 三路记忆结构化合并器 / Memory Merge 3-Way | `local_bridge` | `MIT` | 结构化三路记忆对象合并插件，对 base、ours 与 theirs 执行字段级冲突检测、列表集合去重合并、可配冲突消解策略，并输出完整 |
| [`memory-persona-map`](./memory-persona-map/) | 用户画像与偏好属性消解器 / Memory Persona Map | `hybrid` | `MIT` | 用户偏好与画像属性消解插件，融合显式与推断特征并施加置信度衰减，检测矛盾偏好、遵守置顶覆盖并生成紧凑的画像上下文摘要块。 |
| [`memory-pin-policy`](./memory-pin-policy/) | 置顶记忆治理评估器 / Memory Pin Governance Policy | `local_bridge` | `MIT` | 置顶记忆治理与预算评估工具，支持数量、Token 与受保护上下文占比约束检查，检测过期与被取代置顶项，排序取消置顶候选并生成合规置顶集合 |
| [`memory-privacy-acl`](./memory-privacy-acl/) | 记忆隐私与权限审计器 / Memory Privacy ACL Auditor | `local_bridge` | `MIT` | 多租户与多智能体记忆访问控制及被遗忘权审计工具，支持命名空间与标签谓词校验、跨租户泄露检测、策略覆盖分析与级联删除清单规划。 |
| [`memory-shard-router`](./memory-shard-router/) | 多租户记忆分片路由器 / Memory Shard Router | `hybrid` | `MIT` | 多租户与命名空间记忆分片路由规划插件，支持一致性哈希环路由、虚拟节点调优、负载偏斜度指标、重平衡迁移计划与命名空间隔离检查。 |
| [`memory-sync-pack`](./memory-sync-pack/) | 跨设备记忆同步包 / Memory Sync Pack | `local_bridge` | `MIT` | 跨设备记忆同步包导出与导入工具，内置 SHA-256 完整性校验清单与确定性三方合并算法。 |
| [`minhash-lsh-band`](./minhash-lsh-band/) | MinHash分带LSH调优器 / MinHash LSH Banding Optimizer | `cloud_mcp` | `MIT` | 纯 Python MinHash LSH 分带（b×r S 曲线）调优工具，支持碰撞概率曲线计算、假阳/假阴性阈值寻优、通用哈希签名生成 |
| [`note-link-resolver`](./note-link-resolver/) | Markdown 双向链接解析器 / Note Link Resolver | `local_bridge` | `MIT` | Markdown 双链与反向链接索引插件，提取笔记外链、锚点与标签，计算反向链接，检测断链、孤立笔记与重名歧义，推荐自动补链并输出知识图 |
| [`project-kg-builder`](./project-kg-builder/) | 项目知识图谱构建器 / Project Knowledge Graph Builder | `local_bridge` | `MIT` | 基于 SQLite/JSON 的实体关系知识图谱存储工具，支持三元组写入、BFS 多跳查询与 Mermaid 流程图导出。 |
| [`quadtree-spatial`](./quadtree-spatial/) | 四叉树空间记忆索引 / Quadtree Spatial Memory Index | `local_bridge` | `MIT` | 纯 Python 二维四叉树空间记忆索引，支持点与包围盒插入、剪枝矩形/圆形范围查询、优先队列 k 近邻检索、分裂深度遥测与高密度区域聚 |
| [`r-tree-spatial`](./r-tree-spatial/) | R树空间包围盒索引 / R-Tree Spatial BBox Index | `local_bridge` | `MIT` | 纯 Python 二维 R 树空间包围盒记忆索引，实现 Guttman 二次分裂算法、相交范围查询、优先队列最近包围盒检索、MBR 重叠 |
| [`radix-trie-mem`](./radix-trie-mem/) | 基数树压缩记忆库 / Radix Trie Memory Store | `local_bridge` | `MIT` | 纯 Python 压缩基数树（Radix/Patricia Trie）键值记忆存储，支持插入、查找、删除、前缀扫描、最长前缀匹配、通配分 |
| [`rag-eval-metrics`](./rag-eval-metrics/) | RAG 检索与忠实度评估套件 / RAG Eval Metrics | `cloud_mcp` | `MIT` | 纯 Python RAG 检索与忠实度评估套件，支持计算 Precision@K、Recall@K、MRR、NDCG@K、HitRate |
| [`reservoir-sample`](./reservoir-sample/) | 流式蓄水池与分层采样器 / Reservoir Sample | `local_bridge` | `MIT` | 纯 Python 流式蓄水池采样（Algorithm R 与加权 A-Res）、分层抽样与近似频次摘要工具，支持确定性种子与 KS-li |
| [`roaring-bitset-sim`](./roaring-bitset-sim/) | Roaring压缩位图引擎 / Roaring Compressed Bitmap Engine | `local_bridge` | `MIT` | 纯 Python 仿 Roaring 压缩位图引擎，支持 array/bitmap/run 三种容器自动选择、AND/OR/XOR/AN |
| [`rope-pos-budget`](./rope-pos-budget/) | 位置衰减与重排规划器 / RoPE Position Budget Planner | `cloud_mcp` | `MIT` | 面向长上下文的距离感知位置预算与分块重排规划工具，模拟 RoPE 与 U 型注意力衰减曲线，将高显著度片段锚定至首尾高权重区域并审计中间 |
| [`rope-text-buffer`](./rope-text-buffer/) | 绳索树长文本缓冲区 / Rope Balanced Text Buffer | `local_bridge` | `MIT` | 纯 Python 绳索树（Rope）平衡长文本缓冲区，支持对数级插入、删除、替换、分裂、拼接、切片提取、撤销快照与树平衡度遥测分析。 |
| [`segment-tree-rng`](./segment-tree-rng/) | 线段树区间查询引擎 / Segment Tree Range Engine | `local_bridge` | `MIT` | 纯 Python 线段树与树状数组（Fenwick/BIT）区间查询引擎，支持单点与懒标记区间更新、求和/最值/最大公约数查询、对数级前 |
| [`skip-list-mem`](./skip-list-mem/) | 跳表有序记忆存储 / Skip List Ordered Memory Store | `local_bridge` | `MIT` | 纯 Python 概率跳表有序键值记忆存储，支持可复现随机种子下的插入、查找、删除、区间扫描、前驱后继查询、层级分布统计与比较次数基准。 |
| [`spaced-review-deck`](./spaced-review-deck/) | 间隔重复记忆调度器 / Spaced Review Deck | `local_bridge` | `MIT` | 基于 SM-2 与类 FSRS 模型的间隔重复记忆调度插件，计算复习间隔、简易度、稳定性与可提取度，支持每日预算队列、N 天复习负载预测 |
| [`splay-tree-mem`](./splay-tree-mem/) | 伸展树自适应记忆索引 / Splay Tree Self-Adjusting Index | `local_bridge` | `MIT` | 纯 Python 自适应伸展树（Splay Tree）记忆索引，实现 zig/zig-zig/zig-zag 旋转、分裂与连接、闭区间查 |
| [`sqlite-vec-memory`](./sqlite-vec-memory/) | SQLite 向量混合记忆库 / SQLite Vector Memory | `local_bridge` | `MIT` | 基于本地 SQLite 与 TF-IDF 余弦相似度的混合长期记忆库，支持 RRF 融合排序、标签过滤与 TTL 过期清理。 |
| [`suffix-array-idx`](./suffix-array-idx/) | 后缀数组子串索引器 / Suffix Array Substring Index | `local_bridge` | `MIT` | 纯 Python 后缀数组与 Kasai LCP 数组子串索引工具，支持多文档精确短语检索、最长重复子串挖掘、不同子串统计与上下文片段提 |
| [`summary-tree-index`](./summary-tree-index/) | 分层摘要树记忆索引器 / Summary Tree Index | `cloud_mcp` | `MIT` | 类 RAPTOR 分层摘要树记忆索引器，将长文本组织为叶节点与多层抽取式摘要及关键词聚合，支持严格 token 预算下的自顶向下由粗到细 |
| [`taxonomy-tree-sync`](./taxonomy-tree-sync/) | 记忆标签层级树管理器 / Taxonomy Tree Sync | `local_bridge` | `MIT` | 层级标签与记忆分类树管理插件，支持环路、孤立节点、深度越界与重名校验，提供最近公共祖先 (LCA)、子树聚合统计、合并与重挂操作及缩进/ |
| [`temporal-fact-log`](./temporal-fact-log/) | 双时态事实账本 / Temporal Fact Log | `local_bridge` | `MIT` | 双时态事实账本插件，管理事实的有效期区间与记录时间，支持任意时间点 as_of 查询、区间重叠与断档检测、实体时间线回溯及跨日期知识快照 |
| [`treap-order-mem`](./treap-order-mem/) | 随机树堆有序统计库 / Randomized Treap Order Store | `local_bridge` | `MIT` | 纯 Python 随机树堆（Treap）有序记忆结构，支持固定种子可复现增删、按枢轴分裂与合并、第 k 小顺序统计、排名查询以及基于子树 |
| [`trie-fst-compact`](./trie-fst-compact/) | DAWG最小化词典压缩器 / DAWG / FST Compact Dictionary | `local_bridge` | `MIT` | 纯 Python 最小化 DAWG/FST 轻量压缩词典，基于 Daciuk 算法实现前缀与后缀共享，支持精确查词、前缀枚举、自动机编辑 |
| [`union-find-cluster`](./union-find-cluster/) | 并查集等价链接器 / Union-Find Equivalence Linker | `local_bridge` | `MIT` | 纯 Python 加权按秩并查集（DSU）等价实体链接器，支持路径压缩、快照回滚、连通分量统计、巨型簇过度合并预警以及最短合并解释链输出 |
| [`user-pref-profiler`](./user-pref-profiler/) | 用户偏好画像器 / User Preference Profiler | `cloud_mcp` | `MIT` | 用户偏好信号提取、冲突消解、时间衰减评分与结构化用户画像合成工具。 |
| [`vector-quant-lab`](./vector-quant-lab/) | 向量相似度与量化基准器 / Vector Quant Lab | `cloud_mcp` | `MIT` | 纯 Python 向量相似度与量化基准工具，支持余弦、点积与 L2 Top-K 检索、int8 标量量化与 1-bit 符号二值量化，并 |
