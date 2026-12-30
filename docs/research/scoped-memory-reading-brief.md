# G3-011 场景化记忆读取与个性化话术 · 启动门简报

> 状态：**待人工批准启动**（orchestrator 只备料，不写实现代码）。日期：2026-12-26。
> 前置：010「长期记忆候选与确认机制」在 PR #5（owner 已评「可合并」，加固已 push，待 CI/复核）；本简报以 010 合入 main 为前提。

## 一句话目标
让已经确认的长期记忆**按场景被用到**——推荐、行程、对话话术各自只读与该场景相关的字段，不把所有记忆一股脑塞给模型；个性化调整先经离线评估，不让模型私自改写记忆事实。

## 边界（沿用 G3 规划与 010 的已知局限）
- **读，不写**：对话 `/api/chat`、`agent_runtime`、推荐、行程可读取本人已确认记忆；**不自动新增/修改/删除** `long_term_memories` 或 `memory_candidates`，也不回写 `sessions.profile`。候选与确认仍只由 `/api/memories*` 负责。
- **按场景挑字段**：例如「推荐」按目的地/兴趣/避免项挑；「行程节奏」按 pace/companions 挑；「话术」按语气偏好挑。拒绝全量注入，给出可解释的「本场景用了哪些字段」元数据。
- **用户可控**：提供开关/关闭读取的明确入口（或至少服务端可配置），并能查到「哪条回复参考了哪条记忆」；不把 `evidence` 原话片段喂给模型或写进日志。
- **离线可验**：默认测试零真实网络/模型/密钥；用假记忆行 + 假场景构造离线用例，断言「该读的读到、不该读的不读、字段来源可追溯、events/profile/日志零污染」。

## 建议拆包（写域互斥，待批后执行）
1. **W1 只读场景读取服务**：新增 `app/services/scoped_memory.py`（场景 → 字段白名单 → 本人记忆查询 → 可解释元信息）+ `tests/test_scoped_memory.py`。不动 010 表结构。
2. **W2 接入点（按场景分别接）**：`app/services/recommend.py`、`app/services/itinerary_flow.py`、`app/services/conversation/prompts.py`（或 `orchestrator.py`）各只读调用 W1；配套测试断言「不改既有响应键集合、OpenAPI baseline 不变、零写库」。
3. **W3 离线评估**：构造 persona/场景矩阵，对比「无记忆」与「按场景读记忆」的确定性指标（命中相关偏好率、无关字段注入率、敏感拦截率），落 `specs/011-*/validation-evidence.md`。
4. **R1 合并 reviewer**：只读审 W1–W3 接缝与隐私边界。

## 风险与待人工拍板
- 是否允许在首版就接入 `/api/chat` 话术，还是先只做推荐/行程两处？（G3 规划建议「个性化调整先经离线评估」，故首版建议**不动 `/api/chat` 主流程**。）
- 用户关闭读取的入口放在 `web/me.html` 现有长期记忆面板，还是仅服务端配置？前者需与已合并的 010 面板协同，写域会扩到 `web/src/memory-panel.*`。
- 是否需要新增接口/字段？若需要，OpenAPI baseline 走 additive 更新并单独评审。

## 后续阶段：授权透传给文旅局机构智能体（用户已确认方向）
- **目标**：在 011 的场景化读取之上，把本人已确认的少量结构化偏好，经用户明确授权后透传给文旅局外站智能体；**不开放机构智能体直连平台记忆库，也不新增 MCP 拉取接口**。
- **承载方式**：不改通用协议本身。PR #6 的 `GenericProtocol.build_payload` 已发送 `{"question", "region", "context"}`，平台侧在路由到机构智能体前把白名单字段写入 `context.long_term_memory`；Dify 可用 `inputs` 承载，Coze 透传能力待真实实测。
- **三道硬门槛**：① 用户按机构/按字段授权且可撤销，绝不传 `evidence` 原话与敏感内容；② 建立平台 `user_id` 与机构 `team_id` 的绑定关系，当前 `/api/chat` 只按 region 路由、未传用户身份给外站；③ 协议优先级沿用既有调研（先修契约 → OpenAI 兼容 → SSE+鉴权 → 机构网关 → MCP/语音按需）。
- **验收要点**：授权关闭时 `context` 不含长期记忆字段；授权开启时仅含白名单字段且无 evidence/敏感内容；跨用户与跨机构零串数据；审计留痕可查；默认测试仍 100% 离线。

## 证据与参照
- `specs/010-memory-candidates/validation-evidence.md` §7.2：长期记忆当前不自动注入对话/推荐/行程，场景化读取属 011。
- `project-plan.md` G3 第 2 项：按场景读取相关记忆，不是全量塞上下文；个性化调整先经离线评估。
- `docs/research/agent-orchestration-open-source-research-2026-12-24.md`、`docs/research/cultural-tourism-gov-agent-deployment-protocol-research-2026-12-24.md`：不整体替换为第三方 agent 运行时，协议按优先级演进。
- `app/services/agent_protocols.py`、`app/services/agent_runtime.py`（PR #6）：通用协议已有 `context` 载荷，机构智能体经 `ExternalAgent` 外呼。
