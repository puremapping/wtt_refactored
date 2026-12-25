# 006 城市官方数据包标准与示范城市接入 — 验证证据归档（T016 / T017）

- 归档日期：2026-12-25
- 对应任务：`specs/006-city-data-pack/tasks.md` T016、T017；派发单 `dispatches/D12-T016-T017-evidence.md`
- 证据口径：T001/T014/T015 测试数字来自前置只读验证任务（D10/D11）真实运行输出，本文件撰写时不重跑全量测试；T016 写域核对与成都包 `validate_pack` 复核为本环节只读实测。全程未 `git add`/`commit`/`push`，零网络、零真实 LLM 调用。

## 1. 基线与最终测试结果

### 1.1 T001 开工基线（D01）

- 全量基线命令：`.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
  - 结果：**1232 passed / 0 failed**，耗时 **168.52s**。
- OpenAPI + 前端契约测试（`tests/test_openapi_contract.py`、`tests/test_frontend_contract.py`）：**14 passed**。
- 前端 walks 测试（`node --test web/tests/walks.test.js`）：**16 pass / 0 fail**。
- `data/wtt.db` 开工前后均 **不存在（absent）**。

### 1.2 T014 最终全量回归与 006 定向测试（D10 实测）

- 全量回归命令：`.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
  - 结果：**1340 passed / 0 failed / 0 skipped**（日志末行 `1340 passed in 174.26s (0:02:54)`，pytest 报告耗时 **174.26s**），退出码 **0**。
  - 运行前后 `data/wtt.db` 均不存在。
  - 日志：`C:\Users\mengzhe\AppData\Local\Temp\opencode\city-pack-t014\full-regression.log`
- 006 四个定向测试文件命令：
  `.venv/Scripts/python.exe -m pytest tests/test_city_pack_validation.py tests/test_city_pack_import.py tests/test_city_resolve_ambiguous.py tests/test_city_pack_isolation.py -o addopts="" -q`
  - 结果：**108 passed**（**6.67s**），退出码 0。
  - 日志：`C:\Users\mengzhe\AppData\Local\Temp\opencode\city-pack-t014\city-pack-006-targeted.log`

### 1.3 T015 前端与公开契约验证（D11 实测）

- `node --test web/tests/walks.test.js`：**16 pass / 0 fail**，退出码 0。
- `cd web; pnpm build`：退出码 **0**，生成 **7 个入口**；`web/dist` 为 `.gitignore` 忽略的构建产物，未引入 tracked 源码改动。
- `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q`：**14 passed, 0 skipped**（**0.76s**）。
- 日志目录：`C:\Users\mengzhe\AppData\Local\Temp\opencode\city-pack-t015\`（`walks.log`、`build.log`、`pytest-contracts.log`、`status-before.txt`、`status-after.txt`）。`data/wtt.db` 验证前后均不存在。

### 1.4 TDD 红灯→绿灯与批次测试轨迹（只读汇总）

- D02（T004/T005）：`tests/test_city_pack_validation.py` 测试先行 **84 failed**（红），实现 `validate_pack` 后 **84 passed**。
- D03（T006）：导入测试先行 **10 failed**（`AttributeError`，`import_pack` 尚未实现的红灯）。
- D05（T008）：`import_pack` 落地后导入 **10/10 通过**。
- D05b：人工批准清理占位断言后 **94 passed**。
- D06（T009）：CLI（`app/scripts/import_city_pack.py`）及用例追加后，D06 校验+导入两测试文件合并 **97 passed**（其中导入文件 13 项）。
- D07（T010/T011）：歧义测试先 **3 failed / 3 passed**（预期红灯，证明首命中缺陷被捕获）。
- D08（T012）：`resolve_city` 区名分支修复后四文件（`test_city_resolve_ambiguous.py`、`test_city_pack_isolation.py`、`test_cities.py`、`test_multicity.py`）**28 passed**。
- D09（T013）：接入与核验指南文档写入 `docs/design/DESIGN-city-data-pack.md` §9，文档校验通过。

## 2. 规范文档与决策记录

- **规范主文档**：`docs/design/DESIGN-city-data-pack.md`（新建 untracked，当前工作区已就位）。
  - 覆盖：目录结构与 CSV 通用规则（§1）、`manifest.json` 字段约束与示例（§2）、`attractions`/`transport`/`crowd_index` 三表字段/必填/枚举/范围/坐标/引用完整性规则（§3）、封闭 13 个错误码与 `ValidationReport`/`ValidationError` 结构（§4，含固定 `code`/`dataset`/`file`/`row`/`field`/`message` 与 `datasets` 状态）、`import_pack` 导入语义与多城市隔离（§5）、公开契约零变化（§5.3）、合规与离线边界（§6）、CLI 用法与退出码（§8）、新城市接入与示范城市核验指南（§9，T013 追加）。
- **`docs/README.md` 登记**（tracked 修改仅 1 行新增）：在设计文档表中登记
  `| design/DESIGN-city-data-pack.md | 城市官方数据包规范：目录与 manifest、三类 CSV 字段校验、错误码与 ValidationReport、离线统一导入与多城隔离 |`。
- **`docs/decisions.md` 决策记录 D-010**（tracked 修改仅在文件末尾追加 `## D-010 城市官方数据包标准与离线统一导入`）：
  - 决策要点：静态数据包目录 `data/city-packs/<slug>/` + `schema_version="1.0"` + 不带「市」后缀规范城市名；数据集「文件+`source`+`retrieved_at`」与 `{missing:true, reason}` 二选一；纯文件零 DB/网络/LLM `validate_pack`；单事务原子 upsert `import_pack`（`(名称, 城市)` 关联三表、无坐标与空单元格保留原值、失败回滚、幂等、成功后 `cities.invalidate()`）；离线服务函数 + CLI（支持 `--check-only`）接入，不新增 HTTP 路由、不改 `/api/chat`、OpenAPI baseline 与 7 个前端入口；`resolve_city` 区名唯一城市才返回、多城歧义返回 `None`。
  - 被否方案（4 项）：每城专用脚本、在线管理 HTTP 端点（`POST /api/admin/city-packs/import`）、宽松城市名「市」后缀归一、区名歧义保持首命中。

