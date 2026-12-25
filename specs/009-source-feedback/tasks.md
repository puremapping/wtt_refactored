---
description: "Task list — 009 信源反馈与优先级学习（防茧房）"
---

# Tasks: 信源反馈与优先级学习（防茧房）

**Input**: `specs/009-source-feedback/` 的 plan.md、spec.md（US1–US3 / FR-001–FR-018 / SC-001–SC-007）、research.md（R1–R7）、data-model.md（§1–§8）、contracts/evidence-feedback-contracts.md（K1–K7）、quickstart.md

**Prerequisites**: 007 已提交 `fd29dea`、008 已提交 `755952f`（联调报告 `5fcf986`）；分支 `parent/dialogue-guidance-eval`（11 个本地提交未 push）；全量基线预期 1672 passed；`data/wtt.db` 不存在；本特性不调搜索/LLM/外网，测试默认零真实网络、零真实 Key、零真实 LLM。

**Tests**: 测试先行（TDD）。新增独立测试文件；US3 守卫测试仅在 009 新建的两个测试文件**末尾追加**（不改已有行，记录追加前后前缀哈希自证）；**不修改任何既有测试断言**。OpenAPI baseline 仅有意 additive 新增 **3 个 path key**（4 个 operation）：`/api/evidence/feedback`（get+post）、`/api/evidence/feedback/reset`（post）、`/api/evidence/priorities`（get），其余 paths/components 与 HEAD 深度全等。pytest 一律 `-o addopts=""`、Python 用 `.venv/Scripts/python.exe`。

**Organization**: Setup（T001–T002）→ Foundational（T003–T005）→ US1（T006–T009，P1）→ US2（T010–T016，P2）→ US3（T017–T018，P3）→ Polish（T019–T022）。同文件严格单写者顺序：`app/services/source_feedback.py`（T008 → T014）、`app/routers/evidence.py`（T009 → T014）、`tests/test_source_feedback_api.py`（T007 → T017 仅末尾追加）、`web/tests/source-feedback.test.js`（T011 → T018 仅末尾追加）。

> **启动门提醒（orchestrator）**：派发 coder 前 MUST 把分批任务书写入 `specs/009-source-feedback/dispatches/` 交人工显式批准；reviewer 通过后 orchestrator 才勾 `[X]`。子代理不得 commit/push、不得派生、不得越写域、不得读取/打印 `.env` 或任何密钥值。

## Path Conventions

- 后端代码：`app/core/config.py`（仅 +7 常量）、`app/core/db.py`（仅 `SCHEMA` 末尾追加 `source_feedback` 建表段）、`app/services/source_feedback.py`（新增）、`app/services/evidence.py`（仅可选 `weights` 参数与公开/私有 helper，默认路径字节不变）、`app/routers/evidence.py`（仅追加 4 个操作与写限流器）。
- 前端：`web/src/evidence.js`、`web/src/evidence.css`、`app/static/evidence.js`、`app/static/evidence.css`（仅 additive 追加与可选第二参数；不改两份 `app.js`、两份 `chat.html`、`web/src/style.css`、7 入口）。
- 文档/配置样例：`docs/design/DESIGN-source-feedback.md`（新）、`docs/README.md`、`docs/decisions.md`（D-013）、`.env.example`（仅示例值，无真实密钥）。
- 测试（新文件）：`tests/test_source_feedback.py`、`tests/test_source_feedback_api.py`、`tests/test_source_feedback_prompt.py`、`tests/test_source_feedback_frontend.py`、`web/tests/source-feedback.test.js`；baseline `tests/baseline/openapi-baseline.json` 仅 +3 新 path。

### 冻结的服务函数签名（测试与实现严格对齐，不得擅自改名/改参数）

模块 `app.services.source_feedback` 公开名称：
- `REASON_LABELS: dict`（`accurate`→「信息准」、`helpful`→「有帮助」、`spammy`→「广告多」、`outdated`→「过时了」、`unreliable`→「不靠谱」）
- `source_key_for(source_url, source_kind, source_name) -> str`
- `is_valid_anon_id(anon_id) -> bool`
- `submit_feedback(subject_kind: str, subject_id: str, *, value: str, source_key: str | None = None, evidence_id: int | None = None, dimension: str = "*", reason: str = "", now: datetime | None = None) -> dict`（返回 `FeedbackItem` dict；校验失败抛 `ValueError`（中文消息）；`value="clear"` 返回的 `item` 中 `value=="clear"`、`weight==1.0`、`updated_at==""`）
- `clear_feedback(subject_kind: str, subject_id: str, *, source_key: str | None = None, dimension: str | None = None, now: datetime | None = None) -> int`（`source_key=None` 清该主体全部；`dimension=None` 清该信源全部维度；返回清除条数 int）
- `list_feedback(subject_kind: str, subject_id: str, *, source_key: str | None = None, now: datetime | None = None) -> list[dict]`（仅有效 `up`/`down` 项，按 `(source_key, dimension)` 排序）
- `get_subject_feedback_rows(subject_kind: str, subject_id: str, *, now: datetime | None = None) -> list[dict]`（原始有效行 dict，匿名已剔除过期项）
- `clear_feedback_state(now: datetime | None = None) -> None`（清空内存 `_ANON_STORE` 供测试 fixture）
- `compute_decay(age_seconds: float, half_life_seconds: float) -> float`
- `compute_weight(feedback_rows: list[dict], dimension: str = "*", *, now: datetime, min_w: float | None = None, max_w: float | None = None, step: float | None = None, half_life_days: float | None = None) -> float`
- `preference_label(weight: float) -> str`
- US2 追加：`sort_citations_by_weight(citations: list[dict], weight_of) -> list[dict]`（`weight_of` 接受 callable 或 `{evidence_id: float}` dict，缺省 1.0）、`annotate_priority_groups(groups: list[dict], feedback_rows: list[dict], *, now: datetime | None = None) -> list[dict]`

模块 `app.services.evidence` 公开新增：
- `time_basis_label(basis: str) -> str`
- `select_prompt_citations_for_group(group: dict, weights: dict | None = None) -> list[dict]`（`weights` 键为 `evidence_id` int 或数字 str）
- `build_prompt_evidence_text(city: str, limit: int = 12, weights: dict | None = None) -> str`

