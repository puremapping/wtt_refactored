# Phase 0 Research: 信源反馈与优先级学习（防茧房）

## R1. 权重归属：按反馈主体隔离的偏好权重，而不是全站共享信源权重

### Decision

权重为**主体级偏好权重**：登录主体键 `user:<user_id>`（身份取自服务端 `current_user_optional`），匿名主体键 `anon:<anon_id>`（`X-Feedback-Anon-Id` 头，正则 `^[A-Za-z0-9_-]{8,64}$`）。任何权重计算/查询只针对单一主体，绝不存在「全站信源权重」聚合表。同一主体内部，`up`/`down` 是设值幂等而非累加（每个 `(source_key, dimension)` 最多 1 条有效反馈）。

### Rationale

- 防茧房与防操纵的第一道闸：如果全站共享权重，1 个用户（或脚本）刷 100 次赞就会把所有用户的排序和模型参考带偏；主体级隔离使「伪造匿名 ID」的攻击收益归零（只能改自己视图）。
- 可解释性：对用户说「**你**认可过这个来源」比「全局评分 8.7」更诚实——公开客观可信度继续由规则给出，偏好明确归个人。

### Alternatives considered

- **全站聚合平均权重**：会被刷票、跨用户带偏，违背防茧房初衷；**否决**。
- **按 IP 聚合匿名反馈**：NAT 下多人共享 IP 互相污染且涉隐私追踪；**否决**。

## R2. 存储分层：登录落新表 `source_feedback`，匿名只存进程内存 + TTL

### Decision

- 登录用户反馈存 SQLite 新表 `source_feedback`（追加进 `app/core/db.py` 的 `SCHEMA`，`CREATE TABLE IF NOT EXISTS`，`UNIQUE(user_id, source_key, dimension)`；服务层写前做防御性建表兜底）。所有 SQL 查询/写入/删除强制 `WHERE user_id = ?`。
- 匿名反馈存 `source_feedback.py` 模块级 `_ANON_STORE` dict + `threading.Lock`，key 为 `(anon_id, source_key, dimension)`，每条带 `expires_at`；每次访问清理已过期项，滑动续期 TTL 默认 86400s（`SOURCE_FEEDBACK_ANON_TTL_SECONDS`）。进程重启清空，**绝不写 SQLite**。

### Rationale

- 宪法 III 明文：「匿名会话 MUST 只保存在进程内存并遵守 TTL，不落库、不跨重启保留」。若匿名反馈写 SQLite，reviewer 有充分理由按宪法 III 打回；内存 TTL 方案零宪法豁免成本，且与本项目匿名会话的既有处理方式一致。
- 匿名反馈主要是轻量体验，刷新重开浏览器仍在（24h 内），跨重启丢失可接受并在 spec Assumptions 已写明同步。

### Alternatives considered

- **匿名也落 SQLite 表**：与宪法 III 字面冲突、需 Complexity Tracking 豁免且隐私收益不匹配；**否决**。
- **不存匿名反馈（仅登录可反馈）**：降低匿名用户体验，spec US1 已承诺匿名可用；**否决**。

## R3. 反馈状态模型：三态 `up/down/clear` 当前态覆盖，而非流水累加

### Decision

- 每条有效反馈是 `(user_id 或 anon_id, source_key, dimension)` 的**当前态**：`up`（设为 +1 方向）、`down`（设为 -1 方向）、`clear`（删除该键记录）。同值重复提交幂等（只刷新或保持 `updated_at`——**冻结：重复提交相同 `up` 且原因/维度不变时不改 `updated_at`**，避免「重复点一下」刷新衰减时间从而变相刷权重；只有方向或 reason 变化或首次创建才更新 `updated_at`）。`clear` 删除后幂等返回当前中性视图。
- `reason` 只允许白名单代码或空串，固定映射中文标签（`accurate`→「信息准」、`helpful`→「有帮助」、`spammy`→「广告多」、`outdated`→「过时了」、`unreliable`→「不靠谱」），不收自由文本（防脏数据/注入/隐私原文）。

### Rationale

- 设值三态消除了「前端 toggle 与服务端 toggle 状态不同步」的经典 bug；重复请求安全重试。
- 不改 `updated_at`（同值重复提交）堵住「狂点刷新时间戳以维持满权重」的漏洞，与 SC-001 幂等完全自洽。

### Alternatives considered

- **只追加事件日志、按全历史积分**：可累加刷权重、改判解释困难；**否决**（保留 `created_at`/`updated_at` 足够审计当前态）。
- **同值重复提交也刷新时间**：可被刷衰减；**否决**。

## R4. 权重公式：指数半衰期衰减净分 + 线性有界截断因子

### Decision