## 3. 示范城市数据包与来源时间

- **数据包路径**：
  - `data/city-packs/chengdu/manifest.json`
  - `data/city-packs/chengdu/attractions.csv`
  - 只读来源：`data/raw/chengdu_attractions.csv`（未修改，`git diff` 为空）。
- **`manifest.json` 原文关键字段**：
  - `schema_version`: `"1.0"`，`city`: `"成都"`
  - `datasets.attractions.source`（原文）：
    `"四川省文化和旅游厅 A 级景区名录（仓库内 data/raw/chengdu_attractions.csv，提交 1b4f9ab）"`
  - `datasets.attractions.retrieved_at`（原文）：`"2026-10-29"`
  - `datasets.attractions.notes`（原文）：
    `"官方名录无坐标、票价与交通/人流数据；city 由源文件「成都市」规范为「成都」；retrieved_at 取原文件随仓库提交日期（commit 1b4f9ab，2026-10-29），原始下载时间未记录。"`
- **行数与字段实测**（本环节 `python -B` 只读复核）：`attractions.csv` 共 **103 行**数据（另有 1 行表头），表头为 `name,city,district,level,address,lon,lat,ticket_free,price_high,price_low`，全部行 `city == "成都"`，`lon/lat` 非空计数为 **0**（`ticket_free/price_high/price_low` 亦留空）。
- **`validate_pack("data/city-packs/chengdu")` 实测输出摘要**：
  - `ok=True`，`city='成都'`，`errors=[]`，`warnings=[]`。
  - `datasets` 摘要：
    - `attractions`: `status='present'`，`rows=103`，`source` 与 `retrieved_at` 同上原文；
    - `transport`: `status='missing'`，`reason` 原文：`"成都市官方开放平台未公开景区交通数据集；第三方转载源不合规，不采集（与既有 import_chengdu.py 记录的成都数据缺口一致）。"`
    - `crowd_index`: `status='missing'`，`reason` 原文：`"成都市官方开放平台未公开景区人流/饱和指数数据集；第三方转载源不合规，不采集（与既有 import_chengdu.py 记录的成都数据缺口一致）。"`
  - 校验为纯文件级操作，不打开数据库、零网络，`data/wtt.db` 复核时仍不存在。

## 4. 导入、幂等、回滚与隔离验证

以下结论均由 `tests/test_city_pack_import.py`、`tests/test_city_pack_validation.py`、`tests/test_city_pack_isolation.py`、`tests/test_city_resolve_ambiguous.py` 四个新增测试文件在临时库（`tmp_db` / `seed_beijing` fixture 或 `tmp_path`）上验证，并由 T014 全量回归（1340 passed / 0 failed）与 006 定向测试（108 passed）覆盖通过；测试证据文件路径见各条。