校验细节统一冻结：请求关键字 `dimension` 默认值 `"*"` 表示全局；**显式传 `dimension=""` 为非法**（服务抛 `ValueError`、API 返回 400）；`evidence_id` 若非 int 或为 bool → 非法（400/`ValueError`）。

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 确认 008 提交后基线绿并记录快照；只读不改代码。

- [X] T001 运行离线基线 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` 确认 0 failed（预期 1672 passed，记录真实 passed 数与耗时；日志写 Temp），运行前后确认 `data/wtt.db` 不存在；只读确认 `app/main.py` 初始化调用 `init_db()` 且 `init_db()` 执行 `conn.executescript(SCHEMA)`（不修改任何文件）。约束引用 contracts K7。
- [X] T002 [P] 只读记录变更前快照：`git rev-parse HEAD`、`git show HEAD:tests/baseline/openapi-baseline.json` 的 SHA256、`node --test web/tests/evidence.test.js web/tests/evidence-search.test.js`（预期 15+19=34 pass）、`pytest tests/test_openapi_contract.py tests/test_evidence_api.py tests/test_evidence_prompt.py -o addopts="" -q` 当前通过数、`git status --porcelain -uall` 与 `git diff --name-only`（预期 tracked 0 修改）。约束引用 contracts K7。

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: 规范文档/决策/`.env.example`、7 个配置常量、`source_feedback` 表 DDL（三者写域互不重叠）；与 Setup 波次的只读/文档完成后进入 US1 测试先行。

- [X] T003 [P] 编写设计规范 `docs/design/DESIGN-source-feedback.md`（覆盖 K1–K7：信源键前后端同规则与样例、主体隔离、登录 SQLite 表与匿名内存 TTL 分层原因（宪法 III）、三态幂等与 `updated_at` 不刷新规则、原因白名单、权重公式与半衰期衰减、上下限、模型代表冲突覆盖/探索保底/中性短路、4 端点参数与 400/429、前端纯函数与可选渲染参数、时间口径规则）；在 `docs/README.md` 设计文档表加一行 `design/DESIGN-source-feedback.md`；在 `docs/decisions.md` 末尾按「决策/为什么/被否」追加 `D-013 信源反馈按主体隔离 + 匿名内存 TTL + 有界衰减权重 + 冲突覆盖防茧房`（被否：全站共享权重、匿名落 SQLite、历史流水累加积分、改 `/api/evidence` 默认响应或改 `agent_runtime.py`、黑箱 ML 学习权重、查询词改写凑规则命中率）；在 `.env.example` 追加 7 个 `SOURCE_FEEDBACK_*` 注释与默认值示例（`0.6`/`1.8`/`0.1`/`30`/`86400`/`20`/`60`，绝不写真实密钥）。只写这 4 个文件。约束引用 `data-model.md` §1 `Config.SOURCE_FEEDBACK_MIN_WEIGHT`、`Config.SOURCE_FEEDBACK_MAX_WEIGHT`、`Config.SOURCE_FEEDBACK_STEP`、`Config.SOURCE_FEEDBACK_HALF_LIFE_DAYS`、`Config.SOURCE_FEEDBACK_ANON_TTL_SECONDS`、`Config.SOURCE_FEEDBACK_RATE_ANON_PER_MIN`、`Config.SOURCE_FEEDBACK_RATE_USER_PER_MIN`，contracts K1–K7。
- [X] T004 [P] 在 `app/core/config.py` additive 追加 7 个常量（`os.environ.get` 风格，不改既有常量与 `_load_env`）：`SOURCE_FEEDBACK_MIN_WEIGHT`（float 0.6）、`SOURCE_FEEDBACK_MAX_WEIGHT`（float 1.8）、`SOURCE_FEEDBACK_STEP`（float 0.1）、`SOURCE_FEEDBACK_HALF_LIFE_DAYS`（float 30）、`SOURCE_FEEDBACK_ANON_TTL_SECONDS`（int 86400）、`SOURCE_FEEDBACK_RATE_ANON_PER_MIN`（int 20）、`SOURCE_FEEDBACK_RATE_USER_PER_MIN`（int 60）。验证：`.venv/Scripts/python.exe -c` 断言 7 属性存在且类型为 4 个 float + 3 个 int（只打印类型名）并检查源码默认值文本。只改 `app/core/config.py`。约束引用 `data-model.md` §1 `Config.SOURCE_FEEDBACK_MIN_WEIGHT`、`Config.SOURCE_FEEDBACK_MAX_WEIGHT`、`Config.SOURCE_FEEDBACK_STEP`、`Config.SOURCE_FEEDBACK_HALF_LIFE_DAYS`、`Config.SOURCE_FEEDBACK_ANON_TTL_SECONDS`、`Config.SOURCE_FEEDBACK_RATE_ANON_PER_MIN`、`Config.SOURCE_FEEDBACK_RATE_USER_PER_MIN`。
- [X] T005 [P] 在 `app/core/db.py` 的 `SCHEMA` 字符串末尾（`evidence_records` 段之后）追加 `CREATE TABLE IF NOT EXISTS source_feedback (...)`，列定义严格按 data-model §2.3（含 `UNIQUE (user_id, source_key, dimension)`）；**不改 `_migrate`、不改任何既有表定义与索引**。验证：用临时目录临时 DB（monkeypatch `DB_PATH` 后调 `init_db()`，禁止碰真实 `data/wtt.db`）断言表存在、列名集合与默认值正确、存在 `sqlite_autoindex_source_feedback_1` 唯一索引；跑 `pytest tests/test_evidence_model.py tests/test_evidence_api.py -o addopts="" -q` 原样全绿。只改 `app/core/db.py`。约束引用 `data-model.md` §2.3 `SourceFeedback.id`、`SourceFeedback.user_id`、`SourceFeedback.source_key`、`SourceFeedback.source_kind`、`SourceFeedback.source_name`、`SourceFeedback.dimension`、`SourceFeedback.value`、`SourceFeedback.reason`、`SourceFeedback.created_at`、`SourceFeedback.updated_at`。

---

## Phase 3: User Story 1 - 信源反馈闭环：点赞/点踩/撤销/查看/重置 (Priority: P1) 🎯 MVP

**Goal**: 交付 `source_feedback.py` 的存储与权重纯函数底座，以及 `GET /api/evidence/feedback`、`POST /api/evidence/feedback`、`POST /api/evidence/feedback/reset`（OpenAPI 2 个新 path key）三操作（含写限流与参数 400）。

**Independent Test**: `tests/test_source_feedback.py` 与 `tests/test_source_feedback_api.py` 全绿：三态幂等、重复同值不刷新 `updated_at`、维度作用域隔离与合成、主体隔离（忽略 body `user_id`）、匿名内存 TTL 不落 SQLite、重置恢复 1.0、衰减半衰期与上下限、参数 400 零写库、写限流 429 零写库。

### Tests for US1 (write FIRST, expect FAIL)

- [X] T006 [P] [US1] 创建预期失败的 `tests/test_source_feedback.py`（顶层不 import `source_feedback`，用 `_svc()` 内 `importlib.import_module("app.services.source_feedback")`；用 `tmp_db` 临时库 + monkeypatch `SOURCE_FEEDBACK_*` 为默认值并调 `clear_feedback_state()`；假时钟 `t0=datetime(2026,12,26,12,0,0)` 注入，不 sleep；禁止 `assert not hasattr` 占位）：
  - `source_key_for`：`https://www.example.com/a?x=1` → `domain:example.com`；`https://WLT.SC.GOV.CN/list` → `domain:wlt.sc.gov.cn`；空 URL + `official`/`四川文旅厅` → `kind:official:四川文旅厅`；`demo://x`/`javascript:1` 走 fallback。
  - `is_valid_anon_id`：36 位 UUID 与 8–64 位字母数字 `_-` 通过；`"x"`、空、65 位、含中文/空格不通过。
  - 登录存储（`subject_kind="user"`）：`submit_feedback("user","u1", value="up", source_key="domain:example.com", reason="accurate", now=t0)` → 返回 FeedbackItem `weight≈1.1`；连续 5 次相同 `up`（后续传 `now=t0+600s`）→ `list_feedback` 与 `get_subject_feedback_rows` 均长度 1、`updated_at` 保持首次值；改传不同 `reason` → `updated_at` 更新；`value="down"` 改判后有效记录仍 1 条、`weight < 1`；`value="clear"` → 返回 `item["value"]=="clear"`、`item["weight"]==1.0`、`item["updated_at"]==""`，临时库 `source_feedback` 对应行删除。
  - 维度作用域：同 `source_key` 在 `dimension="*"` 与 `dimension="ticket_free"` 各存 1 行互不覆盖；`compute_weight` 对 `dimension="*"` 只算一次全局贡献；非法 `dimension="bogus"` 与显式 `dimension=""` 均抛 `ValueError`。
  - 主体隔离与校验：`u2` 的 `list_feedback` 看不到 `u1` 的反馈；`evidence_id=999999`（不存在）抛 `ValueError`；传合法 `evidence_id`（先用 `evidence.import_evidence_batch` 写一条真实证据取 id）可推导 `source_key`；非法 `value="meh"`、`reason="自由长文本"`、`source_key` 201 字/含 `\n`、显式 `evidence_id` 为字符串或 bool → 均抛 `ValueError`。
  - 匿名内存与 TTL（`subject_kind="anon"`）：提交 `up` 后 `list_feedback` 能查到，但临时库 `source_feedback` 表行数 **==0**；用 `now` 推进 `SOURCE_FEEDBACK_ANON_TTL_SECONDS + 1` 秒再查 → 过期为空；不同 `anon_id` 互不可见；`clear_feedback_state()` 清空。
  - `clear_feedback`：造多信源/多维度记录后，按 `(source_key)`（`dimension=None`）只清该信源全部维度，指定 `(source_key, dimension="*")` 只清全局项；`clear_feedback("user","u1")`（`source_key=None`）清空 u1 全部返回条数 N、再调返回 `0`；u2 记录不变。
  - `compute_decay`/`compute_weight`/`preference_label`：无匹配行精确 `1.0`；单笔 `up` 在 `t0`、`t0+30天`、`t0+60天` 的 `weight` 约 `1.1/1.05/1.025`（`pytest.approx`），`compute_decay(age, half_life_seconds)` 在 half_life 处为 0.5；20 条正/负反馈后仍在 `[0.6, 1.8]`；固定时间窗内正反馈序列单调不减、负反馈单调不增；`compute_decay(0, 100)==1.0`；`preference_label(1.2)` 含「偏好提升」与 `1.20`、`preference_label(0.8)` 含「偏好降低」与 `0.80`、`preference_label(1.0)==""`。
  约束引用 `data-model.md` §2/§3：`SourceFeedback.source_key`、`SourceFeedback.evidence_id`、`SourceFeedback.user_id`、`SourceFeedback.source_kind`、`SourceFeedback.source_name`、`SourceFeedback.dimension`、`SourceFeedback.value`、`SourceFeedback.reason`、`SourceFeedback.updated_at`、`FeedbackSubject.id`、`WeightInput.dimension`、`WeightInput.half_life_seconds`、`WeightResult.weight`、`FeedbackItem.weight`、`FeedbackItem.value`、`FeedbackItem.reason_label`、`FeedbackItem.preference_label`、`FeedbackItem.updated_at`，contracts K1–K3。

