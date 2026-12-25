---
description: "Task list — 007 多源证据模型与交叉验证展示"
---

# Tasks: 多源证据模型与交叉验证展示

**Input**: `specs/007-source-evidence/` 的 plan.md、spec.md、research.md、data-model.md、contracts/evidence-contracts.md、quickstart.md

**Prerequisites**: 006 已完成并本地提交 `46915f9`（分支 `parent/dialogue-guidance-eval`，共 7 个提交未 push）；全量离线基线 1340 passed、walks 16、契约 14、`data/wtt.db` 不存在。

**Tests**: 本特性按 constitution IV 与 spec FR-013/SC-001～SC-006 要求测试先行（TDD）；后端与前端只新增独立测试文件，不修改既有测试断言；唯一 OpenAPI baseline 变更为有意 additive 增加 `GET /api/evidence`（diff 必须只有这一条路径）。所有 pytest 加 `-o addopts=""`，默认零真实 LLM/网络/真实 `data/wtt.db`。

**Organization**: Feature Phase = Setup → Foundational（规范文档 D-011 + 幂等建表）→ US1（P1 证据模型与导入持久化）→ US2（P2 交叉验证、只读 API 与来源面板）→ US3（P3 对话模型喂料与来源引用）→ Polish。并行判据 = 写域不重叠 + 无未完成依赖。

> **启动门提醒（orchestrator）**：`/speckit.tasks` 只生成清单；派发 coder 前 MUST 先把每批任务书写入 `specs/007-source-evidence/dispatches/` 交人工显式批准；reviewer 验收通过后 orchestrator 才勾 `[X]`。子代理不得 commit/push、不得派生、不得越写域。

## Path Conventions

- 后端：`app/core/db.py`（仅 SCHEMA 末尾 additive 一段建表 SQL）、`app/services/evidence.py`（新增核心服务）、`app/routers/evidence.py`（新增只读 router）、`app/main.py`（仅 import 元组与 include 元组各加一项）、`app/scripts/import_evidence.py`（新增 CLI）、`app/services/agent_runtime.py`（仅 `BuiltinAgent._facts_block`）。
- 数据与文档：`data/evidence/demo-samples.json`（新增）、`docs/design/DESIGN-source-evidence.md`（新增）、`docs/README.md`、`docs/decisions.md`。
- 前端（双路径，不改 `app.js`/`style.css`）：`web/chat.html` + `web/src/evidence.{js,css}`；`app/templates/chat.html` + `app/static/evidence.{js,css}`。
- 测试（均新增独立文件）：`tests/test_evidence_model.py`、`tests/test_evidence_cli.py`、`tests/test_evidence_crosscheck.py`、`tests/test_evidence_api.py`、`tests/test_evidence_frontend.py`、`tests/test_evidence_prompt.py`、`web/tests/evidence.test.js`；OpenAPI `tests/baseline/openapi-baseline.json` 仅 additive 加 `/api/evidence`。
- 只读复用不改：`app/routers/chat.py`、`app/services/recommend.py`、`itinerary_flow.py`、`itinerary.py`、`guidance.py`、`agent_facts.py`（`test_agent_facts.py` 原断言保持全绿）、`wtt_core/`、`web/src/app.js`、`app/static/app.js`、`walks.test.js`、`test_frontend_contract.py`、`test_openapi_contract.py`（测试代码不改）。

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 确认 006 后基线绿、记录变更前对照快照；只读。