- **导入后注册表与数据边界**（`tests/test_city_pack_import.py`：`test_import_basic_registry_and_recommend`、`test_import_chengdu_demo_pack_and_repeat`）：
  - 导入示范包到临时库后，成都景区计数等于 103；`cities.city_names()`/`list_cities()` 出现成都且 `districts` 与包一致，`resolve_city("武侯区") == "成都"`，`cities.is_supported("成都")` 为 True；导入内部自动调用 `cities.invalidate()`，无需手工清缓存。
  - 推荐 `recommend.load_candidates(..., city="成都")` 与行程 `itinerary_flow.build_candidates({"destination":"成都", ...})` 候选 `city` 均为「成都」；`transport` 与 `crowd_index` 标记 `missing` 时不写入新行并列入 `missing_datasets`，按既有缺失降级逻辑运行。
  - 数据表写入边界：`app/services/city_pack.py` 仅执行 `attractions`、`transport`、`crowd_index` 三张表的 `INSERT`/`UPDATE`（grep 核对仅 6 处 SQL 写语句，无 `DELETE`），不写 `users`/`sessions`/`events` 等用户与行为表。
- **重复导入全 `unchanged` 与保坐标/空值不覆盖**（`tests/test_city_pack_import.py`：`test_import_idempotent_preserves_coords`、`test_import_chengdu_demo_pack_and_repeat`、`test_import_updates_changed_level`）：
  - 同一包第二次导入 `inserted=0`，三类已提供数据集全部计 `unchanged`，库内行数不变；有非空字段变化时才计 `updated`。
  - 预置库内坐标后导入无坐标包（成都包 `lon/lat` 为空）保留原坐标，不覆盖为空；空单元格不覆盖已有非空值。
  - CLI 幂等与退出码：`test_cli_main_import_idempotent`、`test_cli_main_bad_pack_zero_write`、`test_cli_subprocess_check_only`（`--check-only` 退出码 0/1 且不触库）。
- **缺目标库引用回滚与触发器异常回滚零残留**（`tests/test_city_pack_import.py`）：
  - 引用目标库补查：`test_import_reference_existing_in_db`（引用不在包内但目标库同城已有的景区可成功导入）；`test_import_missing_reference_rolls_back`（引用包内与目标库均不存在的景区 → `ok=False` 且含 `code="missing_reference"`，已插入景区一并 SAVEPOINT 回滚，三表对应城市行数均为 0、注册表无该城市）。
  - SQLite 触发器异常回滚：`test_import_sqlite_error_rolls_back`（在 `transport` 上建 `BEFORE INSERT ... SELECT RAISE(ABORT, 'boom')` 触发器，导入第二批抛 `IntegrityError` 时不向调用方抛裸异常，返回 `ok=False` 并回滚，`attractions`/`transport`/`crowd_index` 残留行数均为 0，城市注册表无残留）。
  - 坏包校验失败零写入：`test_import_validation_failure_zero_write`（如 `level="9A"` 非法枚举，`import_pack` 先经 `validate_pack` 拦截返回 `ok=False`，不调用 `connect()`，全表快照与导入前完全一致，注册表不变）。
  - 纯校验零副作用：`city_pack.py` 为纯 stdlib 文件读写、代码无网络调用；测试通过 monkeypatch 封禁 DB 连接（`sqlite3.connect`/`db.connect`）并断言库与输入文件哈希不变（`tests/test_city_pack_validation.py` 的 `test_zero_side_effects_no_db_no_network_and_input_unchanged`）。
- **同名景点、同名区隔离与歧义返回 `None`**（测试证据路径与用例）：
  - `tests/test_city_pack_import.py`：`test_import_same_name_attraction_isolated`（两城同名景区各自独立成行/更新不串城）、`test_import_missing_datasets_degrade`。
  - `tests/test_city_pack_isolation.py`：`test_same_name_spot_crowd_metro_and_fields_isolated`（两城都有「人民公园」，各自 `crowd`/`metro` 不互串）、`test_build_candidates_and_itinerary_do_not_mix_cities`（`load_candidates`/`build_candidates`/`build_itinerary` 不混城市）、`test_city_registry_districts_isolated`（共有同名区与独有区在 `districts` 中归属正确）、`test_agent_facts_only_return_target_city`（`agent_facts.fetch_facts` 只返回本城景点）、`test_chengdu_pack_manifest_and_design_doc_traceability`。
  - `tests/test_city_resolve_ambiguous.py`：`test_shared_district_full_name_is_ambiguous`（两城同名区 `resolve_city("朝阳区") is None`）、`test_short_name_ambiguity_across_district_and_county`（「鼓楼区」/「鼓楼县」同简称歧义返回 `None`）、`test_unique_district_still_resolves`（唯一区名正常解析）、`test_city_name_takes_precedence_over_district`（城市名优先于区名）、`test_is_supported_false_for_ambiguous_district`（歧义时 `is_supported` 为 False）、`test_exact_city_and_alias_behavior_unchanged`（城市全名与别名不变）。