- [X] T007 [P] [US1] 创建预期失败的 `tests/test_source_feedback_api.py`（函数名前缀 `test_fb_*` 便于 `-k fb`；用 `tmp_db` + FastAPI `TestClient` + `app.dependency_overrides` 注入 `app.routers.deps.current_user_optional` 切换登录/匿名 + fixture monkeypatch `SOURCE_FEEDBACK_*` 默认阈值并调 `evidence_router.reset_feedback_limiters()` 与 `source_feedback.clear_feedback_state()`（用容错 `getattr` 以便红灯收集不报错））：
  - `GET /api/evidence/feedback`：匿名无 header → 200 三键 `ok/items/defaults`，`items==[]`，`defaults` 恰含 `min_weight/max_weight/step/half_life_days`；有反馈后 `items` 每项含 `FeedbackItem` 全部约定键（`source_key/source_kind/source_name/dimension/value/reason/reason_label/weight/preference_label/updated_at/reason_text`）且只含本人数据。
  - `POST /api/evidence/feedback`：合法 `up`/`down`/`clear` 返回 200 三键 `ok/item/cleared`（`up/down` 时 `cleared=False`、`clear` 时 `cleared=True` 且 `item.weight==1.0`）；400 矩阵（每例断言 400 且行数不增）：非 JSON body、JSON 数组 body、缺 `value`、`value="maybe"`、`value="UP"`、`dimension="bogus"`、显式 `dimension=""`、非法 `reason` 自由文本、无 `source_key` 也无 `evidence_id`、`source_key` 201 字或含控制字符、坏 `evidence_id`（不存在/`"abc"` 字符串/负数）、匿名 `X-Feedback-Anon-Id` 缺失或格式非法（如 `"x"`）。
  - 登录身份伪造防护：登录用户 A 的 JSON body 里额外塞 `"user_id":"userB"` 提交 `up` → 落库行 `user_id` 仍为 A 的 ID，B 查询为空。
  - `POST /api/evidence/feedback/reset`：body `{}` → 200 `ok/cleared`（`cleared==N≥1`），重复调第二次 `cleared==0`；带 `{"source_key":...}` 只重置该信源；其他主体数据不变；匿名无合法 header → 400；非法 JSON → 400。
  - 写限流：monkeypatch `SOURCE_FEEDBACK_RATE_ANON_PER_MIN=1` 并调 `reset_feedback_limiters()` → 匿名第 1 次 POST 200、第 2 次 **429** 且行数不增；reset 端点同样 429 受控；`GET` 读端点仍 200 不受写限流误伤。
  约束引用 `data-model.md` §3.2/§5：`FeedbackItem.source_key`、`FeedbackItem.source_kind`、`FeedbackItem.source_name`、`FeedbackItem.dimension`、`FeedbackItem.value`、`FeedbackItem.reason`、`FeedbackItem.reason_label`、`FeedbackItem.weight`、`FeedbackItem.preference_label`、`FeedbackItem.updated_at`、`FeedbackItem.reason_text`、`FeedbackListResponse.ok`、`FeedbackListResponse.items`、`FeedbackListResponse.defaults`、`FeedbackWriteRequest.source_key`、`FeedbackWriteRequest.evidence_id`、`FeedbackWriteRequest.value`、`FeedbackWriteRequest.dimension`、`FeedbackWriteRequest.reason`、`FeedbackWriteResponse.ok`、`FeedbackWriteResponse.item`、`FeedbackWriteResponse.cleared`、`FeedbackResetRequest.source_key`、`FeedbackResetRequest.dimension`、`FeedbackResetResponse.ok`、`FeedbackResetResponse.cleared`，contracts K2/K5。

