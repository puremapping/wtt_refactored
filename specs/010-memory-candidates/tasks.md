---
description: "Task list — 010 长期记忆候选与确认机制"
---

# Tasks: 长期记忆候选与确认机制

**Input**: `specs/010-memory-candidates/` 的 plan.md、spec.md（US1–US3 / FR-001–FR-013 / SC-001–SC-007）、research.md（R1–R6）、data-model.md（§1–§8）、contracts/memory-contracts.md（K1–K7）、quickstart.md

**Prerequisites**: 009 已提交 `ec84754`（且已推送远端分支、PR #2 已建）；分支 `parent/dialogue-guidance-eval`；全量基线预期 1790 passed；`data/wtt.db` 不存在；本特性零 LLM、零外部搜索调用，测试默认零真实网络、零真实 Key、零真实 LLM。

**Tests**: 测试先行（TDD）。新增 4 个独立后端测试文件 + 1 个独立 node 测试文件，US3 守卫仅在 010 新建的测试文件**末尾追加**（不改已有行，附前缀 SHA256 自证）；**不修改任何既有测试断言**。OpenAPI baseline 仅有意 additive 新增 **4 个 path key**（6 个 operation）：`/api/memories`（get+delete）、`/api/memories/candidates`（get+post）、`/api/memories/candidates/{cid}`（post）、`/api/memories/{mid}`（put+delete），其余 44 个 path 与 `components` 与 HEAD 深度全等。pytest 一律 `-o addopts=""`、Python 用 `.venv/Scripts/python.exe`。

**Organization**: Setup（T001–T002）→ Foundational（T003–T005）→ US1（T006–T009，P1 候选与确认闭环）→ US2（T010–T016，P2 记忆管理与前端落点）→ US3（T017–T018，P3 隔离/敏感/隐私守卫审计）→ Polish（T019–T022）。同文件单写者顺序：`app/services/long_term_memory.py`（T008 → T013）、`app/routers/memories.py`（T009 → T014）、`tests/test_memory_api.py`（T007 → T017 仅末尾追加）、`web/tests/memory-panel.test.js`（T011 → T018 仅末尾追加）、两份 `me.html`（T016 单 owner）。

> **启动门提醒（orchestrator）**：派发 coder 前 MUST 把分批任务书写入 `specs/010-memory-candidates/dispatches/` 交人工显式批准；reviewer 通过后 orchestrator 才勾 `[X]`。子代理不得 commit/push、不得派生、不得越写域、不得读取/打印 `.env` 或密钥；测试禁止对真实 `data/wtt.db` 调 `init_db()`。

## Path Conventions

- 后端代码：`app/core/config.py`（仅 +1 常量）、`app/core/db.py`（仅 `SCHEMA` 末尾 +2 建表段）、`app/services/long_term_memory.py`（新增）、`app/routers/memories.py`（新增）、`app/main.py`（仅 +2 行 import 与注册）。
- 前端：新增 `web/src/memory-panel.js`、`web/src/memory-panel.css`、`app/static/memory-panel.js`、`app/static/memory-panel.css`；additive 修改 `web/me.html` 与 `app/templates/me.html`（各加规定的 4 处）。不改两份 `me.js`、两份 `me.css`、两份 `app.js`、两份 `chat.html`、`web/src/style.css`。
- 文档/配置样例：`docs/design/DESIGN-long-term-memory.md`（新）、`docs/README.md`、`docs/decisions.md`（D-014）、`.env.example`（仅示例值）。
- 测试（新文件）：`tests/test_long_term_memory.py`、`tests/test_memory_api.py`、`tests/test_memory_manage.py`、`tests/test_memory_frontend.py`、`web/tests/memory-panel.test.js`；baseline `tests/baseline/openapi-baseline.json` 仅 +4 新 path。

### 冻结的服务公开接口与测试 mock 约定（测试与实现严格对齐）

模块 `app.services.long_term_memory`：
- 常量：`MEMORY_FIELDS`（`("pace","companions","interests","avoid")`）、`FIELD_LABELS`、`LIST_MEMORY_FIELDS`、`PACE_VALUES`（`紧凑/适中/松散`）、`COMPANION_VALUES`（`独自/情侣/父母/朋友/带娃`）、`CANDIDATE_STATUSES`、`CANDIDATE_ACTIONS`、`MAX_ITEM_LEN=60`、`MAX_LIST_ITEMS=30`、`EVIDENCE_MAX_LEN=60`、`MAX_SESSION_ID_LEN=100`、`SENSITIVE_KEYWORDS`（data-model §3 的 35 词）、`_UNSET` 哨兵（`act_on_candidate` 默认 `value=_UNSET`）。
- 异常：`class NotFoundError(Exception)`。
- 函数签名（严格一致）：
  - `validate_memory_value(field, value)`（成功返回归一标量 str 或列表 list，非法抛中文 `ValueError`）
  - `is_sensitive(text) -> bool`
  - `format_value_text(field, value) -> str`
  - `extract_profile_candidates(profile: dict, messages: list) -> list[dict]`（每项恰 3 键 `field`/`value`/`evidence`）
  - `find_evidence_snippet(messages, field, value, max_len=EVIDENCE_MAX_LEN) -> str`
  - `list_memories(user_id: str) -> list[dict]`（`Memory` 9 键，按 `MEMORY_FIELDS` 顺序）
  - `list_candidates(user_id: str, session_id: str | None = None) -> list[dict]`（`Candidate` 11 键，仅 pending 且候选值 != 当前记忆值，按 `MEMORY_FIELDS` 顺序）
  - `refresh_candidates(user: dict, session_id: str, *, now=None) -> list[dict]`（会话不存在/越权抛 `NotFoundError`，参数非法抛 `ValueError`）
  - `act_on_candidate(user_id: str, candidate_id: str, action: str, *, value=_UNSET, now=None) -> dict`（返回 `{"candidate":..., "memory":...}`；非法值/动作抛 `ValueError`，不存在/越权抛 `NotFoundError`）
  - US2 追加：`update_memory(user_id: str, memory_id: str, value, *, now=None) -> dict`、`delete_memory(user_id: str, memory_id: str) -> bool`、`clear_memories(user_id: str) -> int`