## 5. 公开契约与写域边界

- **OpenAPI baseline 未变**：`tests/baseline/openapi-baseline.json` 基线 SHA256 与 D11 复核、本环节 T016 只读复算三者一致，均为
  `f18fe13fb8e34e24a2e255e73a308656ad749e1ce038307d037b2cfaf58f7e57`；`git diff -- tests/baseline/openapi-baseline.json` 输出为空。
- **无新 HTTP 路由、`/api/chat` 不变**：`app/routers/`、`app/main.py`、`app/services/recommend.py`、`app/services/itinerary_flow.py` 的 `git diff` 全为空；导入只通过离线服务函数 `import_pack` 与离线 CLI `python -m app.scripts.import_city_pack` 提供。
- **`/api/chat` 与 7 个前端入口不变**：`web/` 源文件 diff 为空；7 个入口 `index.html`、`chat.html`、`me.html`、`login.html`、`console.html`、`console-denied.html`、`admin.html` 名称与 `assets/` 契约由 `tests/test_frontend_contract.py` 14 passed（与 OpenAPI 合计）及 `pnpm build` 成功生成 7 入口共同确认。
- **T016 写域复核结论（本环节只读实测）**：
  - tracked 修改只有 **3 项**：`app/services/cities.py`、`docs/README.md`、`docs/decisions.md`。
    - `app/services/cities.py`：`git diff` 仅含 `resolve_city` 函数 docstring 第 3 条说明更新与第 3 步「区名匹配」分支变更（收集 `matched_cities` 集合，唯一城市返回、多城歧义返回 `None`），第 1/2/4 步与其他函数零改动。
    - `docs/README.md` 仅新增 1 行设计文档登记；`docs/decisions.md` 仅追加 D-010 一节。
  - `docs/design/DESIGN-city-data-pack.md` 为预期新建 untracked 文件（与任务书 D12 第 16 行约定一致）。
  - 新建 untracked 预期代码/数据/测试产物齐全：`app/services/city_pack.py`、`app/scripts/import_city_pack.py`、`data/city-packs/chengdu/manifest.json`、`data/city-packs/chengdu/attractions.csv`、4 个 `tests/test_city_*.py` 新文件，以及 `specs/006-city-data-pack/**`（本文件写入后也归入该项）。其余 untracked（`.opencode/`、`.specify/`、`handovers/`、`project-plan.md`、`sessions.md`、`docs/research/` 2 份、`specs/003-external-agent-testbench/`）均为任务书列明的既往豁免项。
  - 禁改清单 diff 全为空：`app/routers/`、`app/main.py`、`app/services/recommend.py`、`app/services/itinerary_flow.py`、`app/scripts/import_data.py`、`app/scripts/import_chengdu.py`、`wtt_core/`、`tests/baseline/`、`web/` 源文件、`data/raw/`、既有 tracked 测试文件（`git diff --name-only -- tests/` 输出为空，没有任何 `tests/test_*.py` 既有文件出现在 `git diff --name-only` 中）。
  - `data/wtt.db` **不存在**；未执行 `git add`/`commit`/`push`。

### T016 核对命令与实际输出摘录

1. `git diff --name-only` 实际完整输出（本证据文件写入前执行）：

   ```text
   app/services/cities.py
   docs/README.md
   docs/decisions.md
   ```

2. `git status --porcelain -uall` 实际输出分类摘要（完整 untracked 均在上面逐项核对；tracked 段原文）：

   ```text
    M app/services/cities.py
    M docs/README.md
    M docs/decisions.md
   ```

   其后 `??` 项在写本证据文件前为 **68** 个、写入后为 **69** 个（含本文件），全部为 D12 写域规则允许的 006 新产物或既往豁免 untracked，无一落在禁改清单。

3. 禁改清单与既有 tracked 测试 diff 核对命令及实际输出：

   ```text
   > git diff --name-only -- app/routers app/main.py app/services/recommend.py app/services/itinerary_flow.py app/scripts/import_data.py app/scripts/import_chengdu.py wtt_core tests/baseline web
   （无输出）

   > git diff --name-only -- tests/
   （无输出）
   ```

4. `git diff --stat` 实际输出：

   ```text
    app/services/cities.py | 12 +++++++++---
    docs/README.md         |  1 +
    docs/decisions.md      | 14 ++++++++++++++
    3 files changed, 24 insertions(+), 3 deletions(-)
   ```