### Implementation for US1

- [X] T008 [US1] 新建 `app/services/source_feedback.py` 实现 US1 底座（严格按上方冻结签名）：`REASON_LABELS`、`source_key_for`、`is_valid_anon_id`、`compute_decay`、`compute_weight`、`preference_label`、登录 DB CRUD（用 `app.core.db.connect()`，SQL 查询/upsert/删除全带 `WHERE user_id=?`，写前防御性 `CREATE TABLE IF NOT EXISTS` 兜底；upsert 时若旧行 `(value, reason)` 与新值相同则保持原 `updated_at` 不变）、匿名 `_ANON_STORE`+`threading.Lock`+滑动 TTL（每条存 `expires_at`，每次读写清理 `now >= expires_at` 的项）、`submit_feedback`/`clear_feedback`/`list_feedback`/`get_subject_feedback_rows`/`clear_feedback_state`；`evidence_id` 查证据时只读 `evidence_records`（校验 `type(evidence_id) is int`）。不实现 US2 priority 函数。使 `pytest tests/test_source_feedback.py -o addopts="" -q` 全绿（不改测试）。只改 `app/services/source_feedback.py`。约束引用 `data-model.md` §2/§3 全部 `SourceFeedback.*`、`FeedbackItem.*`、`WeightInput.*`、`WeightResult.*` 字段，contracts K1–K3。

- [X] T009 [US1] 在 `app/routers/evidence.py` 追加 US1 三操作与限流（不改既有 `GET /api/evidence`、`/api/evidence/search`、`online-import`）：模块级 `_feedback_anon_limiter`、`_feedback_user_limiter`（`SlidingWindowLimiter(config.SOURCE_FEEDBACK_RATE_*_PER_MIN, 60)`）与 `reset_feedback_limiters()`（同步当前 config 阈值并清 `_hits`）；主体解析：登录从 `Depends(current_user_optional)` 取 `user["id"]`，匿名取 header `X-Feedback-Anon-Id`（GET 缺失/非法按空主体返回空 `items`；POST/reset 缺失或格式非法直接 400）。顺序冻结：**主体/匿名头校验 → 写限流检查（超限 429 零写库） → 解析 JSON body（非 dict 400）并手动校验参数 → 调 `source_feedback` 服务（捕获 `ValueError` 转 400） → 组装精确键响应**。使 `pytest tests/test_source_feedback_api.py -k fb -o addopts="" -q` 全绿（若 `test_evidence_api.py` 的 OpenAPI paths 集合比较在 T015 更新 baseline 前失败，记录为预期中间态、不改测试）。只改 `app/routers/evidence.py`。约束引用 `data-model.md` §5 `FeedbackListResponse.*`、`FeedbackWriteResponse.*`、`FeedbackResetResponse.*` 与 `FeedbackWriteRequest.*`/`FeedbackResetRequest.*` 校验项、contracts K5。

---

## Phase 4: User Story 2 - 优先级应用到模型喂料与面板，且硬保防茧房 (Priority: P2)

**Goal**: `evidence.build_prompt_evidence_text` 增加可选 `weights` 代表选取（无反馈逐字不变）+ `GET /api/evidence/priorities` 预览端点 + 前端纯函数与反馈/偏好 UI（可选渲染参数，旧调用输出不变）+ baseline 仅 +3 新 path key。

**Independent Test**: `tests/test_source_feedback_prompt.py`、`web/tests/source-feedback.test.js`、`tests/test_source_feedback_frontend.py`、`tests/test_openapi_contract.py`、`tests/test_evidence_api.py` 全绿；冲突覆盖、探索保底、无反馈中性短路、引用全保留、`credibility` 不改；旧 node 15+19 测试原样全绿。

### Tests for US2 (write FIRST, expect FAIL；3 个新文件互不重叠)

