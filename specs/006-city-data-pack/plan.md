# Implementation Plan: 城市官方数据包标准与示范城市接入

**Branch**: `parent/dialogue-guidance-eval`（规格目录 `006-city-data-pack`；本次未创建独立 Git 分支，`.specify/extensions.yml` 无分支钩子） | **Date**: 2026-12-25 | **Spec**: [spec.md](./spec.md)

> 生成说明：锁定 orchestrator 的 shell 白名单不能运行 `.specify/scripts/powershell/setup-plan.ps1`/模板解析脚本，路径与分支按 `.specify/feature.json`、git 与 speckit 约定手动解析；`.specify/extensions.yml` 不存在（无 before/after 钩子或扩展/预设层），章节结构对齐同版本 speckit 1.5.1、已通过 reviewer 验收的 `specs/005-known-info-list/plan.md`。本文件与 research/data-model/contracts/quickstart 是 `/speckit.plan` Phase 0/1 设计产物，**尚未实现、未跑测试**；`tasks.md` 待 `/speckit.tasks`，implement 仍需任务书人工批准启动门。

## Summary

在 G2（多源证据与全国城市数据扩展）起点，把「接一座新城市」从零散专用脚本整理成**标准动作**：一份文档化的「城市官方数据包规范」（manifest 元数据 + 景区/交通/人流三类 CSV 字段定义与校验规则 + 示例）+ 一个纯离线校验器 + 一个统一导入通道，并用**示范城市成都**的数据包跑通端到端：校验 → 导入 → 自动出现在城市注册表 → 进入既有推荐/行程数据边界 → 跨城市同名景点/区名不串数据。全程**零业务代码改动接入新城市**（新增城市 = 放一个合规数据包目录 + 跑一条命令），不新增 HTTP 端点、不改 `/api/chat` 与 7 个前端入口契约、不建表不迁移、不引第三方依赖、默认测试离线零真实 LLM/网络/`data/wtt.db`。

技术路线（详见 [research.md](./research.md)）：
1. **数据包格式**：`data/city-packs/<slug>/` 目录 = `manifest.json`（schema_version/city/各数据集 source+retrieved_at 或 missing+reason）+ `attractions.csv` / `transport.csv` / `crowd_index.csv`（UTF-8，字段对齐既有三张表）。
2. **校验**：新服务模块 `app/services/city_pack.py` 纯 stdlib（csv/json），`validate_pack(pack_dir)` 输出结构化 `ValidationReport`（逐条 error 定位到文件/行/字段/code），**校验零写入、零网络、零 DB**。
3. **导入**：同模块 `import_pack(pack_dir)` 单事务按 `(名称, 城市)` upsert 三张表，引用完整性/原子回滚/幂等，完成后 `cities.invalidate()`；薄 CLI `app/scripts/import_city_pack.py`（`--check-only` 只校验）。
4. **隔离补强**：`app/services/cities.py::resolve_city` 的区名匹配在**多城同名行政区**时改为返回 `None`（歧义不猜），城市名匹配仍优先于区名；其余 (名称, 城市) join 已在 `recommend.py`/`itinerary_flow.py` 具备，以回归测试锁定。
5. **示范城市**：成都（复用仓库内官方名录 `data/raw/chengdu_attractions.csv`，103 行，2026-10-29 提交 `1b4f9ab`）；交通/人流官方未公开，按规范**如实标注 missing + 原因**，不编造。

## Technical Context

**Language/Version**: Python >=3.13（当前环境 CPython 3.14.x）；纯标准库（`csv`/`json`/`sqlite3`/`pathlib`/`datetime`），无前端改动。

**Primary Dependencies**: 既有 FastAPI/pytest 测试栈；**无新增第三方依赖**（不引入 pandas/openpyxl/pydantic 新模型）。

**Storage**: **不新增表、不做迁移**。复用既有 `attractions`/`transport`/`crowd_index`（`city` 列与 `(名称, 城市)` 关联已由 `app/core/db.py::_migrate_city_columns` 等幂等迁移具备）；数据包为仓库内静态文件（`data/city-packs/`，`.gitignore` 仅忽略 `data/*.db`，不忽略此目录）；测试走 `tests/conftest.py` autouse 临时库，不触真实 `data/wtt.db`。