对某主体在某作用域匹配的每条有效反馈行 `r`：
- `age_seconds = max(0.0, (now - parse_iso(r.updated_at)).total_seconds())`
- `decay = 0.5 ** (age_seconds / half_life_seconds)`（`half_life_seconds = half_life_days * 86400`，默认 30 天）
- 单行贡献 `c_r = (+1 if r.value=="up" else -1) * decay`

`net_global` = 作用域 `"*"` 行的 `c_r` 之和；`net_dim` = 作用域等于目标 `dimension`（且 `dimension != "*"`）行的 `c_r` 之和；`net_total = net_global + net_dim`。权重因子：
`factor = min(max_w, max(min_w, 1.0 + step * net_total))`，默认 `min_w=0.6`、`max_w=1.8`、`step=0.1`。
无反馈（`net_total == 0`）→ 精确 `1.0`。`dimension=="*"` 只算 `net_global`（不重复加两次）。

### Rationale

- 半衰期公式 `0.5^(age/T)` 在 `age=T` 处贡献恰为 50%、`age=2T` 处恰为 25%（浮点精确幂），直接满足 SC-006；因子是 `net` 的线性函数，所以 `factor - 1` 也严格呈半衰比例。
- 上下限 clamp 保证因子永不归零（不会把某信源事实性屏蔽到 0）也不会无限放大（防垄断）；「不减/不增」单调性自然包含截断平台期。

### Alternatives considered

- **`tanh` 压缩**：处处平滑但半衰期处不再满足精确 50% 偏移、对非技术读者解释成本高；**否决**（线性 clamp 更透明）。
- **线性随时间扣减（一次性扣到 0）**：容易瞬间跳变；指数半衰期平滑且经典；线性扣减**否决**。

## R5. 模型喂料与优先级应用落点：`build_prompt_evidence_text(..., weights=None)` 可选参数 + 独立预览端点

### Decision

现状核对：`build_prompt_evidence_text(city, limit=12)` 全仓仅在 `app/services/agent_runtime.py:192` 的 `RegionAgent._facts_block` 调用；平台 `/api/chat` 编排不调用它。
- 给 `evidence.build_prompt_evidence_text` 增加第三参数 `weights: dict | None = None`（**键为 `source_key` 或 `(source_key, dimension)`？冻结：键为 `source_key` 字符串，值或由调用方预先按维度合成好 factor；函数内部按 citation 的 `(source_key)` 查 factor，另支持更通用的 `weight_lookup`？为简单明确，冻结 `weights` 为 `{source_key: float}` 字典**，由调用方 `source_feedback.build_weight_map_for_citations` 预先为每个 citation 算好其维度对应的 factor——即字典键用 `source_key` 但该 citation 所属维度已在构建 map 时并入，或更干净：`weights` 键为 `str(citation["evidence_id"])` / `evidence_id` 整数？）。
  **最终冻结（避免维度歧义）**：`weights` 参数类型为 **`dict`，键为 `citation["evidence_id"]`（int，兼容 str 形式的 int）→ 该条引用对应的偏好权重因子 float**；另提供纯函数 `evidence_id` 无关的 `weights=None` 分支。这样调用方按每个 citation 的 `dimension` 精确算出含维度作用域的 factor，函数内查找 `weights.get(c.get("evidence_id"), 1.0)`，纯确定无歧义。
- `weights is None` → **原函数体一行不动**（字节级一致）；`weights` 非 None（含 `{}`？注意 `{}` 也是显式传入，走加权分支——加权分支对所有 factor 为 1.0 时仍可能改顺序（因探索/值序规则）？**保证**：加权分支在「所有查到的 factor 全为 1.0」时返回与原 `_select_prompt_citations` **完全相同的结果列表**，由 helper `_is_neutral_weights` 判定后委托原 `_select_prompt_citations(group)` → 彻底保证 FR-012/SC-005 无反馈逐字相等）。
- 新增只读预览端点 `GET /api/evidence/priorities` 返回按主体权重排序的 `priority_citations` 与模型代表 `prompt_citation_ids`（及 `include_prompt=1` 时的 `prompt_text`），便于前端预览与测试验收；`GET /api/evidence` 与 `agent_runtime.py` 不改。

### Rationale

- 不改 `agent_runtime.py`（007/008 禁改清单项）与 `/api/chat` 编排，避免机构智能体 prompt 行为突变与两次模型调用不变量风险；模型代表选择逻辑用纯函数和公开函数离线测得明明白白。
- 将 `weights` 键定为 `evidence_id`（引用唯一 ID），同一 `source_key` 在不同维度可有不同 factor，无需在 `evidence.py` 里重写信源键逻辑。

### Alternatives considered

