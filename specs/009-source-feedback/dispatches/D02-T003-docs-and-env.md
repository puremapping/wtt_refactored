# Dispatch D02：T003 设计规范文档 + 登记 + 决策 D-013 + `.env.example`

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T003
- **目标**：写出《信源反馈与优先级学习（防茧房）》设计规范，登记索引、追加决策 D-013、在 `.env.example` 追加 7 个配置示例。

## 必读输入（只读）

- `specs/009-source-feedback/contracts/evidence-feedback-contracts.md`（K1–K7）
- `specs/009-source-feedback/data-model.md`（§1–§8）
- `specs/009-source-feedback/research.md`（R1–R7）与 `spec.md`（Non-Functional / Assumptions）
- 现有 `docs/README.md`、`docs/decisions.md`（末尾已有 D-012）、`.env.example`（末尾已有 008 在线搜索段）

## 写域（只允许修改/新建这 4 个文件）

1. `docs/design/DESIGN-source-feedback.md`（新建）
2. `docs/README.md`（设计文档表 +1 行 `design/DESIGN-source-feedback.md`）
3. `docs/decisions.md`（末尾追加 `D-013` 段）
4. `.env.example`（末尾追加 7 个 `SOURCE_FEEDBACK_*` 注释示例段）

禁止改代码/测试/baseline；禁止读取或写入 `.env`；不 `git add/commit/push`；零网络/LLM；不创建 `data/wtt.db`；**不写任何真实 Key**。

## 执行内容

1. `docs/design/DESIGN-source-feedback.md` 覆盖 K1–K7：
   - 信源键规则 `source_key_for` / `sourceKeyFromCitation`（http(s) → `domain:<host 小写去 www.>`，否则 `kind:<source_kind>:<source_name trim>`，附 `https://www.example.com/a?x=1`→`domain:example.com`、`kind:official:四川文旅厅` 两个样例；长度 1–200 无控制字符）；
   - 主体隔离与匿名 ID（登录 `user["id"]` 来自服务端、忽略 body `user_id`；匿名 header `X-Feedback-Anon-Id` 正则 `^[A-Za-z0-9_-]{8,64}$`）；
   - **存储分层与宪法 III**：登录落 `source_feedback` 表（列出全部 11 列名与 `UNIQUE(user_id, source_key, dimension)`、SQL 强制 `WHERE user_id=?`）；匿名只存进程内存 `_ANON_STORE` + 锁 + 24h 滑动 TTL（重启清空不落库）；
   - 三态 `up/down/clear` 设值幂等与 **`updated_at` 不刷新规则**（同 `value`+`reason` 重复提交不改 `updated_at` 防刷衰减时钟）；`clear` 删除返回 `cleared=true`、`item.value="clear", weight=1.0, updated_at=""`；`dimension` 默认 `*`、显式 `""` 非法；
   - 原因白名单表（5 个 code 与中文 label：`accurate` 信息准 / `helpful` 有帮助 / `spammy` 广告多 / `outdated` 过时了 / `unreliable` 不靠谱）；
   - 权重与衰减公式（`decay = 0.5**(age/half_life)`、`net` 计算规则（`dimension="*"` 只算一次全局）、`factor = clamp(1.0 + step*net, min_w, max_w)`、默认 0.6/1.8/0.1/30 天、中性 1.0）；`preference_label` 三档精确格式（`偏好提升（权重 1.20）` / `偏好降低（权重 0.80）` / `""`）；
   - 模型代表规则（`weights` 键为 `evidence_id`、中性短路全 1.0 委托原函数、冲突/多值覆盖不同结论值 ≤4、剩余名额先补未出现 `source_kind`、单值组第 2 个优先不同 `source_kind`）与展示排序（`priority_citations` 全量保留只重排，附 `preference_weight`/`preference_label`）；
   - 防茧房四道护栏与公开 `credibility` 不改；
   - 4 个 HTTP 操作（3 个 OpenAPI path key）参数/响应键集合/400/429 规则与写限流默认值（匿名 20/分、登录 60/分）；
   - 前端纯函数 6 个名称、`renderCitation`/`renderDimensionGroup` 可选第二参数（省略时逐字不变）、面板交互（localStorage `wtt_feedback_anon_id`、事件委托、偏好区块重置按钮）；
   - 时间口径（`published` 发布时间 / `collected` 采集整理时间 / `effective` 生效时间 / `onlineTimeLabel` 无发布时间时检索时间）；
   - 已知边界与非目标（匿名跨重启丢失、查询词改写不做、模型喂料权重经显式参数/预览接口提供而不改 `agent_runtime` 或 `/api/chat` 默认 prompt）。
2. `docs/README.md` 设计文档表加一行链接到 `design/DESIGN-source-feedback.md`。
3. `docs/decisions.md` 末尾按现有格式（决策/为什么/被否）追加 `D-013 信源反馈按主体隔离 + 匿名内存 TTL + 有界衰减权重 + 冲突覆盖防茧房`：被否写明 全站共享权重、匿名落 SQLite（违反宪法 III）、历史流水累加积分、改 `/api/evidence` 默认响应或 `agent_runtime.py`、黑箱 ML 学习权重、查询词改写凑规则命中率。
4. `.env.example` 末尾追加 `# ---- 信源反馈权重（009）----` 段：`SOURCE_FEEDBACK_MIN_WEIGHT=0.6`、`SOURCE_FEEDBACK_MAX_WEIGHT=1.8`、`SOURCE_FEEDBACK_STEP=0.1`、`SOURCE_FEEDBACK_HALF_LIFE_DAYS=30`、`SOURCE_FEEDBACK_ANON_TTL_SECONDS=86400`、`SOURCE_FEEDBACK_RATE_ANON_PER_MIN=20`、`SOURCE_FEEDBACK_RATE_USER_PER_MIN=60`。

## 可机检验收判据

- 文档含 5 个原因 code、`up/down/clear`、`X-Feedback-Anon-Id`、`wtt_feedback_anon_id`、`source_feedback`、`updated_at`、4 个操作路径与 `preference_weight`/`priority_citations` 字样；
- `docs/README.md` 含 `design/DESIGN-source-feedback.md`；`docs/decisions.md` 含 `D-013`；`.env.example` 恰含 7 个 `SOURCE_FEEDBACK_` 赋值行（各 1 行）且值与默认一致；
- `git diff --name-only` 中本包 tracked 修改仅 `docs/README.md`、`docs/decisions.md`、`.env.example`（并行包若改代码不属于本包写域）；无真实密钥。

## 验证命令

用 Python 断言上述关键字与 `.env.example` 7 行值，并跑 `git diff --name-only` 与 `git diff --stat -- .env.example docs/README.md docs/decisions.md`。

## 体量估计

约 10 分钟：单文档 + 两处登记 + 一段 env 示例；不碰代码。

## 回报格式

结论 → 证据路径（4 文件路径 + 关键字断言输出 + `git diff --name-only`） → 下一步建议。禁止只读一句就结束。