**Testing**: 新增后端离线 pytest（临时库/内存库，零网络零 LLM）+ 既有全量回归 + `test_openapi_contract.py`/`test_frontend_contract.py`（应零变化通过）；前端 walks 与 `pnpm build` 不变（无前端改动，回归确认）。

**Target Platform**: 本地/单机单进程同源 Web 应用；数据包导入是**离线 CLI/服务函数**，不新增常驻服务、不新增 HTTP 端点。

**Project Type**: 后端数据治理/导入能力（服务模块 + CLI 脚本 + 静态数据包 + 设计文档），无 UI 改动。

**Performance Goals**: 103 行级数据包校验+导入为毫秒级纯 CPU/SQLite 操作；导入单事务提交，无额外网络或模型调用。

**Constraints**:

- **公开契约零变化**：不改 `/api/chat` 请求/响应、不改 OpenAPI baseline、不改 7 个前端入口与 `assets/`；不新增 HTTP 路由（导入走 CLI/服务函数，非在线接口）。
- **不改算法**：不重写推荐打分（`recommend.py`）、行程排序（`itinerary.py`）、对话引导/画像（004/005）；`cities.py` 只改 `resolve_city` 区名歧义分支。
- **规范与校验先行**：数据包规范（manifest + 三表字段/约束/来源时间要求）冻结为契约 C1–C4，校验器与示范包/导入通道按契约实现。
- **可追溯与诚实**：每个存在的数据集必须带 `source` 与 `retrieved_at`；缺失数据集必须显式 `missing + reason`；不得以导入日冒充获取时间、不得编造缺失数据、不得接非合规源。
- **隔离**：三表一律按 `(名称, 城市)` 关联/upsert；城市注册表继续从 `attractions.city` 派生，导入后 `cities.invalidate()`；多城同名区名解析歧义返回 `None`。
- **默认离线**：校验/导入/测试零真实 LLM、零网络、零真实 `data/wtt.db`；不触发高德地理编码或任何抓取（联网补坐标属单独审批范围）。
- **非目标**：多源证据模型/交叉验证展示、信源反馈学习（G2 后续）、媒体平台爬虫/逆向 MCP、全国 300+ 城市批量、推荐/行程/对话算法改动、小程序改动。

**Scale/Scope**: 1 个新服务模块（`city_pack.py`：校验 + 导入 + 报告）+ 1 个新薄 CLI（`app/scripts/import_city_pack.py`）+ `cities.py` 一处函数分支修改 + 1 个示范数据包目录（manifest + 1 CSV）+ 1 份设计文档（`docs/design/DESIGN-city-data-pack.md`，并登记 `docs/README.md`、追加 `docs/decisions.md` D-010）+ 3 个新测试文件；无新表、无新依赖、无新路由。

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. 业务规则内聚，入口只做编排**：PASS。校验/导入/报告全部在 `app/services/city_pack.py`；CLI `app/scripts/import_city_pack.py` 只解析参数、调服务、打印结果/退出码；不把规则写进脚本或路由。
- **II. 模型负责表达，代码负责约束**：PASS。字段/类型/枚举/范围/城市一致性/重复/引用/来源时间全部由确定性代码硬校验；零模型调用；不靠「文档约定」代替代码拦截。
- **III. 隔离与隐私默认安全**：PASS。三表按 `(名称, 城市)` upsert/关联；城市注册表从库派生并 `invalidate()`；多城同名行政区解析歧义返回 `None` 不猜；不碰用户/密钥/行为数据；示范包只含公开官方名录数据。
- **IV. 契约先行，写域互斥，离线可验**：PASS。C1–C4 契约先冻结（manifest/CSV/ValidationReport/ImportSummary），校验与导入按契约并行；`/api/chat`、OpenAPI baseline、7 入口零变化（契约测试应原样通过）；导入单事务原子回滚、幂等；默认离线临时库；共享文件 `docs/README.md`/`docs/decisions.md`/`app/services/cities.py` 单一负责人收口。
- **V. 共享内核克制，实验提取转正**：PASS。**不改 `wtt_core/`**（纯数据导入治理，不是共享纯计算内核）；不搬 `experiments/`；已知缺口（成都交通/人流缺失、名录无坐标）如实写入 manifest 与设计文档，不写成已落地事实。

