---
description: "Task list — 006 城市官方数据包标准与示范城市接入"
---

# Tasks: 城市官方数据包标准与示范城市接入

**Input**: `specs/006-city-data-pack/` 的 plan.md、spec.md、research.md、data-model.md、contracts/city-data-pack-contracts.md、quickstart.md

**Prerequisites**: 004/005 已闭环并本地提交（HEAD `5e4f7b4`，分支 `parent/dialogue-guidance-eval`，6 个提交未 push）；复用 `app/core/db.py` 三表与幂等迁移、`app/services/cities.py` 城市注册表、`app/services/recommend.py`/`itinerary_flow.py` 既有 `(名称, 城市)` 隔离；不改推荐/行程/对话算法、不改 OpenAPI baseline 与 7 前端入口。

**Tests**: 本特性按 constitution IV 与 spec FR-011/SC-001～SC-006 要求测试先行（TDD）；后端只新增独立测试文件，不修改既有测试断言；`app/services/cities.py` 仅改 `resolve_city` 区名分支。所有 pytest 加 `-o addopts=""`，默认零真实 LLM/网络/真实 `data/wtt.db`。

**Organization**: Feature Phase = Setup → Foundational（规范文档冻结）→ US1（P1 规范与离线校验）→ US2（P2 示范城市零改代码导入）→ US3（P3 多城市隔离与可追溯）→ Polish。并行判据 = 写域不重叠 + 无未完成依赖。

> **启动门提醒（orchestrator）**：`/speckit.tasks` 只生成清单；派发 coder 前 MUST 先把每批任务书写入 `specs/006-city-data-pack/dispatches/` 交人工显式批准；批准并验收后 orchestrator 才勾 `[X]`。子代理不得 commit/push、不得派生、不得越写域。

## Path Conventions

- 后端：`app/services/city_pack.py`（新增，校验与导入）、`app/services/cities.py`（仅 `resolve_city` 区名分支）、`app/scripts/import_city_pack.py`（新增薄 CLI）。
- 数据包：`data/city-packs/chengdu/manifest.json`、`data/city-packs/chengdu/attractions.csv`（新增静态文件）；只读来源 `data/raw/chengdu_attractions.csv`（不改）。
- 文档：`docs/design/DESIGN-city-data-pack.md`（新增）、`docs/README.md`（表格登记一行）、`docs/decisions.md`（追加 `D-010`）；`specs/006-city-data-pack/validation-evidence.md`（Polish 新增）。
- 测试：`tests/test_city_pack_validation.py`、`tests/test_city_pack_import.py`、`tests/test_city_resolve_ambiguous.py`、`tests/test_city_pack_isolation.py`（均新增，不改既有测试文件/baseline）。
- 只读复用不改：`app/core/db.py`、`app/routers/chat.py`、`app/main.py`、`app/services/recommend.py`、`app/services/itinerary_flow.py`、`app/scripts/import_data.py`、`app/scripts/import_chengdu.py`、`wtt_core/`、`tests/baseline/openapi-baseline.json`、`web/`。

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 确认离线基线绿、记录变更前对照快照；只读，不改业务代码。

