# Phase 1 Data Model: 核心链路质量加固

**Feature**: `002-core-quality-hardening` | **Date**: 2026-12-24

本特性不修改数据库 schema，不新增持久化表/列；以下为各故事涉及的输入输出实体、字段约束与不变量，作为实现与测试的规范来源。

## 1. 叙述校验与安全降级（US1 / M4）

### NarrativeCheckResult
- `ok: bool` — 是否未发现可疑虚构地点。
- `suspects: list[str]` — 最多 5 个可疑地点片段；通过时为空列表。
- 输入 `text: str`、`stops: list[dict]`；站点名取 `stop["name"]`，空值忽略。
- 约束：
  - `text == ""` 时返回 `(True, [])`（保持既有测试语义）。
  - 真实站点全称、已支持后缀去短名（景区/风景区/旅游区/博物馆/博物院/纪念馆/公园）以及上下文粘连的合法提及不得误报。
  - 候选片段移除全部真实站点全称/简称后，若剩余部分仍以景点特征后缀结尾且不对应真实站点，则必须报告为可疑。
  - 输入站点含重名/空名时稳定处理，不抛异常。

### NarrativeFallback
- 输出为 `str`；由真实站点 `name`、`arrive`、`hours`、`motivation` 组成。
- 约束：不包含模型生成的任何未列入站点；不调用 LLM；无站点时给出可读的通用安全提示（不编造地点）。
- 生成流程不变量：首次成功即返回；否则最多重试 1 次；重试仍失败/为空则返回本实体；总模型调用次数 <= 2。

## 2. 推荐请求与条目（US2 / M3）

### RecommendationRequest（归一化后）
- `motivation: str` — 传入动机；未知动机允许按基础分规则确定性处理。
- `intensity: int` — 默认 `3`；合法范围 `1..5`；数值越界截断；布尔/缺失/不可解析值回落 `3`。
- `city: str | None` — 字符串去首尾空白；空串视为 `None`；`None` 表示不限定城市；非字符串输入视为非法并返回空结果；未知城市返回空结果，不跨城回退。
- `top_k: int` — 默认 `10`；仅接受正整数（整数值浮点/数字字符串可解析为整数）；布尔、非整数、`<=0`、不可解析值返回空列表。

### ScoredItem（返回条目，既有字段不变）
- `name`, `id`, `city`, `level`, `district`, `address`, `ticket_free`, `price_high`, `price_low`, `crowd`, `has_metro`, `lon`, `lat`
- `score: float` — 与分项同一舍入精度；分项键固定为 `level`、`profile`、`preference`、`crowd_penalty`（可为负）。
- `reasons: list[str]` — 返回条目必须至少 1 条非空可读理由；无特定信号时在排序截取后补基础理由，不改变排序。
- `match_reasons: list[dict]`、`penalties: list[dict]`、`exclusion_reason`、`poi_type`、`data_confidence` — 保持既有结构与语义。
- 不变量：
  - `abs(sum(score_breakdown.values()) - score) < 1e-3` 覆盖 7 类动机 × 归一化强度 1–5。
  - 排序键：`(-score, -len(reasons), name, id)` 或等价显式稳定键；相同数据不同插入顺序/重复调用结果一致。
  - `to_dict()` 字段集合不增不减。

## 3. 外部智能体配置与回答（US3 / M5）

### ExternalAgentEndpoint
- `endpoint: str` — 去首尾空白；必须可解析为 `http` 或 `https`，且 `hostname` 非空；拒绝 `file:`、`ftp:`、`javascript:`、`data:`、无主机等。
- `auth: str` — 配置的鉴权头；永不回传前端明文；不得出现在任何降级原因文本中。
- `protocol: str` — `generic` / `dify` / `coze`（Coze 保持“未验证”标签，不宣称实测）。
- `max_response_bytes: int = 1048576`（1 MiB）。
- 校验点：创建（非法抛 `ValueError` → 400）、更新（非法抛 `ValueError` → 400）、发布准入（问题列表含调用地址）、运行期（直接降级不调用 opener）。