5. `data/wtt.db` 检查（PowerShell `Test-Path data/wtt.db` 分支输出）：`data/wtt.db absent`。

## 6. 离线、安全与真实库状态

- **默认零真实 LLM / 零网络**：`validate_pack` 为纯 stdlib 文件级解析（纯文件、不连库、不发网络请求）；`import_pack` 仅操作 SQLite 三张数据表；`--check-only` 不打开数据库；测试通过 monkeypatch/临时库 fixture 与隔离默认库机制运行。`city_pack.py` 为纯 stdlib 文件读写、代码无网络调用；测试（`tests/test_city_pack_validation.py::test_zero_side_effects_no_db_no_network_and_input_unchanged`）通过 monkeypatch 封禁 DB 连接（`sqlite3.connect`/`db.connect`）并断言库与输入文件哈希不变。本 T016/T017 环节全程零网络、未调用任何真实 LLM 服务。
- **真实库 `data/wtt.db` 状态**：T001 基线、D10 T014 全量回归前后、D11 T015 契约/前端验证前后，以及本 T016 复核时，`data/wtt.db` 均不存在（未创建、未修改，满足「不存在或字节不变」判据中的 absent 状态）。
- **无密钥/敏感信息写入**：成都数据包、代码、文档与证据文件均不含 API Key、Token、账号口令等敏感信息；CLI 不输出密钥，导入失败错误信息仅含可读业务/库表错误说明，不泄露敏感凭证；不采集媒体/点评爬虫或逆向数据源。
- **不触用户与行为表**：导入 SQL 写语句只针对 `attractions`、`transport`、`crowd_index`，不触碰 `users`、`sessions`、`events` 等用户与行为表；测试中的库快照断言确认坏包/回滚场景其他表零变化。

## 7. 已知局限与非目标

### 7.1 已知局限（诚实保留，不编造）

1. **交通与人流官方未公开**：成都市官方开放平台未公开景区交通（`transport`）与人流/饱和指数（`crowd_index`）数据集，第三方转载源不合规不采集；manifest 以 `missing: true` + `reason` 如实声明，入库不新增这两类数据，推荐与行程走既有缺失降级逻辑。
2. **名录无坐标（亦无票价）**：官方 103 行 A 级景区名录不含经纬度与票价，`lon/lat/ticket_free/price_high/price_low` 留空；依赖坐标的距离计算/排序或地图展示按既有缺失坐标行为降级（若库内同名同城景区已有坐标，导入保留原坐标）。
3. **源数据个别行政区笔误原样保留**：源名录中的 `江堰市`（实测「灌县古城」1 行，另有 3 行规范为「都江堰市」）与 `浦江县`（实测「石象湖景区」1 行）按官方源逐字保留，未擅自篡改以保证可追溯与审计一致性。已知影响：区名匹配与源归属检索对这些笔误值敏感——用户输入正确「蒲江县」在仅依赖笔误区名记录的场景下可能仅靠区名解析不到成都（`江堰市` 同理影响规范区名联想），建议后续以「行政区别名映射」独立立项统一治理。
   - 补充实测校准（避免误读）：当前 `attractions.csv` 中另有 3 行（成佳茶乡旅游景区、成都蒲江樱桃山旅游景区、成都战役纪念馆）的 `district` 已是规范「蒲江县」，因此完整导入这 103 行后 `resolve_city("蒲江县")` 可借这 3 行命中成都；真正持续存在的不一致是「石象湖景区」单条记录的 `district="浦江县"` 与规范区名不一致。`resolve_city` 歧义修复（多城同名区返回 `None`）与行政区别名映射属于不同层面，后者不在本期范围内。
4. **`retrieved_at` 取仓库提交日期而非原始下载时间**：`retrieved_at="2026-10-29"` 对应源文件随仓库提交日期（commit `1b4f9ab`），原始下载时间未记录，已在 manifest `notes` 与规范 §9.3 明示，未用导入日冒充。

### 7.2 非目标（本期明确不做）

- **联网补坐标**：不接高德/百度等在线地理编码、不联网抓取坐标（涉及 API Key、配额与外部审批，需单独批准立项）。
- **全国 300+ 城市批量接入**：本期仅交付规范 + 离线校验/导入工具链 + 成都单城示范包，不批量生成或导入全国 300+ 城市数据。
- **多源证据模型 / 交叉验证**：不构建多来源字段级证据链与跨源交叉验证模型，属 G2 后续阶段范围。
- **信源权重学习**：不做基于信源权重的自动取舍/学习机制，属 G2 后续阶段范围。