- **直接在 `/api/chat` 编排接入个性化喂料**：`orchestrator` 目前根本没调证据喂料；接入会改 prompt 构成、冲击画像/引导测试且违背最小改动；**否决**（留作未来单独评估）。
- **跨模块 import `evidence._format_prompt_citation`**：违反宪法 I「禁止依赖其他模块私有符号」；**否决**（代码放 `evidence.py` 内部）。

## R6. 前端集成：保留 `/api/evidence` 主拉取，附加拉权重 + 可选渲染参数

### Decision

- 面板初始化与刷新逻辑保留拉 `GET /api/evidence?limit=200`（007 测试与数据字段不动），额外拉 `GET /api/evidence/feedback`（匿名带 `X-Feedback-Anon-Id` 头，匿名 ID 首次由 `crypto.getRandomValues` 或 `Math.random` 生成 UUID 存 `localStorage` 键 `wtt_feedback_anon_id`）得到 `items` 权重列表 → 构造前端 `weightMap`（键为 `source_key` 或按 `(source_key, dimension)` 组合：前端纯函数 `weightForCitation(c, items)` 取 `items` 中该 citation 对应 `(source_key, dimension)` 的 `weight` 乘 `scope="*"` 的 `weight` 再夹到 `[0.6,1.8]`？**更简单冻结**：后端 `GET /api/evidence/feedback` 直接返回 `items` 每项含 `source_key`/`dimension`/`weight`（该 `(source_key, dimension)` 作用域**单独作用域的 factor**，全局为 `dimension="*"`），前端纯函数 `weightForCitation(c, items)` 查找该 citation 的 `source_key` 对应的全局项 `weight` 与当前组维度项 `weight`，**前端只做近似展示排序还是精确对齐后端？为避免前后端公式不一致：前端不自己乘公式——由 `GET /api/evidence/priorities` 直接返回算好的每组 `priority_citations`（带 `preference_weight` 与 `preference_reason`），前端用现成的 `priority_citations` 渲染展示顺序！**）

  **前端数据流最终冻结（消除前后端公式重复实现）**：
  - 面板主数据仍先拉 `GET /api/evidence?limit=200` 立即可显示（无反馈默认视图）；
  - 随后拉 `GET /api/evidence/priorities?limit=200`（返回按当前主体算好的每组 `priority_citations` 及每组/每条 `preference_weight`、`preference_reason`，以及组原字段）→ 若成功，用返回的 `priority_citations` 作为 `g.citations` 的展示顺序来源渲染（或直接用 `priority_citations` 替换渲染入参），失败时静默保留 `/api/evidence` 默认顺序；
  - 前端仍导出纯函数 `sortCitationsByWeight(citations, weightByEvidenceId)` 供 Node 测试与局部重排复用（后端 `priority_citations` 顺序与该纯函数同规则），以及 `sourceKeyFromCitation`（与后端 `source_key_for` 同规则，供提交反馈时确定目标键）。

### Rationale

- 权重公式只在后端 `source_feedback.py` 实现一份，前端只负责渲染与收集点击，不会出现 JS/Python 衰减计算漂移。
- `renderCitation(c, weightInfo)` / `renderDimensionGroup(g, options)` 第二参数可选：现有 node 测试调用时省略参数，输出 HTML 与原版完全相同；新测试传 `weightInfo`/`options` 验证偏好徽标与反馈按钮。
- 反馈按钮使用事件委托（`panel.addEventListener('click', ...)` 匹配 `data-ev-fb` 属性与 `data-source-key`）或在每次 render 后绑定，避免内联 `onclick`（CSP/转义安全）。

## R7. 来源时间口径与「查询词改写」取舍

### Decision

- **时间口径**：`evidence.py` 新增公开 `time_basis_label(basis)`（`published`→「发布时间」、`collected`→「采集整理时间」、`effective`→「生效时间」，未知原样/空），原 `_format_prompt_citation` 内部改用同一 `TIME_BASES` 映射（已一致）；前端导出 `timeBasisLabel(basis)`（与 `TIME_BASIS_LABELS` 同映射）与 `onlineTimeLabel(citation)`（在线引用有 `published_date` → 「发布时间」，否则 `retrieved_at` → 「检索时间」），补测试断言采集/检索时间不被标成「发布时间」。现有 `renderCitation`/`renderOnlineCitation` 标签已正确，只需导出纯函数供统一断言，不改原 HTML 字符串。
- **查询词改写提升规则命中率**：不纳入 009。

### Rationale

- 时间口径剩余风险主要在在线引用卡片与模型喂料的表述统一，纯函数导出即可机器断言，零回归成本。
- 查询词改写属于搜索策略优化，会改变 Tavily 调用次数与查询语义，放进信源反馈 feature 会混淆「偏好权重」与「搜索召回」两个问题。

### Alternatives considered

- **顺手在 009 做多 query 改写**：扩大范围、放大搜索配额消耗；**否决**，登记在 spec 非目标。