- [X] T001 运行离线基线 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` 确认 0 failed（预期约 1340 passed，记录实际数），运行前后检查 `data/wtt.db` 不存在；核对 `tests/conftest.py` 的 `tmp_db`（调 `init_db()`）可用于新表测试（只读，涉及 `tests/`、`products/miniapp/mvp/tests/`）。
- [X] T002 [P] 只读记录变更前快照：`tests/baseline/openapi-baseline.json` 的 SHA256（对照 `f18fe13fb8e34e24a2e255e73a308656ad749e1ce038307d037b2cfaf58f7e57`）、`node --test web/tests/walks.test.js` 与 `test_openapi_contract.py`/`test_frontend_contract.py` 当前通过数、`git status --porcelain -uall` 与 `git diff --name-only`；结果写入任务回报（不强制新证据文件）。

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: 证据设计文档与决策记录（人可读规范）+ 数据库幂等建表（业务无关迁移层），两者写域互不重叠；全部完成前不得进入任何 User Story。

- [X] T003 [P] 编写证据设计规范 `docs/design/DESIGN-source-evidence.md`（完整覆盖 K1–K7：五种 `dimension` 与 `value` 值域表、四组枚举、字段约束与 URL 白名单、`is_demo` 与 `source_kind` 一致规则、13 错误码、JSON 批次格式、表唯一键与 upsert 规则、五种交叉验证状态与客观/主观子块及主状态优先级、来源引用 13 键、`GET /api/evidence` 参数与 400 规则、侧栏双路径落点与 XSS 转义要求、模型喂料块规则、合规与演示防误导边界）；在 `docs/README.md`「设计文档」表加一行登记 `design/DESIGN-source-evidence.md`；在 `docs/decisions.md` 末尾按既有三段格式追加 `D-011 多源证据采用编码值判一致、只读查询与侧栏展示`（被否：自由文本判冲突、改 `/api/chat` 塞证据字段、在线 HTTP 导入写端点、主客观混判冲突，对应 research R2/R4/R3/R5）。约束引用 `data-model.md` §1/§2/§4 与 contracts K1–K7；只写这 3 个 docs 文件。
- [X] T004 [P] 在 `app/core/db.py` 的 `SCHEMA` 字符串末尾（`"""` 结束前）additive 加入 `evidence_records` 的 `CREATE TABLE IF NOT EXISTS` 语句（17 列、17 个字段名与类型/NOT NULL/DEFAULT 严格按 `data-model.md` §3，`is_demo INTEGER NOT NULL DEFAULT 0`，`source_url`/`source_ref` 默认 `''`，含 `UNIQUE (city, name, dimension, source_name, source_url, source_ref)`），不改其他任何表/迁移函数/索引；用临时目录 db 验证 `init_db()` 建出该表且含唯一索引（不建任何仓库内 db 文件）。约束引用 `data-model.md` §3 与 §7 `EvidenceRecord.city`、`EvidenceRecord.name`、`EvidenceRecord.dimension`、`EvidenceRecord.evidence_type`、`EvidenceRecord.value`、`EvidenceRecord.summary`、`EvidenceRecord.source_kind`、`EvidenceRecord.source_name`、`EvidenceRecord.source_url`、`EvidenceRecord.source_ref`、`EvidenceRecord.evidence_time`、`EvidenceRecord.time_basis`、`EvidenceRecord.credibility`、`EvidenceRecord.is_demo`、`evidence_records.unique_key`、contracts K3。

**Checkpoint**: 规范文档/决策与幂等建表完成；`git diff -- app/core/db.py` 仅为一段新增 `CREATE TABLE IF NOT EXISTS`。后续 US 可开始（US1 与 US2 的部分独立前端/测试任务若写域互斥也可按依赖并行，见依赖节）。

---

## Phase 3: User Story 1 - 多源证据的结构化记录与离线人工导入 (Priority: P1) 🎯 MVP

**Goal**: 交付证据字段模型、`validate_evidence_batch`/`import_evidence_batch`/`query_evidence` 服务、离线导入 CLI 与示例 JSON；五元元数据硬校验、坏批零开库零写入、单事务原子 upsert 与幂等、重启可查、演示标识强一致。

**Independent Test**: `pytest tests/test_evidence_model.py tests/test_evidence_cli.py` 全绿：合法批次入库并可跨连接重查保留五元元数据与 `is_demo`；13 个错误码逐一被测出且带正确定位；坏批次零部分写入；重复导入全 `unchanged`；CLI `--check-only` 与导入退出码符合契约，`data/wtt.db` 不存在。

### Tests for US1 (write FIRST, expect FAIL)

- [X] T005 [P] [US1] 创建预期失败的 `tests/test_evidence_model.py`（import 用 `from app.services import evidence as ev` 后调 `ev.validate_evidence_batch(...)`/`ev.import_evidence_batch(...)`/`ev.query_evidence(...)`，避免模块属性不存在导致 collection error；用 `tmp_db` 临时库）：
  - 合法批次（含官方 `official`+`is_demo=False`、`manual`、演示 `demo`+`is_demo=True` 与 `demo://` URL、`http(s)` URL、无 URL 有 `source_ref`）通过，`query_evidence(city=...)` 返回记录五元元数据与 `is_demo`（Python bool）一致；
  - 13 个错误码全覆盖（除 `db_error` 在事务异常用例测）：`invalid_payload`（顶层 list/`items` 非 list）、`missing_field`（缺 `version`/`city`/`credibility` 或 `source_url`+`source_ref` 皆空）、`invalid_version`、`empty_batch`、`batch_too_large`（501 条）、`invalid_type`（`is_demo=1` 整数或非 str 字段）、`invalid_enum`（坏 `dimension`/`value` 跨维度错配/`credibility`）、`out_of_range`（`summary` 201 字/`city` 31 字）、`invalid_time`、`invalid_url`（`javascript:alert(1)`/`data:text/html,...`/含空格 URL 在非 demo 上用 `demo://`）、`inconsistent_demo_flag`（`official` 配 `is_demo=True` 或 `demo` 配 `is_demo=False`）、`duplicate_in_batch`（同规范化键第二条报 `index=2`）；核对 `ValidationError.index` 为 1 起始、同一条多独立字段错全报；
  - 校验失败零开库（monkeypatch 封 `app.core.db.connect` 验证坏批 `import_evidence_batch` 不调用它，临时库行数 0）；
  - upsert 与幂等：第一次全 `inserted`；第二次全 `unchanged` 且行数不变；修改同唯一键记录的 `value`/`summary` 后导入 → `updated`、保留 `id`/`created_at`、`evidence_time` 不被系统时间覆盖；新建 sqlite 连接重查数据仍在（持久保留）；
  - 写库原子性：临时库建触发器使第 2 条 upsert 抛错 → 返回 `ok=False`、`errors` 含 `db_error`、不向外抛裸异常且第 1 条未残留；跨城市同名「人民公园」证据各自只查到本城市记录；导入证据后 `attractions` 与 `cities.city_names()` 不变。
  约束引用 `data-model.md` §7 `BatchPayload.version`、`BatchPayload.items`、`ValidationError.index`、`ValidationError.code`、`ValidationError.field`、`ValidationError.message`、`ImportResult.ok`、`ImportResult.count`、`ImportResult.inserted`、`ImportResult.updated`、`ImportResult.unchanged`、`evidence_records.unique_key` 以及各 `EvidenceRecord.*` 字段边界、contracts K1/K2/K3。

- [X] T006 [P] [US1] 创建预期失败的 `tests/test_evidence_cli.py`（写域仅此测试文件，与 T005/T007 不重叠）：进程内调 `app.scripts.import_evidence.main(argv)`（配合 `tmp_db` monkeypatch `app.core.db.DB_PATH`）测 `--check-only` 合法/坏包退出码 0/1 且临时库零写入、默认导入两次退出码 0 且第二次幂等无重复行、文件不存在与 JSON 损坏退出码 1 且不抛裸栈；subprocess 仅测 `python -m app.scripts.import_evidence --file data/evidence/demo-samples.json --check-only`（验证退出码 0 且仓库 `data/wtt.db` 运行前后不存在）；测试内直接对 `data/evidence/demo-samples.json` 调 `validate_evidence_batch(json.loads(...))` 断言 `ok is True`。约束引用 contracts K2/K3/K7（CLI 节）、quickstart §4。

- [X] T007 [P] [US1] 生成示例批次文件 `data/evidence/demo-samples.json`（写域仅此 1 个 JSON 文件；用 stdlib `json.dump(..., ensure_ascii=False, indent=2)` 写 UTF-8）：结构 `{"version":"1.0","items":[...]}`（条目数 ≥ 20 且 ≤ 40）：
  - 至少 10 条 `source_kind="official"`, `is_demo=false` 的**真实**成都名录客观 `level` 记录（`name` 取 `data/raw/chengdu_attractions.csv` 中真实存在的景区名与真实 `level` 值，`source_name` 写官方名录名称，`source_ref` 写明 `data/raw/chengdu_attractions.csv` 对应景区条目，`evidence_time="2026-10-29"`, `time_basis="collected"`, `credibility="high"`）；
  - 至少 10 条明确演示记录（`source_kind="demo"`, `is_demo=true`，`source_url` 用合法 `demo://` 标识或 `source_ref`），集中覆盖至少 3 个对象/维度场景使后续 US2 演示丰富：① 同一 `(city,name,"ticket_free")` 有两条不同 `source_name` 演示来源分别给 `free` 与 `paid`（客观冲突）；② 同一对象 `experience` 有 `positive` 与 `negative`（主观分歧）；③ 某维度两条不同 `source_name` 同为同一 `value`（一致）。所有条目的字段名/枚举/长度/布尔值严格符合 K1（`city` 用「成都」或「北京」等，`summary` 非空中文 ≤200）。
  - 验证用纯 stdlib 脚本断言 JSON 可解析、条数范围、枚举与 `is_demo` 配对正确、官方景区名能在 `data/raw/chengdu_attractions.csv` 找到同名行；若 `validate_evidence_batch` 已实现（T008 后）可用其复核（本任务不依赖它存在）。约束引用 contracts K1/K2、spec Assumptions（演示与真实区分）。

### Implementation for US1

- [X] T008 [US1] 新建 `app/services/evidence.py` 并实现 US1 部分：模块常量 `DIMENSIONS`（含中文 label 与 `values` 映射）、枚举集合与中文标签映射、`ERROR_CODES`（13 个）、长度上限常量；`validate_evidence_batch(payload)`（纯内存，按 `data-model.md` §2 顺序与依赖跳过规则逐字段收集错误、`duplicate_in_batch` 规范化键判重）；`import_evidence_batch(payload, conn=None)`（非 `missing` 类错误一律先校验零开库，SAVEPOINT 单事务 upsert、`db_error` 回滚不外抛）；`query_evidence(city=None, name=None, dimension=None, limit=None)`（表不存在返回 `[]`，`is_demo` 0/1 转 bool，按 `id` 升序）。使 T005 全绿；只写本任务文件，不改 `db.py`（建表已在 T004）。约束引用 `data-model.md` §7 `BatchPayload.version`、`BatchPayload.items`、`EvidenceRecord.city`、`EvidenceRecord.name`、`EvidenceRecord.dimension`、`EvidenceRecord.evidence_type`、`EvidenceRecord.value`、`EvidenceRecord.summary`、`EvidenceRecord.source_kind`、`EvidenceRecord.source_name`、`EvidenceRecord.source_url`、`EvidenceRecord.source_ref`、`EvidenceRecord.evidence_time`、`EvidenceRecord.time_basis`、`EvidenceRecord.credibility`、`EvidenceRecord.is_demo`、`ValidationError.index`、`ValidationError.code`、`ValidationError.field`、`ValidationError.message`、`ImportResult.ok`、`ImportResult.count`、`ImportResult.inserted`、`ImportResult.updated`、`ImportResult.unchanged`、`evidence_records.unique_key`、contracts K1–K3。

- [X] T009 [US1] 新建薄 CLI `app/scripts/import_evidence.py`（实现 `main(argv=None) -> int`、UTF-8-SIG 读 JSON、`--file`/`--check-only`、退出码 0/1、`if __name__ == "__main__": raise SystemExit(main())`；顶层不调用 `connect()`、`--check-only` 不导入/调用 `import_evidence_batch`），并用 T008 的 `validate_evidence_batch` 复核 `data/evidence/demo-samples.json`（若示例 JSON 有个别与 K1 不符的笔误，允许仅修改 `data/evidence/demo-samples.json` 使其合规，不改 T005/T006 测试）。使 T005 与 T006 全部转绿。写域：`app/scripts/import_evidence.py`（新建）+ 仅在必要时微调 `data/evidence/demo-samples.json`。约束引用 contracts K7（CLI）、data-model §1/§2。

**Checkpoint**: US1 可独立交付（MVP）：规范与表已就绪，服务校验/导入/查询与离线 CLI 可独立运行，坏包零写入、五元元数据与演示标识完整、幂等与隔离通过。

---

## Phase 4: User Story 2 - 来源引用与交叉验证展示：推荐/详情能看到出处，一致与分歧一眼可辨 (Priority: P2)

**Goal**: 交付确定性交叉验证（客观/主观分块 + 全量来源引用）、只读 `GET /api/evidence`（additive OpenAPI baseline）与对话页「来源与交叉验证」双路径面板（安全转义、演示徽章、冲突双方并列、主客观双标签）。

**Independent Test**: `test_evidence_crosscheck.py`（≥20 场景）、`test_evidence_api.py`、`test_evidence_frontend.py` 与 `web/tests/evidence.test.js` 全部通过；既有 `test_openapi_contract.py`（baseline 仅多 `/api/evidence`）与 `test_frontend_contract.py` 原样通过。

### Tests for US2 (write FIRST, expect FAIL；4 个独立测试文件互不重叠)

- [X] T010 [P] [US2] 创建预期失败的 `tests/test_evidence_crosscheck.py`（用 `from app.services import evidence as ev` 调属性避免 collection error；≥20 个测试场景）：直接测 `ev.cross_check_records(city, name, dimension, records)` 与库级 `ev.build_cross_checks(...)`（用 T008 `import_evidence_batch` 导入临时库）。覆盖：5 种主状态（`consistent/conflicting/divergent_opinion/single_source/empty`）；客观 2 源同 `free` → `consistent`；同一 `source_name` 两条不同 `source_url` 同结论 → `distinct_sources==1` 且 `single_source`（防同一家刷屏）；`free` vs `paid` → `conflicting` 且 `citations` 含双方；纯主观 `positive` vs `negative` → 主状态 `divergent_opinion`；客观一致 + 主观分歧 → 主状态为客观 `consistent` 且 `subjective.status=="divergent_opinion"`；纯演示组 `demo_only is True` 且每条 `SourceCitation.is_demo` 为 bool；`citations` 条数严格 == `record_count` 且不截断、`status_label` 与 5 中文标签映射准确、SourceCitation 13 键齐全且与库内记录一致；`build_cross_checks` 的 `filters/total_groups`/`limit` 截取与 `(city,name,dimension)` 字典序稳定排序；跨城同名「人民公园」数据隔离。约束引用 `data-model.md` §7 `DimensionCrossCheck.status`、`DimensionCrossCheck.objective`、`DimensionCrossCheck.subjective`、`DimensionCrossCheck.citations`、`DimensionCrossCheck.demo_only`、`SourceCitation.is_demo`、`CrossCheckResponse.total_groups`、`CrossCheckResponse.groups` 与 §6.2 `SourceCitation` 13 键、contracts K4。

- [X] T011 [P] [US2] 创建预期失败的 `tests/test_evidence_api.py`（写域仅此文件；直接 `from app.main import app` + `TestClient`，路由未加时请求 `/api/evidence` 返回 404 使测试断言失败而非 collection error）：库内先导入合成证据（两城同名对象、多维度）→ `GET /api/evidence` 200 且形状符合 `CrossCheckResponse`（`ok/filters/total_groups/groups`）；按 `city`/`name`/`dimension` 精确过滤只回本组；`limit` 截取生效且 `total_groups` 为截取前总数；非法 `dimension` 返回 400，非法/越界 `limit`（`0`/`-1`/`201`/`abc`）返回 400；匿名无登录可访问；导入证据不改变 `cities.city_names()`；`/api/chat` 与 `/api/recommend` 的 OpenAPI schema 未变。约束引用 `data-model.md` §7 `CrossCheckResponse.total_groups`、`CrossCheckResponse.groups`、§7 HTTP 契约（`limit` 1–200、400 口径）、contracts K5/C 边界。

- [X] T012 [P] [US2] 创建预期失败的 `web/tests/evidence.test.js`（用 Node `node:test` 与 `assert/strict`，`import { ... } from '../src/evidence.js'`——模块未建时 import 失败或测试失败均可记录为预期红灯，测试文件本身语法合法）：覆盖 K6 的 `escapeHtml`（`&<>"'` 转义）、`safeUrl`（放行 `http(s)://`、拦截 `javascript:`/`data:`/`file:`/`demo://`/含空格）、`statusLabel`（5 状态中文标签）与 `statusBadgeClass`、`renderCitation`（正常输出含 `source_name`/`evidence_time`/`value_label`/`summary`；`is_demo:true` 含「演示」；注入 `<img src=x onerror=...>` 被转义；安全 URL 生成带 `rel="noopener noreferrer"` 链接、`javascript:` 不生成 `<a href>`）、`renderDimensionGroup`（`conflicting` 输出 2 条 `citations` 不截断且含双方值；主客观均非空时含 `客观口径` 与 `主观口径` 双标签；`demo_only` 含「演示」；`empty` 含「暂无证据」或「暂无来源记录」类明确空态文案）。约束引用 contracts K6。

- [X] T013 [P] [US2] 创建预期失败的 `tests/test_evidence_frontend.py`（写域仅此文件）：检查 `web/chat.html` 含 `id="source-evidence-panel"`、`/src/evidence.css`、`type="module" src="/src/evidence.js"`（顺序不破坏 7 入口）；`app/templates/chat.html` 含 `id="source-evidence-panel"` 与 `/static/evidence.css?v={{ ASSET_V }}`、`/static/evidence.js?v={{ ASSET_V }}`；检查 4 个静态文件 `web/src/evidence.js`、`app/static/evidence.js`、`web/src/evidence.css`、`app/static/evidence.css` 存在且两份 JS 含 `/api/evidence`（可拆成 `html_wiring` 与 `static_assets` 两组测试函数，方便 T016 单独跑 `-k html_wiring` 做无竞态验证）；确认 `web/src/app.js`、`app/static/app.js` 不含 `source-evidence-panel`（保护不改 app.js 约束）。约束引用 contracts K6、FR-011。

### Implementation for US2

- [X] T014 [P] [US2] 在 `app/services/evidence.py`（T008 之后同一文件单 owner 顺序追加，不改 US1 已通过的校验/导入函数行为）实现 `cross_check_records(city, name, dimension, records)`（纯函数：客观/主观 `BlockSummary` 子状态、主 `status` 优先级、`status_label`、`record_count`、顶层 `distinct_sources` 按 `source_name` 去重、`demo_only`、`citations` 全量按 `evidence_time` 降序/`source_name` 升序/`evidence_id` 升序排序，含 13 个固定键与 `value_label`）与 `build_cross_checks(city=None, name=None, dimension=None, limit=50)`（查库分组字典序、算 `total_groups` 截取前 `limit`、`filters` 回显、返回 `CrossCheckResponse`）。使 T010 全绿且 T005 模型测试仍绿。约束引用 `data-model.md` §7 `DimensionCrossCheck.status`、`DimensionCrossCheck.objective`、`DimensionCrossCheck.subjective`、`DimensionCrossCheck.citations`、`DimensionCrossCheck.demo_only`、`SourceCitation.is_demo`、`CrossCheckResponse.total_groups`、`CrossCheckResponse.groups`、contracts K4。

- [X] T015 [P] [US2] 实现前端 4 个新静态文件：`web/src/evidence.js`（ES module，导出 `escapeHtml`/`safeUrl`/`statusLabel`/`statusBadgeClass`/`renderCitation`/`renderDimensionGroup`，浏览器环境 `typeof document !== "undefined"` 且存在 `#source-evidence-panel` 时自挂载拉取 `/api/evidence` 渲染与筛选，Node 环境不执行 DOM 代码）、`app/static/evidence.js`（非 module IIFE 版，内部同名实现行为一致，含 `/api/evidence`）、`web/src/evidence.css` 与 `app/static/evidence.css`（面板徽章与卡片样式，独立 class `ev-*` 不改共享样式）。所有动态文本经 `escapeHtml`、链接只经 `safeUrl` 生成并带 `rel="noopener noreferrer"`，`citations` 全量渲染不截断。使 T012 `node --test web/tests/evidence.test.js` 全绿。写域仅这 4 个新静态文件（不改 `app.js`/`style.css`/`chat.html`）。约束引用 contracts K6、FR-004/007/012。

- [X] T016 [US2] 修改 `web/chat.html` 与 `app/templates/chat.html`（仅 additive 加 K6 指定的 css link、`source-evidence-panel` 面板块与 `evidence.js` 引用；入口文件名、`assets/`、`app.js` 引用与其余 HTML 不动）。跑 T013 中 `html_wiring` 部分确认 HTML 接线正确；与 T015 汇合后 `test_evidence_frontend.py` 整体通过（可与 T014/T015 并行开始，但最终 `test_evidence_frontend.py` 全绿须在 T015 完成后复跑确认）。写域仅这两份 `chat.html`。约束引用 contracts K6/K7（公开契约）。

- [X] T017 [US2] 新增薄 router `app/routers/evidence.py`（`GET /api/evidence`，`city`/`name`/`dimension`/`limit` 按字符串 query 接收 strip 处理，`dimension` 非法或 `limit` 非整数/不在 1–200 返回 400 带可读 `detail`，调 `build_cross_checks` 返回 JSON；只读零 LLM 零写库）、修改 `app/main.py`（仅 import 元组加 `evidence` 与 `include_router` 元组加 `evidence.router`）、有意 additive 更新 `tests/baseline/openapi-baseline.json`（仅增加 `/api/evidence` 节点；改后必须核 `git diff` 只有 `/api/evidence` 新增，无其他路径/schema 变动）。使 T011 `test_evidence_api.py` 与 `test_openapi_contract.py` 全绿（不改测试断言）。写域仅这 3 个 API/契约文件（router 新建 + main + baseline）。约束引用 contracts K5、`data-model.md` §7 HTTP 契约。

**Checkpoint**: US2 可独立验收：交叉验证五状态与冲突全量来源准确，只读 API 与 baseline additive 契约通过，对话页侧栏双路径来源面板安全渲染（演示标签、双口径标签、冲突双方并列、无证据空态）。

---

## Phase 5: User Story 3 - 对话回答中的来源引用与冲突如实表达 (Priority: P3)

**Goal**: 让内置地区助手给模型的 prompt 带上真实来源文本（无证据时字节不变、不新增模型调用），并通过侧栏面板/只读接口使来源引用对用户可查可看。

**Independent Test**: `tests/test_evidence_prompt.py` 全绿且既有 `test_agent_facts.py`/`test_agent_runtime.py` 原断言通过：库中有证据时 system prompt 含真实 `source_name`/`evidence_time`/`credibility` 标签与「不得编造链接」约束、冲突双方 `value` 都在；无证据时 `_facts_block` 与改动前输出逐字节相同；证据查询抛异常时原 facts 仍正常返回。

### Tests for US3 (write FIRST, expect FAIL)

- [X] T018 [P] [US3] 创建预期失败的 `tests/test_evidence_prompt.py`（写域仅此文件）：用 `tmp_db` 导入两城不同证据（一城含 `ticket_free` 冲突、一城无证据、另一城含 `is_demo=True` 演示记录）：
  - `build_prompt_evidence_text("有证据城")` 非空、含标题 `【多源证据与来源`、真实 `source_name` 与 `evidence_time` 与可信度中文标签、冲突组同时含两个 `value_label`（免费与收费）、演示组行含「演示」、末尾含「不得编造链接、日期或来源」且不包含伪造 http 链接（断言文本中的 URL 只来自库内或干脆不含 `http://` 伪造地址）；对无证据城市返回 `""`；
  - 实例化 `BuiltinAgent`（参考 `tests/test_agent_facts.py` 构造方式，注入记录 system prompt 的假 `llm`）在有证据城市提问 → `llm` 收到的 system 同时含原有「只能用上面清单」段与新增来源约束段；无证据城市的 `_facts_block(question)` 返回值与直接 `agent_facts.format_facts(agent_facts.fetch_facts(...))` **完全相等**；monkeypatch 使 `build_prompt_evidence_text` 抛异常时 `_facts_block` 仍正常返回原 facts 文本不抛异常；
  - 假模型剧本：TestClient `/api/chat` 或 agent 层跑一轮（按现有假模型模式，避免真实网络）确认无真实 LLM 调用且公开字段不因此改变（如本地 `/api/chat` 不触发 BuiltinAgent 则在 agent 层断言 Answer 文本与接口只读 `/api/evidence` 引用一致即可，不强行改 `/api/chat`）。
  约束引用 contracts K7、FR-006/009、quickstart §6.4。

### Implementation for US3

- [X] T019 [US3] 在 `app/services/evidence.py`（T014 之后同文件单 owner 顺序）追加 `build_prompt_evidence_text(city: str, limit: int = 12) -> str`（复用 `build_cross_checks(city=city, limit=limit)` 结果；空城市/空组/表不存在/内部异常返回 `""`；冲突或分歧组来源行覆盖该组所有不同 `value` 至少各 1 条且每组 ≤4 行、非冲突组 ≤2 行；每条写 `source_name`、`evidence_time`、`evidence_type` 标签、`credibility` 标签、`value_label`/`summary`（有界截断），`is_demo` 加「演示数据」提示，末尾固定约束句含「不得编造链接、日期或来源」）。使 T018 中 `build_prompt_evidence_text` 相关断言通过，不修改 T018 测试。写域仅 `app/services/evidence.py`。约束引用 contracts K7。

- [X] T020 [US3] 修改 `app/services/agent_runtime.py` 中 `BuiltinAgent._facts_block`（仅该方法体内，不改 `answer` 或外部类）：在原 `try: facts = fetch_facts(self.region, question); return format_facts(facts)` 基础上把 `base = format_facts(facts)` 拼上 `build_prompt_evidence_text(self.region)`（内部独立 `try/except Exception` 兜底 `ev=""`），当 `ev` 为空时返回 `base`（字节不变），`base` 为空而 `ev` 非空时返回 `ev`（或按测试约定的非空拼接规则，保证无证据完全不变）；外层原有 `except Exception: return ""` 保持。使 T018 全绿且 `tests/test_agent_facts.py`、`tests/test_agent_runtime.py` 原样通过。写域仅 `app/services/agent_runtime.py`。约束引用 contracts K7、research R6、constitution II。

**Checkpoint**: US3 可独立验收：有证据时模型获得真实来源文本且不新增调用，无证据时 prompt 与既有行为零差异；侧栏来源面板与只读接口提供完整出处兜底。

---

## Phase 6: Polish & Cross-Cutting

- [X] T021 [P] 全量离线回归 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` 全绿（0 failed）；记录通过数与耗时；运行前后 `data/wtt.db` 不存在或哈希不变（只读运行，日志可写 `C:/Users/mengzhe/AppData/Local/Temp/opencode/evidence-polish/`）。
- [X] T022 [P] 前端与公开契约回归：`node --test web/tests/evidence.test.js`、`node --test web/tests/walks.test.js`、`Push-Location web; pnpm build; Pop-Location`、`.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_frontend.py -o addopts="" -q` 全部通过；用 `git diff -- tests/baseline/openapi-baseline.json` 核实**仅 `/api/evidence` 新增**，7 个入口与 `app.js` 未改（只读验证，`web/dist` 为忽略产物）。
- [X] T023 写域复核与证据归档：只读跑 `git status --porcelain -uall`/`git diff --name-only` 核对禁改清单（`app/routers/chat.py`、`itinerary.py` router、`recommend.py`、`itinerary_flow.py`、`itinerary.py` service、`guidance.py`、`agent_facts.py`、`wtt_core/`、`web/src/app.js`、`app/static/app.js`、`style.css`、既有测试文件除 baseline 有意 additive 外）diff 为空；`db.py`/`main.py`/`agent_runtime.py` diff 仅本任务书 additive 段；仅新建 `specs/007-source-evidence/validation-evidence.md` 并写入 7 个 `## ` 小节（`## 1. 基线与最终测试结果`、`## 2. 证据模型与导入校验`、`## 3. 交叉验证与来源引用`、`## 4. 只读 API 与前端面板`、`## 5. 模型喂料与公开契约`、`## 6. 隔离离线与写域复核`、`## 7. 已知局限与非目标`），数字用 T021/T022 真实输出不编造。约束引用 spec SC-001～SC-006、quickstart §6/§7。

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup（T001/T002）**：只读可并行 → **Foundational（T003 文档 ∥ T004 `db.py`）**（写域不重叠可 `[P]`，两者全完成才开 Story 主实现；测试编写若纯按冻结契约也可在 T003/T004 后立刻并行启动）。
- **US1（T005–T009）**：依赖 Foundational 完成（T004 表结构供 `tmp_db` 导入测试）。T005（模型测试）∥ T006（CLI 测试）∥ T007（示例 JSON）三者写域互斥可并行 → T008（`evidence.py` US1 实现）→ T009（CLI + 示例校验汇合）。
- **US2（T010–T017）**：依赖 US1 的 `import_evidence_batch`/`query_evidence`（T008）已完成。T010/T011/T012/T013 四个测试文件互不重叠可 `[P]` → 实现阶段：T014（`evidence.py` 追加交叉验证）∥ T015（4 个前端静态文件）可并行，T016（两份 `chat.html`）与 T015 写域不同但 `test_evidence_frontend.py` 全绿需 T015 完成后复跑（建议同批次 T015 先或同一前端 coder 顺做）；T017（router/main/baseline）依赖 T014 的 `build_cross_checks`（建议在 T014 后）。
- **US3（T018–T020）**：依赖 US2（复用 `build_cross_checks` 与来源面板做配套查看）。T018 测试先行 → T019（`build_prompt_evidence_text`，与 T014 同文件 `evidence.py` 严格顺序）→ T020（`agent_runtime.py` `_facts_block`）。
- **Polish（T021–T023）**：所有 Story 完成后；T021 ∥ T022（只读验证，写域互不重叠）→ T023（写域复核 + 证据文档）。

### User Story Dependencies

- **US1（P1）**：独立交付证据模型与导入持久化（MVP 核心）。
- **US2（P2）**：依赖 US1 的导入/存储，提供交叉验证计算、只读 API 与用户可见面板；面板可独立用冻结 JSON 形状与 `node --test` 先测。
- **US3（P3）**：依赖 US1/US2 的证据库与交叉验证结构；模型喂料不依赖前端，但用户查看回答来源体验闭环在侧栏面板汇合。

### Parallel Opportunities

- 可 `[P]` 组合：T001∥T002；T003∥T004；T005∥T006∥T007；T010∥T011∥T012∥T013；T014∥T015；T021∥T022。
- 同文件严格串行：`app/services/evidence.py`（T008 → T014 → T019）、`tests/test_evidence_model.py` 不被后续任务改（保护断言），两份 `chat.html` 只在 T016 改。

## Parallel Example

```text
US1:
  Track A：T005 tests/test_evidence_model.py
  Track B（与 A 写域零重叠）：T006 tests/test_evidence_cli.py ∥ Track C：T007 data/evidence/demo-samples.json
  汇合后：T008 services/evidence.py US1 → T009 CLI + 示例验证

US2:
  Track 1（测试先行）：T010 交叉验证测试 ∥ T011 API 测试 ∥ T012 node 前端纯函数测试 ∥ T013 HTML 契约测试
  Track 2（实现）：T014 cross_check_records/build_cross_checks（后端）∥ T015 4 个前端静态文件
  汇合后：T016 chat.html 接线 → T017 router/main/OpenAPI baseline（依赖 T014 函数）
```

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Setup + Foundational（T001–T004）→ 规范文档 D-011 与 `evidence_records` 幂等建表就绪。
2. US1（T005–T009）→ 证据校验/导入/查询服务与离线 CLI → **独立停点验证 MVP**（坏批零写入、五元元数据持久可查、演示标识强一致）。
3. 继续 US2（T010–T017）形成「多源结论带来源 + 一致/分歧可展示」的核心用户价值闭环；US3（T018–T020）补齐对话模型来源引用上下文；Polish 收口。

### Incremental Delivery

- 每个 Story 均测试先行并确认预期红灯，再实现到绿灯；同文件 `evidence.py` 由单一后端 owner 顺序扩展，避免合并冲突与规则分叉。
- 每次派发 coder 仍需把拆好小包的 `dispatches/<D-ID>.md` 任务书先给人工批准（拆分硬判据：≤15 分钟、写域不重叠、单验证命令链）。

## Notes

- 测试文件命名说明：plan/quickstart 中曾拟将 CLI 与 prompt 合并为 `test_evidence_cli_prompt.py`；为保持故事独立验收与写域并行，本清单拆成 US1 的 `tests/test_evidence_cli.py` 与 US3 的 `tests/test_evidence_prompt.py` 两个独立新测试文件（均新增，不改既有测试文件）。
- 前端双路径（`web/src/` 与 `app/static/`）各放一份 `evidence.js/css`，纯函数逻辑保持同步，`node --test` 直接测 `web/src/evidence.js`，Python 契约测试核对两份文件接线与端点字符串。
- 证据导入只写 `evidence_records`，不扩 `cities` 城市边界；演示数据全程 `is_demo` 标识；`citations` 永不截断冲突方。
- 只有 orchestrator 在 reviewer 通过、证据齐备后勾选 `[X]`；不自行 commit/push。