**Post-Design Re-check**：Phase 1（research/data-model/contracts/quickstart）完成后复核仍全部 PASS；无宪法违规、无新外部服务/框架/表/路由，Complexity Tracking 无需豁免。

## Project Structure

### Documentation (this feature)

```text
specs/006-city-data-pack/
├── spec.md                                  # /speckit.specify 已生成
├── checklists/requirements.md              # 规格质量清单（18/18）
├── plan.md                                  # 本文件（/speckit.plan Phase 0/1）
├── research.md                              # Phase 0：格式/校验/示范城市/导入通道/隔离决策与被否方案
├── data-model.md                            # Phase 1：CityPack/Manifest/行模型/ValidationReport/ImportSummary/字段约束索引
├── quickstart.md                            # Phase 1：离线验收与端到端剧本（实施后执行）
├── contracts/
│   └── city-data-pack-contracts.md          # C1–C7 数据包/manifest/CSV/报告/导入/隔离/离线契约
└── tasks.md                                 # 待 /speckit.tasks 生成；implement 启动门后写 dispatches/
```

### Source Code (repository root)

```text
app/
├── services/
│   ├── city_pack.py                         # 新增：数据包规范校验 + 导入 + 报告（纯 stdlib + 既有 connect()；无网络/无 LLM）
│   └── cities.py                            # 修改一处：resolve_city 区名匹配歧义（多城同名区）→ None；城市名优先不变
└── scripts/
    └── import_city_pack.py                  # 新增薄 CLI：python -m app.scripts.import_city_pack --pack <dir> [--check-only]

data/
├── raw/chengdu_attractions.csv              # 既有官方名录（只读输入，不改）
└── city-packs/
    └── chengdu/
        ├── manifest.json                    # 示范城市元数据：city/schema_version/各数据集 source+retrieved_at 或 missing+reason
        └── attractions.csv                  # 103 行景区名录（name,city,district,level,address；city 规范为「成都」；无坐标）

docs/
├── design/DESIGN-city-data-pack.md          # 新增：城市官方数据包规范（字段定义/校验规则/来源时间/缺失标注/接入步骤/示例）
├── README.md                                # 修改：设计文档表登记 DESIGN-city-data-pack.md
└── decisions.md                             # 追加 D-010：城市官方数据包标准与统一导入通道（含被否方案）

tests/
├── test_city_pack_validation.py             # 新增：正例通过 + ≥15 类坏包拒绝/定位/零写入/来源时间/重复/城市一致性/编码/空文件
├── test_city_pack_import.py                 # 新增：临时库导入示范包 → 注册表出现成都；幂等；原子回滚；缺失类留空；同名景点/区名隔离；/api/chat 契约不变
└── test_city_resolve_ambiguous.py           # 新增：多城同名区名歧义→None；带城市名仍可解析；唯一区名仍可解析（不修改 test_cities.py 既有断言）
```

**Structure Decision**：沿用既有分层——校验/导入业务规则集中在 `app/services/city_pack.py`（可被脚本、测试与未来管理入口复用），CLI 放 `app/scripts/` 与既有 `import_data.py`/`import_chengdu.py` 同层；数据包是仓库内静态数据目录；设计规范进 `docs/design/`。不新增 router/端点，前端零改动，不触碰 004/005 写过的文件（`routers/chat.py`、`orchestrator.py`、`guidance.py`、`profile.py` 等）。

## Foundational Contract Freeze（并行前置）

用户故事/实现任务派发前，先冻结（详见 [contracts/city-data-pack-contracts.md](./contracts/city-data-pack-contracts.md) 与 [data-model.md](./data-model.md)）：