- [X] T001 运行离线基线 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`，确认全量通过（004/005 后基线约 1232 passed，记录实际数）与 `data/wtt.db` 运行前后不存在或字节不变；核对 `tests/conftest.py` 的 `_isolated_default_db`/`tmp_db`/`seed_beijing` fixture 可直接复用（涉及 `tests/`、`products/miniapp/mvp/tests/`、`data/wtt.db`，只读）。
- [X] T002 [P] 只读记录变更前对照快照：`tests/baseline/openapi-baseline.json` 哈希、`test_openapi_contract.py`/`test_frontend_contract.py` 与 `node --test web/tests/walks.test.js` 当前状态、`git status --porcelain -uall` 与 `git diff --name-only`，以及 `.gitignore` 不忽略 `data/city-packs/` 的确认（`data/city-packs/` 不在忽略规则内）；结果写入任务回报（不强制新证据文件）。

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: 先冻结面向使用者的「城市官方数据包规范」文档与决策记录（契约 C1–C2 的人可读落地），作为校验器与示范包实现的共同依据；本阶段不完成不得进入任何 User Story。

- [X] T003 编写规范文档 `docs/design/DESIGN-city-data-pack.md`（按 contracts C1–C3 与 `data-model.md` §2/§3/§7 完整写出：`manifest.json` 结构、`DatasetSpec` 存在/缺失二选一、`attractions/transport/crowd_index` 三张 CSV 的列与必填/类型/枚举/范围/坐标中国范围/唯一键/引用完整性/`city` 一致性、来源与时间要求、错误码表与 ValidationReport 结构、缺失标注原则与合规来源边界）；在 `docs/README.md` 设计文档表登记一行（`design/DESIGN-city-data-pack.md`）；在 `docs/decisions.md` 末尾追加 `D-010`（城市官方数据包标准 + 离线统一导入 CLI，被否：每城专用脚本/在线管理 HTTP 端点/宽松城市名归一/保持区名首命中，对应 research R1/R4/R5）。约束引用 `data-model.md` §7 `Manifest.schema_version`、`Manifest.city`、`Manifest.datasets`、`DatasetSpec.file`、`DatasetSpec.source`、`DatasetSpec.retrieved_at`、`DatasetSpec.missing`、`DatasetSpec.reason`，contracts C1/C2/C3/C7，research R1/R5/R6；本任务只写上述 3 个 docs 文件。

**Checkpoint**: 规范文档可读且与 C1–C3 逐条一致；`docs/README.md` 与 `decisions.md` 同步完成。此后用户故事可开始。

---

## Phase 3: User Story 1 - 数据包规范与离线校验：坏数据进不来，且报错说清楚 (Priority: P1) 🎯 MVP

**Goal**: 提供纯离线、零写入的 `validate_pack`，对合法数据包通过、对所有坏数据包给出逐条定位的错误报告；规范文档已在 T003 就绪，本阶段用代码硬约束兑现。

**Independent Test**: `tests/test_city_pack_validation.py` 全绿：三类数据集齐全的合法包通过；≥15 类坏包全部拒绝且错误定位到 `dataset/file/row/field/code`；校验前后输入文件字节不变、不打开/不写库（用 `tmp_db` 临时库断言库文件字节或行数零变化）。

### Tests for US1 (write FIRST, expect FAIL)

- [X] T004 [P] [US1] 创建预期失败的 `tests/test_city_pack_validation.py`（在 `tmp_path` 造合成数据包与坏包变体，不依赖示范包）：
  - 正例：三表齐全且合法包 `ok=true`、`datasets.<ds>.status=="present"`、`rows` 正确；`missing:true+reason` 缺失类标为 `"missing"` 也算通过；
  - 反例（≥15 类，逐类断言 `ok=false` 且 error 的 `code`/`dataset`/`file`/`row`/`field` 匹配）：缺 pack 目录/缺 manifest/JSON 损坏、`schema_version!="1.0"`、缺 `city`/`datasets` 键、`retrieved_at` 缺失或格式非法、`missing` 与 `file` 混用/都不满足、`reason` 空、`file` 带路径穿越或文件不存在；CSV 非 UTF-8 编码不可解码（`encoding_error`）、缺必需列（`missing_header`）、0 行（`empty_dataset`）、必填字段空（`missing_field`）、`level` 非 1A–5A（`invalid_enum`）、`ticket_free` 非 0/1/空、数值字段非数值（`invalid_type`）、`saturation` 超 `[0,100]`/票价负值/坐标越界或经纬度颠倒（`out_of_range`）、只填 `lon` 不填 `lat`（`missing_field`）、行 `city != manifest.city`（`city_mismatch`）、包内 `(名称,城市)` 重复（`duplicate_key`）、transport/crowd 在包内找不到同名同城景区（`missing_reference`）、单行多字段错同时报全；额外断言 `ts` 非 ISO 拒绝、`YYYY-MM-DD` 形式 `ts` 通过；错误行号为 CSV 物理行号（首数据行 `row=2`）。
  约束引用 `data-model.md` §4 `ValidationError.code`/`ValidationError.row`/`ValidationError.dataset`/`ValidationError.file`/`ValidationError.field`、`ValidationReport.ok`、`data-model.md` §7 `AttractionRow.name`、`AttractionRow.district`、`AttractionRow.level`、`AttractionRow.lon`、`AttractionRow.lat`、`AttractionRow.ticket_free`、`AttractionRow.price_high`、`AttractionRow.price_low`、`CrowdRow.saturation`、`CrowdRow.ts`、`TransportRow.attraction_name`、contracts C1/C2/C3；用 `tmp_db` 确认调用后库无写入。

### Implementation for US1

- [X] T005 [US1] 在 `app/services/city_pack.py` 实现规范常量（`SCHEMA_VERSION="1.0"`、`DATASET_NAMES=("attractions","transport","crowd_index")`、三表 `HEADERS`/`REQUIRED_COLUMNS`、`LEVELS={"1A","2A","3A","4A","5A"}`、长度与范围常量、13 个 `ERROR_CODES`）与 `validate_pack(pack_dir) -> dict`：按 C1–C3 读 manifest（存在/缺失二选一、文件存在且禁止路径穿越）与 CSV（UTF-8/UTF-8-SIG 解码、必需 header、0 行、逐行字段/坐标中国范围/成对、行 `city==manifest.city`、包内 `(名称,城市)` 唯一、包内引用完整性；行内多错全报，多余列忽略并记 `warnings`），汇总 `datasets` 状态与排序后的 `errors/warnings`，纯 stdlib、无 DB/网络/LLM；使 T004 全绿。约束引用 `data-model.md` §7 `Manifest.schema_version`、`Manifest.city`、`Manifest.datasets`、`DatasetSpec.file`、`DatasetSpec.source`、`DatasetSpec.retrieved_at`、`DatasetSpec.notes`、`DatasetSpec.missing`、`DatasetSpec.reason`、`AttractionRow.name`、`AttractionRow.city`、`AttractionRow.district`、`AttractionRow.level`、`AttractionRow.address`、`AttractionRow.lon`、`AttractionRow.lat`、`AttractionRow.ticket_free`、`AttractionRow.price_high`、`AttractionRow.price_low`、`TransportRow.attraction_name`、`TransportRow.district`、`TransportRow.level`、`CrowdRow.name`、`CrowdRow.saturation`、`CrowdRow.ts`、`ValidationReport.ok`、`ValidationReport.datasets`、`ValidationReport.errors`、`ValidationReport.warnings`、`ValidationError.code`、`ValidationError.row`，contracts C1/C2/C3，research R1/R2。

**Checkpoint**: US1 可独立交付（规范文档 + 校验器 + 测试）：校验通过/拒绝与报错定位、零写入、纯离线均通过，不依赖示范城市包或导入函数。

---

## Phase 4: User Story 2 - 示范城市数据包零改代码导入并自动进入城市注册表与数据边界 (Priority: P2)

**Goal**: 交付成都官方示范数据包与统一导入 `import_pack` + CLI；零改业务代码让示范城市进入城市注册表（区名/计数派生）与既有数据边界（`cities.is_supported`/`policies` 支持城市判断、推荐/行程按城市过滤），导入幂等、原子回滚、缺失类如实留空。

**Independent Test**: `tests/test_city_pack_import.py` 全绿：临时库导入示范包后 `city_names()` 含成都、区名/计数与包一致、`cities.is_supported("成都")` 为 True、`resolve_city("武侯区")=="成都"`、`recommend(..., city="成都")` 与 `build_candidates({"destination":"成都"})` 只含成都；重复导入全 `unchanged`；坏包/引用失败零写入或整体回滚；`--check-only` 与 CLI 退出码正确且不碰真实 `data/wtt.db`。

### Tests for US2 (write FIRST, expect FAIL)

- [X] T006 [P] [US2] 创建预期失败的 `tests/test_city_pack_import.py`（用 `tmp_db`/`seed_beijing` 临时库与 `tmp_path` 合成小数据包，除明确测示范包的用例外不依赖 T007）：
  - 导入合成包 → `ImportSummary.ok=true`、`counts` 三类 `inserted` 正确、`missing_datasets` 列出 `missing` 数据集；`cities.city_names()` 出现新城市且 `count`/`districts` 与包一致、`resolve_city` 城市名与区名可解析、`cities.is_supported` 为 True；
  - 重复导入同一包 → 第二次 `inserted=0` 且全部 `unchanged`（含 transport/crowd/attractions），库内行数不变；预置库内坐标后导入无坐标包 → 坐标保留；空单元格不覆盖已有非空值；部分字段变更 → 计 `updated`；
  - transport/crowd 引用「不在包内但在目标库同城市已有的景区」→ 导入成功；引用目标库也不存在的景区 → `ok=false`、`code="missing_reference"`、整事务回滚（其余已插入景区也不存在）；制造导入中途异常（如 monkeypatch 使第二批次写入抛错）→ 回滚零部分写入；
  - 校验失败的坏包直接调 `import_pack` → `ok=false`、`errors` 透传、`conn`/临时库零写入；导入后同进程未手工调 `invalidate()` 也能立即查到新城市（内部已 `cities.invalidate()`）；
  - 示范包 `data/city-packs/chengdu` 用例（依赖 T007 的文件，先写测试预期失败）：导入到临时库 → 成都景区计数等于示范包行数、`cities.is_supported("成都")` 为 True、`resolve_city("武侯区")=="成都"`、`recommend.recommend("探索/新奇", 3, 10, city="成都")` 或 `load_candidates(city="成都")` 非空且 `city` 全为「成都」、`itinerary_flow.build_candidates({"primary":"探索/新奇","destination":"成都"})` 只含成都景区；`/api/chat` 与 OpenAPI 不改（不在此跑真实模型，schema 验证放 Polish 契约测试）。
  约束引用 `data-model.md` §5 `ImportSummary.ok`、`ImportSummary.counts`、`ImportSummary.missing_datasets`、`ImportSummary.errors`、contracts C4/C5/C6，spec US2、FR-005/006/007/008。

- [X] T007 [P] [US2] 生成示范城市数据包 `data/city-packs/chengdu/manifest.json` 与 `data/city-packs/chengdu/attractions.csv`（与 T006 测试文件写域不重叠；只读 `data/raw/chengdu_attractions.csv` 不修改）：
  - 按 `data/raw/chengdu_attractions.csv` 103 行生成 `attractions.csv`，header 严格为 `name,city,district,level,address,lon,lat,ticket_free,price_high,price_low`；`name/district/level/address` 原样复制官方名录字段（保留源数据笔误如「江堰市」「浦江县」，不擅改），`city` 统一规范为「成都」，`lon/lat/ticket_free/price_high/price_low` 留空；
  - `manifest.json` 按 C1：`schema_version="1.0"`、`city="成都"`；`datasets.attractions` 写 `file:"attractions.csv"`、`source` 注明「四川省文化和旅游厅 A 级景区名录（仓库内 `data/raw/chengdu_attractions.csv`，提交 `1b4f9ab`）」、`retrieved_at:"2026-10-29"`、`notes` 说明「名录无坐标与票价；`city` 由『成都市』规范为『成都』；`retrieved_at` 取仓库提交日期，原始下载时间未记录」；`datasets.transport` 与 `datasets.crowd_index` 写 `missing:true` 及 reason（成都市官方开放平台未公开景区交通/人流数据集；第三方转载源不合规，不采集）；
  - 用 T005 `validate_pack("data/city-packs/chengdu")` 校验通过（在回报中附 `validate_pack` 输出摘要），不导入真实库。
  约束引用 `data-model.md` §7 `Manifest.schema_version`、`Manifest.city`、`DatasetSpec.file`、`DatasetSpec.source`、`DatasetSpec.retrieved_at`、`DatasetSpec.notes`、`DatasetSpec.missing`、`DatasetSpec.reason`、`AttractionRow.name`、`AttractionRow.city`、`AttractionRow.district`、`AttractionRow.level`、`AttractionRow.address`、contracts C1/C2/C7，research R3。

### Implementation for US2

- [X] T008 [US2] 在 `app/services/city_pack.py` 扩展 `import_pack(pack_dir, conn=None) -> dict`（与 `validate_pack` 同文件顺序实现，不改其既有通过行为）：先 `validate_pack` 失败即返回 `ok=false`（不触库）；通过后在单个事务内按 `attractions → transport → crowd_index` 处理：attractions 按 `(name, city)` 查 `SELECT id, lon, lat` 存在则更新（无坐标包保留库内 `lon/lat`、空票价字段保留原值，生成 `context`）不存在则自增插入；transport 按 `(attraction_name, city)` upsert 非空文本字段；crowd_index 按 `(name, city)` upsert `saturation/ts`；按「是否存在非空变更」区分 `updated`/`unchanged`；补查目标库 `attractions` 的同城引用（`missing_reference`）；任何异常 `rollback` 并返回 `ok=false`（无裸堆栈泄露，记可读错误），全成功 `commit`；成功结束调 `cities.invalidate()`；支持注入 `conn`（测试用）与默认 `app.core.db.connect()`。使 T006 全绿（示范包相关断言与 T007 集成验证）。约束引用 `data-model.md` §5 `ImportSummary.ok`、`ImportSummary.counts`、`ImportSummary.missing_datasets`、`ImportSummary.errors`、§3 各表 DB 映射、contracts C4/C6/C7，research R4。

- [X] T009 [US2] 新增薄 CLI `app/scripts/import_city_pack.py`（只解析参数、调服务、打印结果）：支持 `--pack <dir>` 与 `--check-only`；`--check-only` 仅打印 `ValidationReport` 摘要/逐条错误、退出码 0（`ok`）或 1（`not ok`），绝不打开数据库；默认模式调 `import_pack` 并打印 `ImportSummary`（各类 inserted/updated/unchanged、missing_datasets）或逐条错误，退出码 0/1；无网络、无 LLM、无密钥输出。在 `tests/test_city_pack_import.py`（同 owner 顺序追加）补 CLI 用例：**进程内**调 `main(argv)`（让 `tests/conftest.py` 的 monkeypatch `DB_PATH` 生效，导入写临时库而非真实 `data/wtt.db`）断言默认模式导入成功/重复导入幂等/坏包退出码 1 且库不变，`--check-only` 用 subprocess 跑 `-m app.scripts.import_city_pack` 也可（纯校验不触库）并核对退出码 0/1。约束引用 contracts C4/C4.1/C5/C7，quickstart §4。

**Checkpoint**: US2 可独立验收：示范包 + `validate_pack`/`import_pack` + CLI 跑通成都零改代码导入，出现在城市注册表与既有数据边界，幂等/原子/缺失如实留空。

---

## Phase 5: User Story 3 - 多城市隔离与来源/时间可追溯 (Priority: P3)

**Purpose / Goal**: 跨城同名景点与同名行政区绝不串数据；`resolve_city` 区名歧义显式不猜；规范与示范包来源/时间可追溯，文档补齐接入与核验步骤。

**Independent Test**: `tests/test_city_resolve_ambiguous.py` 与 `tests/test_city_pack_isolation.py` 全绿，既有 `tests/test_cities.py`、`tests/test_multicity.py` 原样通过；`docs/design/DESIGN-city-data-pack.md` 含可追溯元数据与接入核验说明。

### Tests for US3 (write FIRST, expect FAIL)

- [X] T010 [P] [US3] 创建预期失败的 `tests/test_city_resolve_ambiguous.py`（不修改 `tests/test_cities.py`）：在 `tmp_db` 造两城同名区（如北京与长春/成都都含 `朝阳区`，或同名简称如 `鼓楼区`/`高新区` 去后缀歧义）→ `resolve_city("朝阳区")` 返回 `None`；带城市名文本（`resolve_city("我想去北京朝阳区")`/`resolve_city("成都朝阳区")` 若该区在该城存在）→ 城市名优先返回对应城市；唯一区名（`resolve_city("海淀区")` 仅一城有）→ 仍返回该城市；完全等于城市名/别名行为不变；`is_supported("朝阳区")` 在歧义下为 False（不猜城市）。约束引用 contracts C6、`data-model.md` §6 `resolve_city` 匹配顺序、spec US3 验收场景 2、FR-008、research R5。

- [X] T011 [P] [US3] 创建预期失败的 `tests/test_city_pack_isolation.py`（在临时库合成含两类缺失类与同名景区的数据包 + 导入示范包，与 T010 不同文件可并行）：两城都有「人民公园」（不同 `saturation`/交通字段，可通过合成第二城包导入）→ `recommend.load_candidates(city=...)` 与 `itinerary_flow.build_candidates` 各取本城 `crowd`/`metro`，不互串；两城同名区（各城独有景点所在区）分别出现在各自 `districts` 且 `agent_facts.fetch_facts(city=...)` 只返回本城景点；跨城行程不混城市（`build_itinerary` 候选 stops 全部属于目标城市）；导入两城后 `supported_description()` 同时含两城与各自计数；追溯核验：`data/city-packs/chengdu/manifest.json` 存在 `source`/`retrieved_at`（存在数据集）与 `reason`（缺失数据集）、`docs/design/DESIGN-city-data-pack.md` 含字段表/错误码/来源时间要求。约束引用 spec US3 验收场景 1/3、FR-008/012、SC-004/005、contracts C6/C7、research R5。

### Implementation for US3

- [X] T012 [US3] 修改 `app/services/cities.py` 中 `resolve_city` 的第 3 步（区名匹配，仅该函数内该分支）：收集所有区名（`dist in d`）或去后缀简称命中且非空的城市集合；命中唯一城市返回该城市，命中 ≥2 个不同城市返回 `None`；第 1/2/4 步顺序与语义、`list_cities`/`city_names`/`invalidate` 等其他函数一律不动。使 T010 与 T011 中依赖区名歧义的部分转绿，同时 `tests/test_cities.py`、`tests/test_multicity.py` 全绿。约束引用 contracts C6、`data-model.md` §6 `resolve_city`、spec FR-008、research R5。

- [X] T013 [P] [US3] 在 `docs/design/DESIGN-city-data-pack.md` 追加「新城市接入与示范城市核验指南」一节：① 数据包目录组织与生成建议（`city` 规范为不带「市」的城市名、保留官方来源与时间）；② 本地校验与导入命令（`python -m app.scripts.import_city_pack --pack data/city-packs/<slug> --check-only` 与导入命令）及退出码；③ 核验清单（`cities.city_names()`/`list_cities()` 出现该城市、`is_supported`/`resolve_city` 识别、推荐/行程只含本城数据）；④ 示范城市成都的具体说明（103 行官方名录、`retrieved_at=2026-10-29` 为仓库提交日期且原始下载时间未记录、交通/人流官方未公开已 `missing` 标注、名录无坐标导致行程按既有缺失坐标降级、源数据「江堰市/浦江县」等笔误原样保留的原因）；⑤ 合规边界（不采媒体平台/逆向源、不编造缺失数据、联网补坐标需单独审批）。约束引用 spec US3、FR-001/007/010/012、SC-005、contracts C1/C6/C7、quickstart §4–§6。

**Checkpoint**: US3 可独立验收：多城同名景点与区名隔离（含歧义返回 None）全部通过，来源/时间可追溯，接入说明与规范文档完整。

---

## Phase 6: Polish & Cross-Cutting

- [X] T014 [P] 全量离线回归 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` 全绿；运行前后检查 `data/wtt.db` 不存在（或字节/哈希不变）；记录通过数与耗时到回报。
- [X] T015 [P] 前端与公开契约回归（应零变化）：`node --test web/tests/walks.test.js`、`cd web; pnpm build`、`.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q`；确认 `tests/baseline/openapi-baseline.json` 哈希与 T002 快照一致、7 入口与 `assets/` 契约不变。
- [X] T016 只读写域与契约复核：`git status --porcelain -uall` 与 `git diff --name-only` 对照计划写域；确认 `app/routers/`、`app/main.py`、`tests/baseline/`、`app/services/recommend.py`、`app/services/itinerary_flow.py`、`wtt_core/`、`app/scripts/import_data.py`、`app/scripts/import_chengdu.py`、既有测试文件（除新增测试外）diff 为空，`app/services/cities.py` diff 仅限 `resolve_city` 区名分支；确认无 `git add -A`、未 commit/push。
- [X] T017 写 `specs/006-city-data-pack/validation-evidence.md`：记录各验证命令与通过数、示范包 `validate_pack` 摘要（103 行 + 两类 `missing` 及来源/时间）、导入/幂等/回滚/隔离验证结果、OpenAPI 与前端契约零变化证据、`data/wtt.db` 状态、已知局限（交通/人流官方缺失、名录无坐标、源数据个别行政区笔误原样保留、`retrieved_at` 取仓库提交日期非精确原始下载时间；联网补坐标与全国批量不在本期）；供 orchestrator 收口与提交审批参考。

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup（Phase 1）**：无依赖，T001 与 T002 可并行（只读）。
- **Foundational（Phase 2，T003）**：依赖 T001/T002 完成后开始，**阻塞所有 User Story**（规范文档是 US1/US2/US3 共同依据）。
- **User Story 1（Phase 3）**：依赖 Foundational（T003）。US1 完成即规范 + 校验器 MVP。
- **User Story 2（Phase 4）**：依赖 US1（`validate_pack` 是 `import_pack` 前置）。US2 内部顺序：T006（测试）与 T007（示范包）写域不同可 `[P]` → T008（`import_pack` 服务）→ T009（CLI 与 CLI 测试，与 T008 同文件/同测试文件顺序）。
- **User Story 3（Phase 5）**：依赖 US2（隔离测试用导入函数与示范包）。T010 与 T011（不同测试文件）可 `[P]` 并行先写；T012（`cities.py` 实现）与 T013（docs 文档，写域不重叠）可 `[P]` 并行，但 T012 需在 T010 之后、T011 完成后联调验证；为稳妥派发顺序建议 T010+T011 并行 → T012+T013 并行。
- **Polish（Phase 6）**：依赖全部目标 User Story 完成。T014 与 T015 可 `[P]`；T016 → T017 顺序。