路由层（`app/routers/memories.py`）：`router`（`APIRouter(prefix="/api/memories", tags=["memories"])`）、`_memory_limiter`、`reset_memory_limiter()`；所有路由 `user = Depends(require_user)`。HTTP 测试统一用 `app.dependency_overrides[app.routers.deps.current_user_optional]` 控制登录/匿名（FastAPI 子依赖覆盖对 `require_user` 同样生效：override 返回 None → `require_user` 抛 401；override 返回 `{"id":"uA","email":"a@x.com","nickname":"A"}` → 登录成功）；测试结束清理 override。构造会话用 `save_session(conv, user_id=...)`（先看 `app/services/conversation/store.py` 的 `save_session` 与 `models.Conversation` 构造字段：设 `conv.profile` dict、`conv.messages` 为 `[{"role":"user","content":"..."}]`、`conv.session_id`、`conv.turn`、`conv.ready`），写入的是 `tmp_db` 临时库。

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 确认 009 提交后的基线绿并记录快照；只读不改代码。

- [X] T001 运行离线基线 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` 确认 0 failed（预期 1790 passed，记录真实 passed 数与耗时；日志写 `[LOCAL_TMP]/opencode/memory-baseline/`）；运行前后确认 `data/wtt.db`（含 `-wal`/`-shm`）不存在；只读确认 `app.services.conversation` 公开导出 `load_session_for_actor` 与 `save_session`（报告文件:行号），不改任何文件。约束引用 contracts K7。
- [X] T002 [P] 只读记录变更前快照：`git rev-parse HEAD`（预期 `ec84754`）与 `git diff --name-only`（预期 tracked 全空；未跟踪的 010 规格/plan 文件属正常并记录清单）、`git show HEAD:tests/baseline/openapi-baseline.json` SHA256 与 path 数（预期 44）、`pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_api.py -o addopts="" -q` 当前 passed 数、Python 计算并报告 7 个前端禁改文件原始 SHA256（`web/src/me.js`、`app/static/me.js`、`web/src/me.css`、`app/static/me.css`、`web/src/style.css`、`web/src/app.js`、`app/static/app.js`）供后续「零字节改动」核对、`web/*.html` 7 入口集合。约束引用 contracts K6/K7。

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: 设计规范/决策/`.env.example`、1 个配置常量、2 张表 DDL（写域互不重叠）；完成后再进 US1 测试先行。

- [X] T003 [P] 编写设计规范 `docs/design/DESIGN-long-term-memory.md`（覆盖 K1–K7：4 字段与两个枚举、列表长度/数量上限、35 个敏感词双闸与「列表项敏感→整字段跳过」、非枚举标量跳过不猜、按字段一条候选/记忆、两表 DDL 与列约束、`pending/accepted/rejected` 状态机与同值跳过/拒绝不复活/异值更新候选、幂等与 `updated_at` 不变规则、来源追溯与 `evidence` ≤60 字、7 操作/4 path 的精确响应键与 401/400/404/429 顺序、前端 6 纯函数与两份 `me.html` 固定节点、时间/会话边界与非目标）；在 `docs/README.md` 设计文档表加一行 `design/DESIGN-long-term-memory.md`；在 `docs/decisions.md` 末尾按「决策/为什么/被否」追加 `D-014 长期记忆采用候选确认制 + 四字段有界值域 + 按主体独立建表`（被否：自动注入 `sessions.profile`、全字段包括一次性参数都记、自由文本 `pace`/`companions` 不归一、前端 localStorage 存记忆、LLM 抽取候选、回写会话画像）；在 `.env.example` 追加 `MEMORY_RATE_USER_PER_MIN=60`（带中文注释示例，无密钥）。只写这 4 个文件。约束引用 `data-model.md` §1 `Config.MEMORY_RATE_USER_PER_MIN`、§2 `CandidateRow.status`、`MemoryRow.field`，contracts K1–K7。
- [X] T004 [P] 在 `app/core/config.py` additive 追加 1 个常量 `MEMORY_RATE_USER_PER_MIN = int(os.environ.get("MEMORY_RATE_USER_PER_MIN", "60"))`（不改任何既有常量与 `_load_env`）。验证：`.venv/Scripts/python.exe -c` 断言 `isinstance(config.MEMORY_RATE_USER_PER_MIN, int)` 且源码含默认值 `"60"`（只打印类型名）；`git diff --numstat -- app/core/config.py` 0 删除行。只改 `app/core/config.py`。约束引用 `data-model.md` §1 `Config.MEMORY_RATE_USER_PER_MIN`。
- [X] T005 [P] 在 `app/core/db.py` 的 `SCHEMA` 三引号字符串末尾（`source_feedback` 段之后、闭合 `"""` 之前）追加 data-model §2 的两段 `CREATE TABLE IF NOT EXISTS memory_candidates (...)` 与 `CREATE TABLE IF NOT EXISTS long_term_memories (...)`（严格含列名、默认值与两个 `UNIQUE` 约束）；不改 `_migrate`/`INDEXES_AFTER_MIGRATE`/既有表。验证：用 `tempfile` 临时目录库 `sqlite3` 直接 `executescript(SCHEMA)` 两次（**严禁调用会建真实 `data/wtt.db` 的 `init_db()`**）断言两表物理列数正确（`memory_candidates` 9 列、`long_term_memories` 8 列）、默认值正确、重复 `UNIQUE` 键触发 `IntegrityError`（打印 `MEM_DDL_OK`）；`git diff --numstat` 0 删除行；`data/wtt.db` 不存在。只改 `app/core/db.py`。约束引用 `data-model.md` §2 `CandidateRow.id`、`CandidateRow.user_id`、`CandidateRow.session_id`、`CandidateRow.field`、`CandidateRow.value`、`CandidateRow.evidence`、`CandidateRow.status`、`CandidateRow.created_at`、`CandidateRow.decided_at`、`MemoryRow.id`、`MemoryRow.user_id`、`MemoryRow.field`、`MemoryRow.value`、`MemoryRow.source_session_id`、`MemoryRow.evidence`、`MemoryRow.created_at`、`MemoryRow.updated_at`，contracts K3。

---

## Phase 3: User Story 1 - 从会话提取记忆候选并确认/编辑确认/拒绝 (Priority: P1) 🎯 MVP

**Goal**: 交付 `long_term_memory.py` 的候选规则、敏感双闸、候选状态机与确认写入记忆，以及 `GET /api/memories`、`GET /api/memories/candidates`、`POST /api/memories/candidates`、`POST /api/memories/candidates/{cid}` 四个 HTTP 操作（OpenAPI 3 个新 path key）。

**Independent Test**: `tests/test_long_term_memory.py` 与 `tests/test_memory_api.py` 全绿：稳定字段才出候选、一次性/占位/非枚举/敏感不出候选、确认才写记忆、同值幂等、异值「更新候选」确认前不覆盖、拒绝不写且不复活、`evidence` ≤60 字、响应精确键集合、参数 400 零写库、越权会话/候选 404、写限流 429。

### Tests for US1 (write FIRST, expect FAIL)

- [X] T006 [P] [US1] 创建预期失败的 `tests/test_long_term_memory.py`（顶层用 `_svc()` + `importlib.import_module("app.services.long_term_memory")` 延迟导入；用 `tmp_db` 临时库，fixture monkeypatch `MEMORY_RATE_USER_PER_MIN=60`；假时钟 `t0=datetime(2026,12,26,15,0,0)` 注入 `now=` 不 sleep；禁止 `assert not hasattr` 占位；严禁调指向真实路径的 `init_db()`；全程断言真实 `Path("data/wtt.db")` 不存在）：
  - 纯校验 `validate_memory_value` / `is_sensitive` / `format_value_text`：`pace` 三枚举通过且 strip、`"慢"`/`"飞快"`/非 str 抛 `ValueError`；`companions` 五枚举通过、`"和爸妈"`/`""` 抛 `ValueError`；未知 `field` 抛 `ValueError`；列表去重保序、占位项（`"未知"`/`""`）跳过、空结果抛 `ValueError`、单项 61 字或含敏感词抛 `ValueError`、超 30 项抛 `ValueError`、传字符串而非 list 抛 `ValueError`；`is_sensitive` 对「身份证」「银行卡」「佛教」「性取向」True、对「古建筑」「咖啡馆」「博物馆」False（验证 35 词常量长度 `==35` 且含指定词）；`format_value_text` 列表顿号连接/标量原样。
  - `extract_profile_candidates` 与 `find_evidence_snippet`：构造含 4 稳定字段 + `destination`/`origin`/`hours`/`primary`/`secondary`/`must_see`/`summary` + 占位值画像 → 返回 list 每项恰 3 键 `field`/`value`/`evidence` 且只含合法稳定字段（非枚举 `pace="慢"` 被跳过；含敏感项的列表字段被整字段跳过）；`evidence` ≤60 字（构造 >100 字用户消息确认截断 ≤60）；`find_evidence_snippet` 只匹配 `role=="user"` 的消息（assistant 消息不算）。
  - 候选状态机（`tmp_db` + `save_session` 造属于 `uA` 的会话 S1、属于 `uB` 的会话 SB）：`refresh_candidates({"id":"uA"}, S1, now=t0)` 返回 pending `Candidate`（11 键齐全、`kind=="new"`、`session_id==S1`），未确认时临时库 `long_term_memories` 行数为 0；`act_on_candidate` `action="confirm"`（不传 `value`）→ 写入记忆、候选 `status=="accepted"`、`memory` 非 None；同参数重复确认 → 不新增记忆行、`updated_at` 不变；`act_on_candidate` `action="reject"` → `memory is None`、记忆表不变、再次 `refresh_candidates` 同会话该同值候选不再出现在结果中；同会话画像改为新值后可重新生成候选（同值规则精确到值）；异值新会话 S2 `refresh_candidates` → 该字段 `kind=="update"`，未确认时 `list_memories` 仍是旧值，确认后变新值且该字段记忆仍 1 条；`refresh_candidates({"id":"uA"}, SB)`（他人会话）与不存在的 session → 抛 `NotFoundError`；`session_id` 空/超 100 字 → `ValueError`；`act_on_candidate` 带显式 `value=None` 或非法枚举值或敏感值 → `ValueError` 且记忆与候选状态均未改变；越权 `candidate_id`（属 uB）→ `NotFoundError`；`action="bogus"` → `ValueError`；`list_candidates` 只返回 pending 且值 != 当前记忆值、按 `MEMORY_FIELDS` 顺序。
  约束引用 `data-model.md` §2/§3/§4/§5 `CandidateRow.value`、`CandidateRow.status`、`CandidateRow.evidence`、`CandidateRow.created_at`、`CandidateRow.decided_at`、`Candidate.id`、`Candidate.session_id`、`Candidate.field`、`Candidate.field_label`、`Candidate.value`、`Candidate.value_text`、`Candidate.kind`、`Candidate.evidence`、`Candidate.status`、`Candidate.created_at`、`Candidate.decided_at`、`Memory.id`、`Memory.value`、`Memory.created_at`、`Memory.updated_at`、`Memory.source_session_id`、`Memory.evidence`，contracts K1–K3、K5。

- [X] T007 [P] [US1] 创建预期失败的 `tests/test_memory_api.py`（函数前缀统一 `test_mapi_` 便于分组与后续 US3 `test_guard_` 区分；用 `tmp_db` 临时库 + FastAPI `TestClient` + `app.dependency_overrides[current_user_optional]` 注入登录用户并在 teardown 清理；fixture monkeypatch `MEMORY_RATE_USER_PER_MIN=60` 并调 `reset_memory_limiter`（用 `getattr` 容错）；禁止 `assert not hasattr` 占位）：
  - 未登录（override 返回 None）调 4 个 US1 操作 → 全 **401**（`detail` 可读中文）。
  - `POST /api/memories/candidates`：合法 `{session_id: S1}` → 200 `{"ok","items"}` 精确 2 键、候选项 11 键；缺 `session_id`/`session_id=""`/`session_id` 101 字/非字符串、非 JSON body、JSON 数组 body → **400** 且临时库候选与记忆行数均不变；他人会话 SB → **404**。
  - `GET /api/memories/candidates`（可选 query `session_id`）→ 200 `{"ok","items"}` 只含当前主体 pending；query `session_id` >100 字 → **400**；不受写限流影响（限流触发后仍 200）。
  - `POST /api/memories/candidates/{cid}`：`{"action":"confirm"}`、`{"action":"confirm","value":...}`、`{"action":"reject"}` → 200 精确 3 键 `ok/candidate/memory`（confirm 时 `memory` 为 9 键 dict、reject 时 `memory is None`）；非法 `action`、缺 `action`、`value=None` 显式传、非法值 → **400** 且行数/值不变；不存在 `cid` 或他人 `cid` → 统一 **404**（两者 `detail` 字符串相同，防探测）；body 里伪造 `user_id` 被忽略（归属仍取登录身份）。
  - `GET /api/memories` → 200 `{"ok","items"}` 只含本人记忆、每项 9 键；未确认前 `items==[]`。
  - 写限流：monkeypatch `MEMORY_RATE_USER_PER_MIN=1` + `reset_memory_limiter()` → 第 1 次 POST 成功、第 2 次 POST 返回 **429** 且数据未新增/未改，两个 GET 仍 **200**。
  约束引用 `data-model.md` §5/§6 `Candidate.*`、`Memory.*` 11/9 键及 contracts K3、K4（列与状态 400/401/404/429 口径）。

### Implementation for US1

- [X] T008 [US1] 新建 `app/services/long_term_memory.py` 实现 US1 部分（严格按上方冻结常量/异常/签名；`db.connect()` 连接 + `_ensure_tables(conn)` 用 `CREATE TABLE IF NOT EXISTS` 执行两表 DDL 兜底；所有 SQL 强制 `user_id=?`；会话加载只调公开 `load_session_for_actor`；值域/35 个敏感词/证据 ≤60 字/状态机与幂等规则按 data-model §3–§5；`now` 默认 `datetime.now()`、ISO 用 `isoformat(timespec="seconds")`；`value` 用 `json.dumps(..., ensure_ascii=False)` 存 JSON 文本）。不实现 US2 的 `update_memory`/`delete_memory`/`clear_memories`。使 `pytest tests/test_long_term_memory.py -o addopts="" -q` 全绿（不改测试）。只改 `app/services/long_term_memory.py`。约束引用 `data-model.md` §1–§5 全部 `CandidateRow.*`/`MemoryRow.*`/`Candidate.*`/`Memory.*` 字段，contracts K1–K3、K5。

- [X] T009 [US1] 新建 `app/routers/memories.py`（`APIRouter(prefix="/api/memories", tags=["memories"])`，含 `_memory_limiter`/`reset_memory_limiter()` 与 US1 的 4 个操作：`GET /api/memories`、`GET /api/memories/candidates`、`POST /api/memories/candidates`、`POST /api/memories/candidates/{cid}`）并在 `app/main.py` 注册（import 区加 memories 导入 + `app.include_router` 元组末尾加 `memories.router`，**`main.py` 仅 +2 行**）。路由顺序先 `/candidates` 再预留 `/{mid}`；执行顺序：`Depends(require_user)`（401）→ 写操作限流（429 零写库）→ 手动解析 JSON（非 JSON/非 dict 400）→ 参数类型/服务校验（`ValueError`→400，`NotFoundError`→404 模糊 detail：会话「会话不存在」、候选「记录不存在」）→ 精确键响应。不写 `events`、不打日志原文、不 import LLM。使 `pytest tests/test_memory_api.py -o addopts="" -q` 全绿（`test_openapi_contract.py`/`test_evidence_api.py` 的 paths 比较在 US2 路由齐后由 T015 关闭，本步若失败记录为预期中间态不改测试）。写域 2 文件：`app/routers/memories.py`、`app/main.py`。约束引用 `data-model.md` §6 响应键/错误码与 contracts K4、K7。

---

## Phase 4: User Story 2 - 查看、编辑、删除、清空长期记忆与前端「我的」页落点 (Priority: P2)

**Goal**: 追加记忆编辑/删除/清空能力与对应 HTTP 操作（凑齐 4 个新 path key / 6 operation），更新 baseline，并在现有「我的」页第 5 个 tab 挂载管理 UI（不改 `me.js`）。

**Independent Test**: `tests/test_memory_manage.py`、`web/tests/memory-panel.test.js`、`tests/test_memory_frontend.py`、`tests/test_openapi_contract.py` 全绿；旧测试 `test_memory_api.py`、`test_long_term_memory.py` 原样全绿；编辑保留来源与 `created_at`、删除不留原文、清空幂等。

### Tests for US2 (write FIRST, expect FAIL；3 个新测试文件互不重叠)

- [X] T010 [P] [US2] 创建预期失败的 `tests/test_memory_manage.py`（函数前缀 `test_svc_*` 测服务、`test_api_*` 测 HTTP，便于 `-k` 分步；`tmp_db` 临时库 + 先经 US1 确认几条记忆作为前置数据；override `current_user_optional` 注入登录身份）：
  - `test_svc_*`：服务 `update_memory` 合法新值后 `value` 更新、`source_session_id`/`evidence`/`created_at` 不变、`updated_at` 更新；编辑为与现值相同值时 `updated_at` 不变；非法值或含敏感词抛 `ValueError` 且原值不变；编辑他人/不存在 `memory_id` 抛 `NotFoundError`；`delete_memory` 删除本人返回 True、再次删除返回 False、越权删除他人返回 False 且他人数据未删（直接查 DB 确认内容原文已不在表中）；`clear_memories` 清空本人返回条数 N、再调返回 `0`、不影响其他用户。
  - `test_api_*`：`PUT /api/memories/{mid}` 200 响应恰 2 键 `ok/memory`（9 键 Memory）；`DELETE /api/memories/{mid}` 200 恰 2 键 `ok/deleted`（`deleted==1`）；`DELETE /api/memories` 200 恰 2 键 `ok/cleared`（整数条数）；400（非 JSON/非 dict/缺 `"value"` 键/`value` 非法或敏感）零写库；404（不存在/他人 id 统一 detail「记录不存在」）；401（未登录）；429（限流阈值调 1 后第 2 个写请求被拒且未删除/未修改数据）；追溯完整性：每条 `Memory` 的 `source_session_id` 与 `evidence` 非空（构造有原话会话时）、`created_at`/`updated_at` 合法 ISO；直接 `list_memories` 在来源会话不存在时仍能正常返回不报错。全程 `data/wtt.db` 不存在。
  约束引用 `data-model.md` §2.2/§5/§6 `MemoryRow.value`、`MemoryRow.source_session_id`、`MemoryRow.evidence`、`MemoryRow.created_at`、`MemoryRow.updated_at`、`Memory.id`、`Memory.field`、`Memory.field_label`、`Memory.value`、`Memory.value_text`、`Memory.source_session_id`、`Memory.evidence`、`Memory.created_at`、`Memory.updated_at`，contracts K3、K4。

- [X] T011 [P] [US2] 创建预期失败的 `web/tests/memory-panel.test.js`（`node:test` + `assert/strict`；`import * as mod from '../src/memory-panel.js'` 在 Node 下 import 不报错、不触发 fetch——测试可 stub `globalThis.fetch` 计数断言模块加载时 fetch 次数为 0；≥10 个 `test()`）：
  - 6 个导出存在且为函数：`escapeHtml`、`memoryFieldLabel`、`formatProvenance`、`renderMemoryItem`、`renderCandidateItem`、`parseMemoryInputValue`。
  - `escapeHtml`：`&<>"'` 五字符转义且不重复转义 `&amp;`；`null`/`undefined` → `""`；数字转字符串。
  - `memoryFieldLabel`：4 字段中文精确映射、未知回退；`parseMemoryInputValue`：列表字段（`interests`）对 `"古建筑， 咖啡馆、美食"` 返回 `["古建筑","咖啡馆","美食"]`、空段过滤；标量（`pace`）对 `" 适中 "` 返回 `"适中"`。
  - `formatProvenance`：返回纯文本含来源会话 id（如 `ses_123`）与时间，传入含 `<img` 的证据/来源字段时不转义也不执行（纯文本由 render 转义）；`renderMemoryItem` 含字段 label、`value_text`、来源会话 id、`data-mem-edit` 与 `data-mem-id`、`data-mem-del` 属性；`renderCandidateItem` 在 `kind:"update"` 时含「更新偏好」，含 `data-cand-act="confirm"` 与 `data-cand-act="reject"` 及 `data-cand-id`；两者对 `value_text`/`evidence`/`field_label`/id 中的 `<script>alert(1)</script>`、`<img src=x onerror=1>`、`"><img` 全部转义（断言输出不含 `<script>` 和 `<img ` 子串、属性不被引号逃逸）；空 `evidence` 不输出 `undefined`/`null` 字样。
  约束引用 contracts K6、`data-model.md` §7.1。

- [X] T012 [P] [US2] 创建预期失败的 `tests/test_memory_frontend.py`（读文件文本断言，纯静态）：两份 `me.html`（`web/me.html`、`app/templates/me.html`）均含 `data-pane="longterm"`、`id="pane-longterm"`（且含 `class="pane hidden"`）、固定节点 ID（`ltm-candidates`、`ltm-list`、`ltm-session-input`、`ltm-btn-extract`、`ltm-btn-clear-all`、`ltm-msg`）、`memory-panel.css` 与 `memory-panel.js` 引用，且 `memory-panel.js` 的 `<script>` 位置在 `me.js` 的 `<script>` 之后（用 `text.index` 比较索引大小）；模板版含 `?v={{ ASSET_V }}`；4 个新前端文件（`web/src/memory-panel.js`、`web/src/memory-panel.css`、`app/static/memory-panel.js`、`app/static/memory-panel.css`）存在且非空，`web/src/memory-panel.js` 对 6 函数名含 `export`、两文件含 `/api/memories`；静态守卫：`web/src/me.js`、`app/static/me.js`、`web/src/me.css`、`app/static/me.css` 不含 `memory-panel`/`ltm-` 字样，7 个入口 `web/*.html` 集合不变。当前未实现 → collect 0 error、全 failed。只新建 `tests/test_memory_frontend.py`。约束引用 contracts K6。

### Implementation for US2

- [X] T013 [US2] 在 `app/services/long_term_memory.py` **末尾追加** `update_memory`、`delete_memory`、`clear_memories`（严格按 data-model §5：先 SELECT `WHERE id=? AND user_id=?` 不存在抛 `NotFoundError`；先 `validate_memory_value` 后写库；值不变不改 `updated_at`；更新保留 `source_session_id`/`evidence`/`created_at`；删除 `DELETE ... WHERE id=? AND user_id=?` 用 `rowcount` 返回 bool；清空返回删除条数 int；不打印原文、不改其他表）。使 `pytest tests/test_memory_manage.py -k test_svc_ -o addopts="" -q` 全绿，且 `test_long_term_memory.py` 仍全绿。只改 `app/services/long_term_memory.py`。约束引用 `data-model.md` §5 `MemoryRow.value`、`MemoryRow.source_session_id`、`MemoryRow.evidence`、`MemoryRow.created_at`、`MemoryRow.updated_at`、contracts K3。

- [X] T014 [US2] 在 `app/routers/memories.py` **末尾追加** `PUT /api/memories/{mid}`、`DELETE /api/memories/{mid}`、`DELETE /api/memories` 三个路由（**定义顺序放在已有的具体路径之后没问题——确认文件内 `/candidates` 与 `/candidates/{cid}` 在前或方法不同无冲突**；3 个写操作先过 `_memory_limiter.allow(user["id"])` 超限 429 零写库；PUT 手动解析 JSON 且必须含 `"value"` 键，调 `update_memory`（`ValueError`→400，`NotFoundError`→404 `detail="记录不存在"`）；DELETE `{mid}` 调 `delete_memory` 返回 False → 404 同模糊 detail，成功 `{"ok": True, "deleted": 1}`；`DELETE /api/memories` 调 `clear_memories` 返回 `{"ok": True, "cleared": n}`；不打印原文）。写域仅 `app/routers/memories.py`。使 `pytest tests/test_memory_manage.py tests/test_memory_api.py -o addopts="" -q` 全绿。约束引用 `data-model.md` §6 错误码与响应键、contracts K4。

- [X] T015 [P] [US2] 有意 additive 更新 `tests/baseline/openapi-baseline.json`：仅新增 4 个 path key（`/api/memories` 含 `get`+`delete`、`/api/memories/candidates` 含 `get`+`post`、`/api/memories/candidates/{cid}` 含 `post`、`/api/memories/{mid}` 含 `put`+`delete`，取当前 `app.main:app.openapi()` 真实节点）；用 Python 对 `git show HEAD:tests/baseline/openapi-baseline.json` 深度比对：`len(added_paths)==4` 且集合恰这 4 个、`removed_paths==[]`、其余 44 个 paths 与 `components` 完全相等（无新增 requestBody/components schema）。不改测试源码。使 `pytest tests/test_openapi_contract.py tests/test_evidence_api.py -o addopts="" -q` 全绿。只改 `tests/baseline/openapi-baseline.json`。约束引用 contracts K4、K7。

- [X] T016 [P] [US2] 实现前端 `memory-panel` 模块与两份 `me.html` 挂载（写域 6 文件）：新建 `web/src/memory-panel.js`（ESM 导出 6 纯函数 + `if (typeof document !== "undefined")` 内挂载 DOM 交互；任何顶层代码不访问 `document`/`localStorage`/`fetch`，Node import 零副作用）、`web/src/memory-panel.css`、`app/static/memory-panel.js`（IIFE 同名 6 函数与相同交互，不污染全局）、`app/static/memory-panel.css`（CSS 与 Vite 版一致、类前缀 `.ltm-`）；`web/me.html` 与 `app/templates/me.html` 按 data-model §7.2 各加规定的 4 处（CSS link、`.me-tab[data-pane="longterm"]` 按钮、`section#pane-longterm.pane.hidden` 完整节点块、末尾在 `me.js` script 后的 script 标签），其余行不动。
  交互细节按 data-model §7.3：切到「长期记忆」tab 时加载 `GET /api/memories` + `GET /api/memories/candidates` 渲染（401 显示「请先登录」、失败显示可读 `detail`）；「从会话提取偏好候选」按钮当 `#ltm-session-input` trim 为空时只在 `#ltm-msg` 提示「请先输入会话 ID」不发请求，非空则 `POST /api/memories/candidates`；候选行含一个可编辑输入框（预填候选文本，用户可直接点「记住」——若用户修改过输入框内容则附带 `value: parseMemoryInputValue(field, text)`，未修改则不带 `value`）调 `POST /api/memories/candidates/{cid}`；「不用了」发 `{action:"reject"}`；记忆行编辑输入框 → `PUT /api/memories/{mid}` body `{value: parseMemoryInputValue(...)}`；删除 → `DELETE /api/memories/{mid}`；清空全部 → `DELETE /api/memories`；每次成功后重新拉取两个列表刷新；事件委托挂在 `#pane-longterm` 且只绑一次；渲染只使用 `renderMemoryItem`/`renderCandidateItem`（已全转义）+ 结构标签；fetch 带 `credentials:'include'`。使 `node --test web/tests/memory-panel.test.js` 与 `pytest tests/test_memory_frontend.py tests/test_frontend_contract.py -o addopts="" -q` 全绿。约束引用 contracts K6/K7、`data-model.md` §7。

---

## Phase 5: User Story 3 - 隔离、敏感、隐私与契约边界守卫审计 (Priority: P3)

**Goal**: 跨切面守卫测试（仅末尾追加到 010 新建的两个测试文件，不改已有行，附前缀 SHA256 自证）锁死越权 401/404、敏感双闸、事件表/日志/会话画像零污染；预期直接全绿，失败退回对应实现返工（≤2 轮）。

**Independent Test**: `pytest tests/test_memory_api.py`（含追加 `test_guard_*`）与 `node --test web/tests/memory-panel.test.js` 全绿。

- [X] T017 [P] [US3] 在 `tests/test_memory_api.py` **末尾追加**（函数前缀 `test_guard_*`，不改已有行）守卫测试（`tmp_db` 临时库）：
  - `test_guard_unauth_all_ops_401`：override 返回 None（匿名）对全部 **7 个操作**（含 US2 的 PUT/DELETE）发请求 → 全 **401**；调用前后 `memory_candidates` 与 `long_term_memories` 行数均不变（匿名零持久化）。
  - `test_guard_cross_user_isolation_and_forge`：用户 A 造会话 S_A、用户 B 造会话 S_B 并各确认一条记忆与一条待确认候选；A 用 B 的 `session_id` 调提取 → 404（detail「会话不存在」）；A 用 B 的 `cid`/`mid` 依次 confirm/reject/PUT/DELETE → 全 404（`detail` 完全一致「记录不存在」，确认不可区分存在性）；A 在 body/query 塞 `user_id` 为 B → 被忽略，B 的记忆与候选行数、值完全未变。
  - `test_guard_sensitive_never_stored`：画像 `interests` 含敏感词 → 提取候选不含该字段；直接对正常候选 `confirm` 传敏感 `value` 或 `PUT` 敏感 `value`（至少 6 个敏感词样例参数化）→ 全 400 且库中无任何敏感串；正常「古建筑」「博物馆」仍可正常存为记忆。
  - `test_guard_no_events_log_profile_pollution`：用 `caplog` 捕获日志、读 `events` 表前后行数与 `sessions.profile` 文本前后快照 → 完成一轮「提取候选 → 确认 → 编辑 → 删除 → 清空」后，`events` 行数不变、`sessions.profile` 字节不变、`caplog.text` 不含记忆值与 `evidence` 原文；`evidence` 字段本身在任何返回中长度 ≤60；`source_feedback`/`evidence_records` 表不被触碰（行数不变）。
  - 全程断言真实 `Path("data/wtt.db")` 不存在。约束引用 contracts K2–K5、K7、`data-model.md` §2–§6。

- [X] T018 [P] [US3] 在 `web/tests/memory-panel.test.js` **末尾追加**（不改已有行，前缀 SHA256 自证；≥2 个 `test()`）XSS 与属性注入守卫：构造恶意 `Memory` 与 `Candidate` 对象（`field_label`、`value_text`、`evidence`、`id`、`source_session_id`/`session_id` 全部塞入 `<script>alert(1)</script>`、`"><img src=x onerror=alert(1)>`、`javascript:alert(1)`）→ `renderMemoryItem`/`renderCandidateItem` 输出不含 `<script>`、不含 `<img src=`、不含未转义的 `onerror=` 执行上下文（检查属性值均经 `&quot;` 转义）、`data-*` id 属性解析回正确转义值；`parseMemoryInputValue` 对非字符串输入（数字/null）不抛异常。约束引用 contracts K6、`data-model.md` §7.1。

---

## Phase 6: Polish & Cross-Cutting

- [X] T019 [P] 全量离线回归 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` 全绿（0 failed，记录 passed 数、耗时、exit code；日志写 `[LOCAL_TMP]/opencode/memory-polish/`）；运行前后 `data/wtt.db` 不存在；顺带用 `pytest --collect-only -o addopts="" -q` 统计 4 个 010 新后端测试文件的收集数并落 Temp 供证据引用（只读源码不改文件）。约束引用 spec SC-007、contracts K7。
- [X] T020 [P] 前端测试与构建：`node --test web/tests/memory-panel.test.js web/tests/evidence.test.js web/tests/source-feedback.test.js web/tests/evidence-search.test.js web/tests/walks.test.js` 全过；`Push-Location web; pnpm build; Pop-Location` 退出码 0，用 Python 扫描 `web/dist` 产物确认含 `/api/memories` 与 `/api/memories/candidates` 字符串并核对 dist 7 个入口 HTML 齐全（不打印 bundle 内容）；核对 7 个禁改文件（两份 `me.js`、两份 `me.css`、`web/src/style.css`、两份 `app.js`）与 T002 记录的原始 SHA256 完全一致（逐字节零改动）。约束引用 contracts K6、K7。
- [X] T021 [P] 契约测试与 baseline 终检：`pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_api.py tests/test_memory_frontend.py tests/test_source_search_frontend.py tests/test_source_feedback_frontend.py -o addopts="" -q` 全绿（另跑 `tests/ -k "corrections or known_info"` 确认 005 回归全绿）；Python 深度比对 `tests/baseline/openapi-baseline.json` 与 `git show HEAD:tests/baseline/openapi-baseline.json`：`len(added_paths)==4` 且集合恰 `/api/memories`、`/api/memories/candidates`、`/api/memories/candidates/{cid}`、`/api/memories/{mid}`，`removed_paths==[]`、其余 44 paths 与 `components` 完全相等，打印 `DEEP_COMPARE_PASS=True`（脚本与日志落 `Temp/opencode/memory-polish-contract/`）。约束引用 contracts K4、K7。
- [X] T022 写域复核与证据归档：只读核对 tracked 修改恰为允许清单 9 个（`app/core/config.py`、`app/core/db.py`、`app/main.py`、`web/me.html`、`app/templates/me.html`、`docs/README.md`、`docs/decisions.md`、`.env.example`、`tests/baseline/openapi-baseline.json`）；新增文件为允许清单（`app/services/long_term_memory.py`、`app/routers/memories.py`、`docs/design/DESIGN-long-term-memory.md`、4 个 010 新 pytest 文件、`web/src/memory-panel.js`、`web/src/memory-panel.css`、`app/static/memory-panel.js`、`app/static/memory-panel.css`、`web/tests/memory-panel.test.js`、`specs/010-memory-candidates/**`）；禁改清单 diff 全空（两份 `me.js`、两份 `me.css`、`app.js`×2、`style.css`、两份 `chat.html`、`me.py`、`routers/evidence.py`、`routers/chat.py`、`services/evidence.py`、`services/source_feedback.py`、`orchestrator.py`、`policies.py`、`guidance.py`、`profile.py`、`corrections.py`、`agent_runtime.py`、`recommend.py`、`itinerary*.py`、`simulation/*`、`wtt_core/`、所有既有测试文件）；新建 `specs/010-memory-candidates/validation-evidence.md` 恰好 7 个 `## ` 小节标题（无 `### `）：`## 1. 基线与最终测试结果`、`## 2. 候选规则与确认状态机`、`## 3. 记忆管理与来源追溯`、`## 4. 隔离鉴权与敏感保护`、`## 5. 隐私边界与前端契约`、`## 6. 公开契约与基线比对`、`## 7. 已知局限与非目标`（数字用 T019–T021 真实日志不编造；§7 如实写：非标准枚举标量（如 `pace="慢"`）候选被保守跳过；长期记忆不自动注入 `/api/chat`/`agent_runtime`/推荐/行程（011 才做读取）；未做真实浏览器 E2E（Node 纯函数 + API + 静态契约覆盖）；来源会话删除后无自动同步清理（`source_session_id` 仍保留可追溯原会话 id）；敏感关键词列表为保守词表非语义模型；匿名不可用）。只写 `specs/010-memory-candidates/validation-evidence.md`。约束引用 spec SC-001–SC-007、quickstart §2–§4。

---

## Dependencies & Execution Order

### Phase & Wave Dependencies

- **Wave 1（并行）**：T001（基线全量只读）∥ T002（只读快照）∥ T003（文档/D-014/`.env.example`）；T001 跑完前不动 `config.py`/`db.py`。
- **Wave 2（并行）**：T004（`config.py`）∥ T005（`db.py` DDL）∥ T006（US1 服务测试先行）∥ T007（US1 API 测试先行）——4 个文件写域互不重叠；T006/T007 各自只跑本文件验证红灯。
- **Wave 3（US1 串行实现）**：T008（`long_term_memory.py` US1 服务）→ T009（`memories.py` + `main.py` 2 行注册）→ **R1 reviewer 只读审 US1（T001–T009）**。R1 若打回，返工只改 `long_term_memory.py`/`memories.py`/`main.py` 实现。
- **Wave 4（US2 测试先行 + 实现）**：R1 通过后，T010（`test_memory_manage.py`）∥ T011（node 测试）∥ T012（前端静态测试）并行 → **T013**（`long_term_memory.py` 末尾追加 CRUD）→ **T014**（`memories.py` 末尾追加 3 路由）→ **T015 ∥ T016**（T015 baseline JSON 与 T016 前端 6 文件写域零重叠可并行）→ **R2 reviewer 只读审 US2（T010–T016）**。
  - 流水线提速选项（可选）：R1 只读验收期间可先并行跑 Wave 4 的 3 个**测试先行新文件**（T010 ∥ T011 ∥ T012，均只新建测试文件、与 R1 只读范围无写冲突，且函数签名已冻结）；由 orchestrator 在批准的波次表里明确，默认可照此流水线推进。
- **Wave 5（US3 守卫）**：R2 通过后，T017 ∥ T018（两个不同测试文件仅末尾追加，可并行）→ **R3 reviewer 只读审 US3 安全边界（T017–T018 及隔离/敏感/隐私链路）**。
- **Wave 6（Polish）**：R3 通过后，T019 ∥ T020 ∥ T021（三只读验证并行）→ T022（写域复核 + 证据文档）→ **R4 终验 reviewer**（通过后才勾 T019–T022 并收口；不自行 commit/push）。

### User Story Dependencies

- **US1（P1）**：只依赖 Foundational；独立交付「提取候选 → 确认/编辑确认/拒绝 → 查看记忆」MVP 闭环。
- **US2（P2）**：依赖 US1（有已确认的记忆可管理）；管理 CRUD 与前端 UI 可独立用 US1 产物测试。
- **US3（P3）**：依赖 US1/US2 实现完成（跨 7 个操作做隔离/敏感/隐私审计）。

### Parallel Opportunities

- 明确可 `[P]`：T001∥T002∥T003；T004∥T005∥T006∥T007；T010∥T011∥T012（R1 只读审期间也可并行）；T015∥T016；T017∥T018；T019∥T020∥T021。
- 同文件严格串行：`long_term_memory.py`（T008 → T013）、`memories.py`（T009 → T014）、`tests/test_memory_api.py`（T007 → T017 仅末尾追加）、`web/tests/memory-panel.test.js`（T011 → T018 仅末尾追加）、`main.py`（只在 T009 改）。

## Parallel Example

```text
W1: T001 基线全量 ∥ T002 快照 ∥ T003 设计文档/D-014/.env.example
W2: T004 config ∥ T005 两表 DDL ∥ T006 US1 服务测试红 ∥ T007 US1 API 测试红
W3: T008 服务 US1 → T009 路由 US1 + main 2 行 → R1（只读）
    （流水线可同时做 W4 测试先行：T010 ∥ T011 ∥ T012）
W4: T013 CRUD 追加 → T014 3 个写路由追加 → T015 baseline(+4 path) ∥ T016 前端 6 文件 → R2
W5: T017 后端守卫(末尾追加) ∥ T018 node XSS 守卫(末尾追加) → R3
W6: T019 全量回归 ∥ T020 node/build ∥ T021 契约/baseline → T022 证据归档 → R4
```

## Implementation Strategy

### MVP First (User Story 1 Only)

1. W1 + W2 完成基础设施与 US1 测试红灯；W3 完成 US1（候选规则/敏感双闸/状态机/确认写入/4 个 HTTP 操作），R1 通过后即形成「候选确认制」独立闭环。
2. 继续 US2（记忆管理 + baseline + 「我的」页第 5 tab UI）→ US3 安全守卫 → Polish 收口。

### Incremental Delivery

- 测试先行任务必须实测确认红灯（延迟导入/容错 `getattr` 保证 collect 0 error，禁止 `assert not hasattr` 假断言）；实现包不改测试断言。
- 每批 coder 派发前由 orchestrator 拆 ≤15 分钟、写域互斥的小包写 `specs/010-memory-candidates/dispatches/Dxx-*.md` 交人工批准（启动门）；reviewer 通过后才勾 `[X]`。

## Notes

- 核心防线：候选 ≠ 记忆；SQL 强制 `user_id=?`；匿名 401 零持久化；敏感双闸（提取跳过 + 写入 400）；不写 `events`/日志原文/不回写 `sessions.profile`；`me.js` 零改动、7 入口不变。
- 只有 orchestrator 在 reviewer 通过、证据齐备后勾选 `[X]`；不自行 commit/push。