1. **C1 数据包目录与 manifest**：`data/city-packs/<slug>/manifest.json`；`schema_version="1.0"`、`city` 非空；`datasets.{attractions,transport,crowd_index}` 每项二选一：`{file, source, retrieved_at}` 或 `{missing:true, reason}`；两者都缺/同时存在/字段空 → 校验失败。
2. **C2 CSV 行契约**：三表 header 与字段约束（见 data-model §3）；`city` 必须等于 manifest.city；景区必填 `name/city/district/level`，`level ∈ {1A..5A}`；坐标成对且落中国范围（`73≤lon≤135, 18≤lat≤54`，可检出经纬度颠倒）；`ticket_free ∈ {0,1}`、票价/饱和指数数值非负、`saturation∈[0,100]`、`ts` ISO 8601；`(名称, 城市)` 包内唯一；transport/crowd 的 `(名称, 城市)` 必须能关联到景区（包内或导入时目标库同城已有景区）。
3. **C3 ValidationReport**：`{ok, city, schema_version, datasets{status,rows?,source?,retrieved_at?,reason?}, errors[{dataset,file,row?,field?,code,message}], warnings[]}`；错误码集合固定（`missing_file/missing_metadata/invalid_metadata/encoding_error/missing_header/missing_field/invalid_enum/invalid_type/out_of_range/city_mismatch/duplicate_key/missing_reference/empty_dataset`）。
4. **C4 ImportSummary 与语义**：`{ok, city, counts{dataset:{inserted,updated,unchanged}}, missing_datasets[], errors[]}`；校验不过或导入中途失败 → **整事务回滚、零部分写入**；重复导入幂等；景区 upsert 不覆盖已存在坐标（包内无坐标时保留库内坐标）；导入后 `cities.invalidate()`。
5. **C5 公开契约零变化**：无新增 HTTP 路由、OpenAPI baseline 不变、`/api/chat` 与 7 入口/`assets/` 不变；`test_openapi_contract.py`/`test_frontend_contract.py`/`walks.test.js` 原样通过。
6. **C6 隔离**：城市注册表继续由 `attractions.city` 派生；`resolve_city` 城市名匹配（完全/包含/别名）优先于区名匹配；区名匹配命中多城同名区 → 返回 `None`；`recommend.py`/`itinerary_flow.py` 既有 `(名称, 城市)` join 以回归锁定。

## Parallel Work Slices（Foundational 后可 `[P]`，写域互斥）

| Track | 写域 | 依赖 |
|---|---|---|
| **A. 规范文档与决策** | `docs/design/DESIGN-city-data-pack.md`、`docs/README.md`、`docs/decisions.md` | 契约 C1–C4 冻结；不碰代码/数据 |
| **B. 校验 + 导入服务** | `app/services/city_pack.py`、`tests/test_city_pack_validation.py`、`tests/test_city_pack_import.py` | 契约 C1–C4；不碰 docs/CLI/数据包/cities.py |
| **C. 示范数据包 + CLI** | `data/city-packs/chengdu/*`、`app/scripts/import_city_pack.py` | 依赖 B 的 `validate_pack`/`import_pack` 签名（C1–C4 冻结后可按契约先行，联调在 B 后）；不碰 B/A |
| **D. 区名歧义隔离** | `app/services/cities.py`（仅 `resolve_city` 区名分支）、`tests/test_city_resolve_ambiguous.py` | 无依赖（可与 B/C 并行）；不碰 B 文件 |

A 与 B 写域完全不重叠，可并行；D 独立可并行；C 的 CLI 薄且依赖 B 接口，建议 B 完成后联调（或与 D 同批、B→C 串行）。reviewer 可合并审 A+B+C+D（单 feature 体量可控），重点核校验覆盖/零写入/原子回滚/隔离与公开契约零变化。`/speckit.tasks` 与 dispatch 任务书最终确定 T-ID、`[P]` 与体量；implement 仍需人工批准启动门。

## Phase 0: Outline & Research

无 `NEEDS CLARIFICATION` 遗留（格式、校验、示范城市、导入通道、区名歧义均有基于现有代码与仓库数据的合理默认与被否方案）。关键决策（详见 [research.md](./research.md)）：

1. **目录 + manifest + CSV**（R1）：对齐既有 `data/raw/chengdu_attractions.csv` 与三张表列；manifest JSON 承载来源/时间/缺失元数据；纯 stdlib 解析，不引 pandas/openpyxl。
2. **校验零写入、零 DB**（R2）：`validate_pack(pack_dir)` 纯文件级校验，返回结构化报告；校验与导入分离，`--check-only` 可单独跑。
3. **示范城市 = 成都**（R3）：仓库内已有四川省文旅厅 A 级景区官方名录（103 行，2026-10-29 提交 `1b4f9ab`）；交通/人流官方未公开，如实 `missing + reason`，不编造、不联网补坐标。
4. **导入通道 = 服务函数 + 离线 CLI，不新增 HTTP 端点**（R4）：沿用 `app/scripts/` 既有数据脚本模式；`python -m app.scripts.import_city_pack --pack data/city-packs/chengdu [--check-only]`；单事务 upsert + 幂等 + 原子回滚 + `cities.invalidate()`；公开契约零变化。
5. **区名歧义显式化**（R5）：`resolve_city` 区名分支现返回「列表里第一个命中城市」，多城同名区（如两城都有「朝阳区」）会串城；改为「命中唯一城市才返回，多城命中返回 None」；城市名匹配仍优先（在区名步骤之前），单城/唯一区名行为不变。
6. **规范文档落点**（R6）：`docs/design/DESIGN-city-data-pack.md` + `docs/README.md` 登记 + `docs/decisions.md` D-010（新增标准属「选了 A 否了 B」型决策）。