### User Story Dependencies

- **US1（P1）**：不依赖其他故事，可独立交付（规范 + 校验器）。
- **US2（P2）**：功能上依赖 US1 的 `validate_pack` 与契约，但用合成包测试可独立验证导入语义与示范包导入价值。
- **US3（P3）**：依赖 US2 的导入能力做隔离场景，但区名歧义单测（T010/T012）本身独立于示范包，可独立验证。

### Parallel Opportunities

- 可 `[P]` 并行且写域互斥的组合：T001/T002（只读）；T006/T007（测试文件 vs `data/city-packs/chengdu/` 数据文件）；T010/T011（不同新测试文件）；T012/T013（`cities.py` vs `docs/design/DESIGN-city-data-pack.md`）；T014/T015（两条离线测试命令链）。
- 不跨阶段标 `[P]`：`app/services/city_pack.py`（T005→T008）、`tests/test_city_pack_import.py`（T006→T009）、`docs/design/DESIGN-city-data-pack.md`（T003→T013）由单一 owner 顺序完成。

## Parallel Example

```text
Phase 4 (US2):
  Track 1 (coder A)：T006 tests/test_city_pack_import.py（合成包服务测试先行）
  Track 2 (coder B，与 A 写域零重叠)：T007 data/city-packs/chengdu/manifest.json + attractions.csv
  汇合后：T008 import_pack（A 或指定后端 coder）→ T009 CLI + CLI 用例

Phase 5 (US3):
  Track 1：T010 tests/test_city_resolve_ambiguous.py
  Track 2（并行）：T011 tests/test_city_pack_isolation.py
  汇合后：T012 cities.py resolve_city 区名分支 ∥ T013 docs 接入核验指南
```

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1 Setup + Phase 2 Foundational（规范文档与 D-010 冻结）。
2. Phase 3 US1：`validate_pack` + 规范测试全绿 → **独立停点验证 MVP**（坏数据零写入、可离线复现）。
3. **完整主线价值建议**：US1 + US2 才形成 G2 过关信号「示范城市可零改代码导入」，因此建议至少推进到 US2 验收再作为首个完整交付；US3 收口隔离与可追溯。