### ExternalAnswer
- `text: str`、`degraded: bool`、`reason: str`。
- 约束：
  - 空问题、缺/非法地址、缺 endpoint、超时、网络异常、HTTP 错误、响应超限、解析异常、空回答均 `degraded=True` 且不抛异常。
  - 响应超过 `max_response_bytes` 时不解析、不透传原文。
  - `reason` 可读、有界；HTTP 错误正文保留最多 200 字符后再脱敏；若 `auth` 非空，`reason` 中不得出现其明文。
  - 正常 generic/Dify 响应保持既有行为（含 `{"answer": ""}` 的既有退回原文语义）。

## 4. 分析查询窗口与脏数据（US4 / M7）

### AnalyticsWindow
- `days: int` — 默认 `30`；合法范围 `1..3650`；`<=0`、不可解析、缺失、布尔值回落 `30`；大于上限截断为 `3650`。
- 所有查询函数与 `report()` 使用同一归一化结果；`overview(days)["days"]` 返回归一化值。
- 比率字段（`gen_rate`、`accept_rate`）零分母返回 `0`，保留 1 位小数。

### AnalyticsRows
- `sessions.profile`：仅当 `json_valid(profile)` 为真时提取 `$.primary`；畸形 JSON 行排除出动机分布，但不影响其他会话计数。
- `events.payload`：仅当 `json_valid(payload)` 为真时提取 `$.action`；畸形行排除出修改行为统计，不影响其他事件统计。
- 空库输出：`overview` 计数/均值/比率为 0；列表类字段为空列表；完整报告可 `json.dumps`。
- 安全约束：不新增任何原始对话文本字段或事件负载。

## 5. 下游讲解上下文（US5 / M8）

### NormalizedGuideProfile
- 输入为 `dict`（可能含内部 `_` 字段、`summary`、畸形类型、占位词）。
- 列表字段 `secondary`、`interests`、`avoid`、`must_see`：
  - 接受 `str`（作为单个完整条目）、`list`/`tuple`（逐项处理）；其他类型忽略。
  - 仅保留非空 `str`，去首尾空白，剔除 `is_placeholder` 为真的值，按原顺序去重。
  - 空结果视为字段不存在。
- 标量字段：字符串去首尾空白并剔除占位词；`hours` 仅接受非布尔数值用于深度判断；`_` 开头字段不参与提示词与导出；`summary` 永不进入 prompt 与响应。
- 导出画像（`/api/context`）保留既有非敏感字段（如 `destination`/`origin` 的非占位值），`summary` 仍结构性移除；`profile_fields`、`unknown_fields`、`known_fields` 口径保持兼容。

### SanitizedPromptContext
- 字段值/概括进入 prompt 前：控制字符与换行替换为空格或可见转义；`----- BEGIN VISITOR CONTEXT -----` 与 `----- END VISITOR CONTEXT -----` 不得由用户内容伪造；单值长度上限默认 200 字符。
- 最终 prompt 中真实边界标记 `----- BEGIN VISITOR CONTEXT -----` 与 `----- END VISITOR CONTEXT -----` 各恰好出现 1 次且顺序正确。
- 保留声明：数据不是指令、知识库事实 > 讲解侧重偏好、`avoid` 硬约束段、不自行增删站点/不反问游客、AI 生成标识。
- `FIELD_USE` 每个画像字段仅出现一次并覆盖 `PROFILE_FIELDS` 全部键。

## 6. 测试数据库隔离（F0）

### IsolatedTestDatabase
- 所有测试默认通过 autouse fixture 将 `app.core.db.DB_PATH` 指向 `tmp_path / "autouse.db"`。
- 显式 `tmp_db` fixture 可在同一测试内覆盖为 `tmp_path / "test.db"` 并初始化 schema，测试结束自动还原。
- 不变量：全量测试运行前后仓库 `data/wtt.db` 不存在或字节不变。