## Phase 1: Design & Contracts

- **Data Model**：见 [data-model.md](./data-model.md)。要点：`CityPack`（目录 + manifest + 三个可选 CSV）→ `Manifest`/`DatasetSpec`；行模型 `AttractionRow`/`TransportRow`/`CrowdRow` 映射既有三表；`ValidationError`/`ValidationReport`/`ImportSummary`；不建表不迁移；字段约束索引（Entity.field）与错误码集合。
- **Contracts**：见 [contracts/city-data-pack-contracts.md](./contracts/city-data-pack-contracts.md) C1–C7：manifest/CSV 契约、报告与导入契约、公开契约零变化、隔离契约（派生/歧义/join）、离线与合规边界。
- **Quickstart**：见 [quickstart.md](./quickstart.md)：实施后离线跑 3 个新测试 + 既有全量回归、契约与 walks、`--check-only` 与导入示范包、端到端剧本（坏包拒绝零写入 / 导入后注册表与数据边界 / 幂等 / 原子回滚 / 同名景点与区名隔离 / `data/wtt.db` 缺席）。**当前为计划指南，测试与数据包尚未实现，命令预期失败，不作为通过证据。**

## Complexity Tracking

> 无宪法违规、无新外部服务/框架/表/路由，无需 Complexity Tracking 豁免。唯一的行为变更（`resolve_city` 区名歧义返回 `None`）是修既有串城风险，被否方案（保持首命中 / 增加第三张映射表）见 research R5；导入走离线 CLI 而非在线端点，被否方案（新增管理 HTTP 端点）见 research R4。

## Risks & Mitigations

| 风险 | 缓解 |
|---|---|
| 坏数据半截写入/脏数据 | 校验与导入分离，校验失败零写入；导入单事务，任何错误整事务回滚；`test_city_pack_validation`/`test_city_pack_import` 覆盖零写入与回滚（C3/C4） |
| 跨城同名景点/区名串数据 | 三表 `(名称, 城市)` upsert/关联；`recommend.py`/`itinerary_flow.py` join 回归；`resolve_city` 区名歧义→`None`；`test_multicity.py` + 新增歧义测试 |
| 示范数据失真或编造（交通/人流缺失、名录无坐标、源数据笔误） | manifest 如实 `missing + reason` 与 `retrieved_at` 来源（提交日期作记录，注明原始下载时间未记录）；原样保留官方名录字段（不擅自改「江堰市/浦江县」笔误，必要时只在 notes 标注）；不联网补坐标 |
| 误改公开契约或现有行为 | 无新路由、不改 `/api/chat`/OpenAPI baseline/7 入口；`test_openapi_contract.py`/`test_frontend_contract.py`/`walks.test.js` 原样通过；`cities.py` 仅改区名分支且新增独立测试文件不改旧断言 |
| 导入覆盖已有坐标或产生重复行 | upsert 按 `(名称, 城市)` 查找；包内无坐标时保留库内坐标；重复导入幂等；`test_city_pack_import` 锁定 |
| 依赖第三方库/联网解析 | 仅 stdlib `csv/json`；无 openpyxl/pandas；不调用高德/网络；`--check-only` 纯离线 |
| 文档与校验规则漂移 | 规范文档与校验器共享 C1–C2 约束表；`test_city_pack_validation` 逐条对应 C2；reviewer 对照文档与错误码集合核验 |
| 缓存未刷新导致注册表看不到新城市 | 导入结束调 `cities.invalidate()`；测试中先导入再断言 `city_names()`/`supported_description()`/推荐与行程边界 |