### Incremental Delivery

1. Setup + Foundational → 规范文档/契约冻结（T003）。
2. US1 → 规范 + 校验器（独立测试）→ 检查点。
3. US2 → 示范包 + 导入服务 + CLI（独立测试）→ 检查点。
4. US3 → 区名歧义隔离 + 跨城隔离测试 + 接入指南（独立测试）→ 检查点。
5. Polish → 全量/契约/写域复核 + `validation-evidence.md` → reviewer 只读验收。

### Parallel Team Strategy

按 2 条 coder 线可并行：`Track A（后端）` 负责 T005/T006/T008/T009/T010/T012 中写域互斥的部分；`Track B（数据/文档）` 负责 T003 文档、T007 数据包、T011 隔离测试、T013 接入指南。注意 `city_pack.py` 只能一个写者，T011 与 T008 写域不重叠但 T011 断言依赖 T008 行为（故 US3 排在 US2 后或测试先写失败、实现后再跑绿）。

## Notes

- 复用既有：`app/core/db.py` 三表与幂等迁移、`cities.py` 城市注册表、`recommend.py`/`itinerary_flow.py` 已有 `(名称, 城市)` join 与 city 过滤；不改 `wtt_core/`、不建新表/迁移、不引第三方依赖。
- 导入走离线服务 + CLI，不新增 HTTP 端点、不改 `app/main.py`、不改 OpenAPI baseline；既有 `import_data.py`/`import_chengdu.py` 保留不动。
- 默认测试与 CLI 校验零真实 LLM/网络/真实 `data/wtt.db`；导入 CLI 默认写本地库仅在人工显式运行时发生，测试中进程内 `main(argv)` 走 monkeypatch 的临时 `DB_PATH`。
- 只有 orchestrator 在 reviewer 通过、证据齐备后勾选 `[X]`；Polish 全过并写 `validation-evidence.md` 后向人工收口，不自行 commit/push。