- [X] T010 [P] [US2] 创建预期失败的 `tests/test_source_feedback_prompt.py`（函数前缀 `test_prompt_*` 与 `test_prio_api_*` 便于分步 `-k`；用 `tmp_db` 临时库通过 `evidence.import_evidence_batch` 写入证据组：同值多源不同 `source_kind`、客观冲突 free vs paid、≥3 个不同结论值（若 `DIMENSIONS` 值域允许 3 个值，否则用主观观点分歧或多个组替代并在回报说明）、主观分歧、`time_basis` 分别 `published`/`collected`/`effective`、`credibility="low"` 样例）：
  - `test_prompt_neutral_identical`：`evidence.build_prompt_evidence_text(city)` 与 `weights=None` 逐字相等；传全 1.0 factor 的 `weights` dict（键为各 citation `evidence_id`）与 `weights=None` **逐字相等**（中性短路）；传 `{}` 也逐字相等。
  - `test_prompt_conflict_values_covered`：冲突组一方高 factor（1.5）另一方低 factor（0.6）→ `evidence.build_prompt_evidence_text(city, weights=w)` 与公开 `evidence.select_prompt_citations_for_group(group, weights=w)` 的代表同时包含 `free` 与 `paid` 两种结论对应行；组 `status` 仍 `conflicting`、`distinct_values`/`distinct_sources`/`citations` 原样不变；每行仍含公开「可信度：」标签，低可信来源被选代表时仍带低可信标签；与 `select_prompt_citations_for_group` 结果顺序/集合一致。
  - `test_prompt_diversity_and_weight_order`：同值多源组（多条 `official` 高 factor + 1 条 `web` 较低 factor）非冲突单值组 → 选 2 个代表时第 2 个为不同 `source_kind`（探索保底选中 `web`）；多值组剩余名额优先补未出现 `source_kind`。`source_feedback.sort_citations_by_weight`（用 dict 或 lambda）排序稳定、不改入参、长度不变。
  - `test_prompt_time_basis_label`：`evidence.time_basis_label("published")=="发布时间"`、`("collected")=="采集整理时间"`、`("effective")=="生效时间"`、未知/`""`→`""`；模型喂料文本中 `collected` 行含「（采集整理时间）」且该行不含「发布时间」字样。
  - `test_prio_api_*`：`GET /api/evidence/priorities`（登录主体 override 或匿名带合法 `X-Feedback-Anon-Id` 头，先写入反馈使权重非中性）：
    - 400 参数：`limit=0/201/abc`、`dimension=bogus`、`include_prompt=2`；
    - 200 响应含 `ok/groups/filters`；每组含原 group 全部键外加 `priority_citations` 与 `prompt_citation_ids`；组内 `citations` 与 `GET /api/evidence` 对应组 `citations` 完全相等（原顺序原集合）；`priority_citations` 长度 == `citations` 长度且每项多 `preference_weight`/`preference_label`；高权重来源在同结论候选中排前；`prompt_citation_ids` 与 `select_prompt_citations_for_group` 算出的 `evidence_id` 序列一致；
    - 无反馈主体：`priority_citations` 顺序与 `citations` 一致；`include_prompt=1` 时 `prompt_text` 与 `evidence.build_prompt_evidence_text(city)` 逐字相等；
    - `GET /api/evidence` 默认响应各 citation 不含 `preference_weight`、各 group 不含 `priority_citations`（默认契约未变）。
  约束引用 `data-model.md` §4/§5/§7：`PriorityCitation.preference_weight`、`PriorityCitation.preference_label`、`PriorityGroup.priority_citations`、`PriorityGroup.prompt_citation_ids`、`PriorityListResponse.ok`、`PriorityListResponse.groups`、`PriorityListResponse.prompt_text`，contracts K4/K5。

- [X] T011 [P] [US2] 创建预期失败的 `web/tests/source-feedback.test.js`（`node:test` + `assert/strict`；用 `import * as mod from '../src/evidence.js'` + `need(name)` 断言导出后调用，避免 ESM 链接崩溃致 0 tests；≥12 个 `test()`）：
  - `sourceKeyFromCitation`：`https://www.example.com/a?x=1` → `domain:example.com`；大写 host 小写化去 `www.`；`demo://x`/无 URL → `kind:<source_kind>:<source_name trim>`。
  - `sortCitationsByWeight`：不改原数组（原数组引用顺序快照不变），返回新数组长度不变、权重降序、同权重保持原相对顺序。
  - `preferenceLabel`：`1.2` 含「偏好提升」与 `1.20`、`0.8` 含「偏好降低」与 `0.80`、`1` → `""`。
  - `timeBasisLabel`：`published`→`发布时间`、`collected`→`采集整理时间`、`effective`→`生效时间`、未知→`""`；`onlineTimeLabel`：有 `published_date` → `发布时间`；仅 `retrieved_at` → `检索时间`（断言 ≠ `发布时间`）。
  - `renderFeedbackControls(c, item)`：含 `data-fb-action="up"`/`"down"`/`"clear"` 与转义后 `data-source-key`；`item.value="up"` 时 up 按钮带 `ev-fb-active`；`source_name` 含 `<img onerror>` 或 `source_key` 含引号尖括号时全部转义无 XSS。
  - `renderCitation(c)` 与 `renderDimensionGroup(g)`（单参）与传 `null` 第二参输出完全相同，且不含 `data-fb-action`；`renderCitation(c, item)` 含反馈控件且原「可信度：」与 `evidence_time` 仍在；`renderDimensionGroup(g, {priorityCitations, feedbackBySource})` 按传入 `priorityCitations` 顺序渲染全部 citation（不截断）且渲染出偏好控件。
  约束引用 contracts K4/K6、`data-model.md` §6.1/§6.2/§7。

- [X] T012 [P] [US2] 创建预期失败的 `tests/test_source_feedback_frontend.py`（读文件文本静态断言）：两份 `evidence.js`（`web/src/evidence.js`、`app/static/evidence.js`）均含 `sourceKeyFromCitation`、`sortCitationsByWeight`、`preferenceLabel`、`timeBasisLabel`、`onlineTimeLabel`、`renderFeedbackControls` 标识符、`/api/evidence/feedback`、`/api/evidence/feedback/reset`、`/api/evidence/priorities` 端点字符串与 `X-Feedback-Anon-Id`；`web/src/evidence.js` 对前 6 个函数含 `export`；两份 `app.js` 不含 `ev-fb-` 且 `web/chat.html`/`app/templates/chat.html`/`web/src/style.css` 不含 `ev-fb-` 或 `/api/evidence/feedback`；7 个入口 `web/*.html` 集合与 T002 快照一致。当前未实现 → collect 成功、全 failed。只新建 `tests/test_source_feedback_frontend.py`。约束引用 contracts K6/K7。

### Implementation for US2

- [X] T013 [US2] 修改 `app/services/evidence.py`（仅 additive，默认路径原逻辑不变）：加 `time_basis_label(basis)`、私有 `_select_prompt_citations_weighted(group, weights)`（严格按 data-model §4.1：factor 查找兼容 int/str evidence_id；所有 factor 与 1.0 差 <1e-9 → `return _select_prompt_citations(group)` 中性短路；冲突/多值先按各值最高 factor 排值序并每值取最高 factor 1 条覆盖不同值（≤4），剩余名额先补未出现的 `source_kind` 再按 factor 补满 `min(n,4)`；单值组选 `min(n,2)` 个时第 1 个 factor 最高、第 2 个优先不同 `source_kind`）、公开 `select_prompt_citations_for_group(group, weights=None)`；`build_prompt_evidence_text(city, limit=12, weights=None)` 在 `weights is None` 时执行原代码行，`weights is not None` 时调 `select_prompt_citations_for_group(group, weights)` 其余拼行代码完全共用。使 `pytest tests/test_source_feedback_prompt.py -k prompt -o addopts="" -q` 与 `pytest tests/test_evidence_prompt.py -o addopts="" -q` 全绿（`prio_api` 此时仍红属预期）。只改 `app/services/evidence.py`。约束引用 `data-model.md` §4.1/§7、contracts K4。

- [X] T014 [US2] 在 `app/services/source_feedback.py` 末尾追加 `sort_citations_by_weight` 与 `annotate_priority_groups`（不 import `evidence` 私有符号；用公开 `source_key_for` 算 citation 的 `source_key` → 过滤该信源 `feedback_rows` → `compute_weight(..., citation["dimension"], now=now)` 得 factor → `priority_citations` 浅拷贝附 `preference_weight`/`preference_label`；`prompt_citation_ids` 取公开 `evidence.select_prompt_citations_for_group(group, weights={evidence_id: factor,...})` 的 `evidence_id` 列表；组浅拷贝加两新键，原 `citations` 不动）+ 在 `app/routers/evidence.py` 末尾追加 `GET /api/evidence/priorities`（`city/name/dimension/limit/include_prompt` 均按 `str` 接收手动校验，规则同 007 `GET /api/evidence` 且 `include_prompt` 仅 `0/1`，非法 400；匿名 header 缺失/非法按空主体；调 `evidence.build_cross_checks` + `get_subject_feedback_rows` + `annotate_priority_groups`；`include_prompt=="1"` 且 `city.strip()` 非空时 `prompt_text = evidence.build_prompt_evidence_text(city.strip(), limit=lim, weights=weights_map)`，`city` 为空时 `prompt_text=""`——测试用非空 `city` 断言逐字相等）。写域 2 文件：`app/services/source_feedback.py`、`app/routers/evidence.py`。使 `pytest tests/test_source_feedback_prompt.py tests/test_source_feedback.py -o addopts="" -q` 全绿。约束引用 `data-model.md` §4/§5 `PriorityGroup.priority_citations`、`PriorityGroup.prompt_citation_ids`、`PriorityCitation.preference_weight`、`PriorityCitation.preference_label`、`PriorityListResponse.ok`、`PriorityListResponse.groups`、`PriorityListResponse.prompt_text`、contracts K4/K5。

- [X] T015 [P] [US2] 有意 additive 更新 `tests/baseline/openapi-baseline.json`：仅新增 `/api/evidence/feedback`（含 `get`+`post`）、`/api/evidence/feedback/reset`（`post`）、`/api/evidence/priorities`（`get`）3 个 path key（取当前 `app.main:app.openapi()` 真实节点）；用 Python 对 `git show HEAD:tests/baseline/openapi-baseline.json` 深度比对：`len(added_paths)==3` 且 `set(added_paths)` 恰这 3 个、`removed_paths==[]`、其余 41 个 paths 与 `components` 完全相等、`/api/evidence/feedback` 方法排序后 `["get","post"]`。不改任何测试源码。使 `pytest tests/test_openapi_contract.py tests/test_evidence_api.py tests/test_web_search_api.py -o addopts="" -q` 全绿。只改 `tests/baseline/openapi-baseline.json`。约束引用 contracts K5/K7。

- [X] T016 [P] [US2] 实现前端反馈 UI 与优先级渲染（写域 4 文件：`web/src/evidence.js`、`web/src/evidence.css`、`app/static/evidence.js`、`app/static/evidence.css`，仅 additive）：
  - 导出/定义 `sourceKeyFromCitation`、`sortCitationsByWeight`、`preferenceLabel`、`timeBasisLabel`、`onlineTimeLabel`、`renderFeedbackControls`（规则见 data-model §6.1）；`renderCitation(citation, feedbackItem)` 与 `renderDimensionGroup(group, options)` 加可选第二参数（**不传或传 null 时返回 HTML 与原版逐字相等**）；全部动态值 `escapeHtml`、`safeUrl` 规则不变、`credibility` 标签不改。
  - 两份 `evidence.css` 末尾追加 `.ev-fb-*` 样式（不改既有规则）。
  - 面板交互（不破坏现有联网区节点与 MutationObserver 行为，不改 `app.js`）：
    - 匿名 ID 工具：localStorage 键 `wtt_feedback_anon_id`（无则生成 UUID 格式 36 位字符串）；反馈请求带 `credentials:'include'` 与 `X-Feedback-Anon-Id` 头；
    - 「我的信源偏好」区块：从 `GET /api/evidence/feedback` 拉 `items` 渲染（信源名/键、方向中文 label、权重与 `preference_label`、`reason_label`、「重置此项」按钮发 `POST /api/evidence/feedback/reset` body `{"source_key":...}`、「重置全部」按钮发 body `{}`）；
    - 拉 `GET /api/evidence/priorities?limit=200` 拿各组 `priority_citations` 顺序渲染交叉验证列表（失败时回退 `/api/evidence` 原 `citations` 顺序），每条传对应 feedback item 作为第二参数渲染控件；
    - 事件委托（面板绑定一次 `click` 匹配 `[data-fb-action]`）处理反馈：当前同方向已选中再点同方向发 `value:"clear"`，否则发 `up`/`down`；POST 成功后重新拉反馈与优先级重渲染（不触发联网搜索）。
  使 `node --test web/tests/source-feedback.test.js web/tests/evidence.test.js web/tests/evidence-search.test.js` 与 `pytest tests/test_source_feedback_frontend.py tests/test_evidence_frontend.py tests/test_source_search_frontend.py -o addopts="" -q` 全绿。约束引用 contracts K6、`data-model.md` §6 全部纯函数与渲染规则、spec FR-007/FR-008/FR-017。

---

## Phase 5: User Story 3 - 时间衰减、限流与来源时间口径守卫审计 (Priority: P3)

**Goal**: 守卫审计测试（只追加到 009 新建的两个测试文件末尾，不改已有行，附前缀哈希自证）锁死衰减精确性、限流零写库、时间口径不误导与事实表零污染。预期直接全绿；失败则退回对应实现返工（≤2 轮），不放宽断言。

**Independent Test**: `pytest tests/test_source_feedback_api.py`（含追加 `test_guard_*`）与 `node --test web/tests/source-feedback.test.js` 全绿。

- [X] T017 [P] [US3] 在 `tests/test_source_feedback_api.py` **末尾追加**（函数前缀 `test_guard_*`）守卫测试：
  - 衰减精确：单笔 `up` 在默认 30 天半衰期处 `compute_weight` 的 `factor - 1` 为初始的 50%（容差 ≤1%）、60 天处约 25%；混合全局行与维度行时 `compute_weight(rows, "*")` 只算全局行不重复累加。
  - 限流覆盖 reset：匿名 `SOURCE_FEEDBACK_RATE_ANON_PER_MIN=1` + `reset_feedback_limiters()` 下 `POST /api/evidence/feedback/reset` 第 2 次 429 且已有反馈未被清掉；登录档 monkeypatch `SOURCE_FEEDBACK_RATE_USER_PER_MIN=1` 同样第 2 次写请求 429。
  - 非法组合 400 零写库补充（≥8 例）：`dimension=""` 显式空串、`dimension` 非字符串（如数字 5）、`reason` 非字符串（list）、`value` 大小写 `"Up"`、`source_key` 纯空白 `"   "`、`source_key` 含 `\x00`、`evidence_id` 为 `true`（bool）、body 为空 JSON `{}` → 全 400 且 DB/内存无新增。
  - 事实表与默认接口零污染：给 `credibility="low"` 的证据来源累计正反馈后，`evidence.query_evidence` 该行 `value/summary/credibility/is_demo` 与之前完全一致；`GET /api/evidence` 默认响应无 `preference_weight`/`priority_citations`；`data/wtt.db` 不存在。
  - 时间口径经 API：库内 `time_basis="collected"` 与 `"published"` 各一条，`GET /api/evidence/priorities?city=...&include_prompt=1` 的 `prompt_text` 中 collected 对应行含「采集整理时间」且该行无「发布时间」；`published` 行含「发布时间」。
  约束引用 `data-model.md` §2.3/§3.1/§5/§7/§8 `SourceFeedback.updated_at`、`SourceFeedback.value`、`SourceFeedback.reason`、`WeightInput.dimension`、`WeightResult.weight`，contracts K2–K5/K7。

- [X] T018 [P] [US3] 在 `web/tests/source-feedback.test.js` **末尾追加**（不改已有行；≥3 个 `test()`）时间口径矩阵与防误标守卫：遍历 `published`/`collected`/`effective`/未知的 `timeBasisLabel` 期望；构造 5 组在线 citation（有/无 `published_date`、仅 `retrieved_at`、空对象）断言 `onlineTimeLabel` 只在有 `published_date` 时返回 `'发布时间'`，`published_date` 空时绝不返回 `'发布时间'`；`renderCitation({time_basis:'collected', evidence_time:'...', source_name:'x', source_url:'https://a.com', is_demo:false})` 含 `采集整理时间` 且不含 `发布时间`。约束引用 contracts K6、`data-model.md` §6.1/§7。

---

## Phase 6: Polish & Cross-Cutting

- [X] T019 [P] 全量离线回归 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` 全绿（0 failed，记录 passed 数与耗时、exit code）；运行前后 `data/wtt.db` 不存在；日志写 `C:/Users/mengzhe/AppData/Local/Temp/opencode/source-feedback-polish/`（只读源码，不改仓库文件）。约束引用 spec SC-005、contracts K7。
- [X] T020 [P] 前端测试与构建：`node --test web/tests/source-feedback.test.js web/tests/evidence.test.js web/tests/evidence-search.test.js web/tests/walks.test.js` 全过；`Push-Location web; pnpm build; Pop-Location` 退出码 0，用 Python 扫描 `web/dist` 产物 JS 确认含 `/api/evidence/feedback` 与 `/api/evidence/priorities`（列出命中的 bundle 文件名，不打印全文）；确认两份 `app.js`、`chat.html`、`style.css` 的 `git diff` 为空（只读）。约束引用 contracts K6/K7。
- [X] T021 [P] 契约测试与 baseline 终检：`pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_frontend.py tests/test_source_feedback_frontend.py tests/test_source_search_frontend.py -o addopts="" -q` 全绿；用 Python 深度比对 `tests/baseline/openapi-baseline.json` 与 `git show HEAD:tests/baseline/openapi-baseline.json`：`added_paths` 恰 3 个（`/api/evidence/feedback`、`/api/evidence/feedback/reset`、`/api/evidence/priorities`）、`removed_paths==[]`、其余 41 paths 与 `components` 完全相等、`/api/evidence/feedback` 方法为 `["get","post"]`、其余两新路径各单方法，打印 `DEEP_COMPARE_PASS=True`。约束引用 contracts K5/K7。
- [X] T022 写域复核与证据归档：只读核对 tracked 修改仅为允许清单 12 个（`app/core/config.py`、`app/core/db.py`、`app/services/evidence.py`、`app/routers/evidence.py`、`web/src/evidence.js`、`web/src/evidence.css`、`app/static/evidence.js`、`app/static/evidence.css`、`docs/README.md`、`docs/decisions.md`、`.env.example`、`tests/baseline/openapi-baseline.json`）+ 允许新增文件（`app/services/source_feedback.py`、`docs/design/DESIGN-source-feedback.md`、`tests/test_source_feedback.py`、`tests/test_source_feedback_api.py`、`tests/test_source_feedback_prompt.py`、`tests/test_source_feedback_frontend.py`、`web/tests/source-feedback.test.js`、本 feature `specs/009-source-feedback/**`）；禁改清单 diff 全空（两份 `app.js`、两份 `chat.html`、`web/src/style.css`、`agent_runtime.py`、`agent_facts.py`、`orchestrator.py`、`routers/chat.py`、`policies.py`、`tools.py`、`guidance.py`、`profile.py`、`recommend.py`、`itinerary*.py`、`simulation/*`、`wtt_core/`、所有既有测试文件）；新建 `specs/009-source-feedback/validation-evidence.md` 恰好 7 个 `## ` 小节标题：`## 1. 基线与最终测试结果`、`## 2. 反馈三态幂等与隔离`、`## 3. 权重公式衰减与限流`、`## 4. 防茧房优先级与模型代表`、`## 5. 来源时间口径与前端契约`、`## 6. 公开契约与基线比对`、`## 7. 已知局限与非目标`（数字用 T019–T021 真实输出不编造；§7 如实写：匿名反馈进程内存重启清空、模型喂料权重经显式 `weights` 参数/预览接口提供而未自动改写 `agent_runtime` 或 `/api/chat` prompt、查询词改写排除、维度叠加后 clamp 平台期、无跨用户共享权重）。只写 `specs/009-source-feedback/validation-evidence.md`。约束引用 spec SC-001–SC-007、quickstart §2–§4。

---

## Dependencies & Execution Order

### Phase & Wave Dependencies

- **Wave 1（可并行，3 线）**：T001（基线全量 pytest 只读）∥ T002（只读快照）∥ T003（仅文档与 `.env.example`）。T001 跑完前**不动 `config.py`/`db.py`**，保证基线数字干净。
- **Wave 2（可并行，4 线）**：T004（`config.py`）∥ T005（`db.py`）∥ T006（US1 服务测试先行）∥ T007（US1 API 测试先行）——四者写域互不重叠；T006/T007 只跑各自新测试文件（预期全红灯、0 collection error）。
- **Wave 3（US1 实现，串行）**：T008（`source_feedback.py` US1 实现）→ T009（`routers/evidence.py` US1 路由）→ **R1 reviewer 只读审 US1**（通过才勾 T001–T009，R1 期间不派改 `source_feedback.py`/`evidence.py` 的包）。
- **Wave 4（US2 测试先行，3 线并行）**：T010（prompt/priorities API 测试）∥ T011（node 测试）∥ T012（前端静态测试）→ 实现 **T013**（`evidence.py`）→ **T014**（priority 服务 + priorities 路由，2 文件同包）→ **T015 ∥ T016**（T015 baseline json 与 T016 前端 4 文件写域零重叠可并行；注意 T016 的静态测试文件 `tests/test_source_feedback_frontend.py` 不含 OpenAPI 断言，不受 T015 影响）→ **R2 reviewer 只读审 US2**（R2 可与不冲突的验证并行，但打回返工只退回对应包）。
- **Wave 5（US3 守卫）**：T017 ∥ T018（两测试文件互不重叠可并行，仅末尾追加）→ **R3 reviewer 只读审 US3 安全与边界**（审 T016–T018 及权重/限流/时间口径链路，打回退回对应实现包返工 ≤2 轮）。
- **Wave 6（Polish）**：T019 ∥ T020 ∥ T021（三只读验证并行）→ T022（写域复核 + 证据文档）→ **R4 终验 reviewer**（通过才勾 T019–T022 并收口汇报；不自行 commit/push）。

### User Story Dependencies

- **US1（P1）**：只依赖 Foundational，独立可交付 MVP（反馈与权重管理闭环）。
- **US2（P2）**：依赖 US1（`get_subject_feedback_rows`/`compute_weight` 与反馈路由已就绪）；模型代表纯逻辑本身可独立测。
- **US3（P3）**：依赖 US1/US2 实现完成（守卫审计覆盖全链路）。

### Parallel Opportunities

- 明确可 `[P]` 组合：T001∥T002∥T003；T004∥T005∥T006∥T007；T010∥T011∥T012；T015∥T016；T017∥T018；T019∥T020∥T021。
- 同文件严格串行：`source_feedback.py`（T008 → T014）、`routers/evidence.py`（T009 → T014）、`tests/test_source_feedback_api.py`（T007 → T017）、`web/tests/source-feedback.test.js`（T011 → T018）、两份 `evidence.js/css`（T016 内单 owner）。

## Parallel Example

```text
W1: T001 全量基线 ∥ T002 快照 ∥ T003 设计文档/D-013/.env.example
W2: T004 config 常量 ∥ T005 source_feedback 表 DDL ∥ T006 服务测试红 ∥ T007 API 测试红
W3: T008 source_feedback 服务 → T009 3 个反馈操作路由 → R1
W4: T010 prompt/priorities 测试 ∥ T011 node 测试 ∥ T012 静态测试
    → T013 evidence 喂料权重 → T014 priority 服务与路由
    → T015 baseline(+3 path) ∥ T016 前端 4 文件 → R2
W5: T017 后端守卫(仅追加) ∥ T018 node 守卫(仅追加) → R3
W6: T019 全量回归 ∥ T020 node/build ∥ T021 契约/baseline → T022 证据归档 → R4
```

## Implementation Strategy

### MVP First (User Story 1 Only)

1. W1 + W2 完成基础设施与 US1 测试先行红灯；W3 完成 US1（反馈 CRUD/查看/重置/隔离/权重公式/限流），R1 通过后即形成独立可用的反馈权重数据闭环。
2. 继续 US2（模型代表 + priorities 接口 + baseline + 前端 UI）→ US3 守卫 → Polish 收口。

### Incremental Delivery

- 每个测试先行任务必须实测确认红灯（模块不存在用 `importlib` 延迟导入或 `getattr` 容错，collect 0 error；禁止 `assert not hasattr` 假断言）；实现包不改测试断言。
- 每批 coder 派发前由 orchestrator 拆 ≤15 分钟、写域互斥的小包写 `specs/009-source-feedback/dispatches/Dxx-*.md` 交人工批准（启动门）；reviewer 通过后才勾 `[X]`。

## Notes

- 防茧房四道硬护栏（冲突全值覆盖、全量引用不删且交叉验证状态不变、探索保底不同 `source_kind`、无反馈中性短路逐字相等）在 T010/T013/T014 与 R2/R4 多重验证。
- 公开可信度 `credibility` 绝不因反馈改写；匿名反馈绝不落 SQLite（宪法 III）；登录 SQL 强制 `user_id=?`；请求体里的 `user_id` 一律不采信。
- 只有 orchestrator 在 reviewer 通过、证据齐备后勾选 `[X]`；不自行 commit/push。
