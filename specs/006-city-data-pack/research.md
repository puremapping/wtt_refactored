# Phase 0 Research: 城市官方数据包标准与示范城市接入

**Date**: 2026-12-25 | **Feature**: `specs/006-city-data-pack/` | **Spec**: [spec.md](./spec.md)

本特性是在**既有三张城市数据表与城市注册表之上**加「数据包规范 + 离线校验 + 统一导入」，不引入新框架、新数据库、新外部服务。所有未知项均由 orchestrator 离线只读核对当前代码/仓库数据解决（零真实 LLM/网络/业务库），未派外部调研 agent——没有新技术选型。代码事实来自 `app/core/db.py`（`attractions`/`transport`/`crowd_index` 三表与 `city` 列迁移）、`app/services/cities.py`（从 `attractions.city` 派生城市/区名、`resolve_city`）、`app/services/recommend.py`（`(名称, 城市)` join）、`app/services/itinerary_flow.py`（候选与 `transport` 城市过滤）、`app/scripts/import_data.py`、`app/scripts/import_chengdu.py`、`data/raw/chengdu_attractions.csv`、`tests/test_multicity.py`、`tests/test_cities.py`。

---

## R1. 数据包格式：目录 + manifest.json + 三类 CSV，字段对齐既有三张表

### Decision

一座城市的数据包 = 仓库内目录 `data/city-packs/<slug>/`：

- `manifest.json`：`schema_version`（`"1.0"`）、`city`（规范城市名，如 `成都`）、`datasets` 对象，键固定为 `attractions` / `transport` / `crowd_index`；每个数据集二选一：
  - 存在：`{ "file": "<csv 文件名>", "source": "<官方来源与获取方式>", "retrieved_at": "<YYYY-MM-DD 或 ISO 8601>", "notes"?: "..." }`
  - 缺失：`{ "missing": true, "reason": "<缺失原因>" }`
- 数据集 CSV（UTF-8 / UTF-8-SIG，逗号分隔，首行 header）：
  - `attractions.csv`：`name,city,district,level,address,lon,lat,ticket_free,price_high,price_low`
  - `transport.csv`：`attraction_name,city,district,level,metro,bus,highway,branch_road,airport,railway,town`
  - `crowd_index.csv`：`name,city,saturation,ts`

### Rationale

- 既有三张表的列名与语义已经在 `app/core/db.py::SCHEMA` 冻结（`attractions.name/city/level/district/address/lon/lat/ticket_free/price_high/price_low`、`transport.attraction_name/city/district/level/metro/bus/highway/branch_road/airport/railway/town`、`crowd_index.name/city/saturation/ts`）；数据包列与之对齐，导入就是确定性映射，不需要转换层或新表。
- 仓库既有官方数据就是 CSV（`data/raw/chengdu_attractions.csv`，`seq,name,city,district,level,address`），`import_data.py`/`import_chengdu.py` 也都用 `csv` 模块；CSV 可直接人工审阅、diff 与追溯，比二进制 xlsx 更可审计，且避免引入 `openpyxl`/`pandas` 依赖。
- 元数据（来源/时间/缺失原因）是结构化字段而非注释，放 `manifest.json` 可被校验器机器检查，满足 FR-002「来源/时间缺失 → 拒绝」与 FR-007「缺失显式标注」。
- `missing` 与「存在但 0 行」语义不同：前者是有意声明官方未公开，后者是坏数据（校验报 `empty_dataset`）。

### Alternatives considered

- **单个大 JSON 包（所有数据集 + 元数据一个文件）**：结构紧凑，但 100+ 行景区会变成巨型 JSON、不便人工审阅与按数据集 diff，也不贴合仓库现有 CSV 官方数据与既有导入脚本习惯。**否决**。
- **继续每城一个专用 Python 脚本（如 `import_chengdu.py`）**：零抽象，但每接一城写一套脚本与手工约定，无统一校验、无来源时间要求，正是本特性要消除的「接城市靠零散脚本」。**保留旧脚本不删，但新接入统一走数据包 + 统一通道**（spec Assumptions）。
- **xlsx/多表 Excel 包**：与部分官方发布格式接近，但需要 `openpyxl`（新依赖/重解析）且不便 diff/追溯。**否决**；CSV 足够覆盖景区/交通/人流三表。
- **YAML manifest**：需要新依赖（PyYAML）或手写解析；JSON 是 stdlib。**否决**。

---

## R2. 校验：独立纯文件校验函数，零写入零 DB，结构化报告逐条定位

### Decision

`app/services/city_pack.py` 提供 `validate_pack(pack_dir) -> dict`（ValidationReport）：只读文件（manifest + 各存在数据集 CSV），不打开数据库、不联网、不调用模型、不修改输入文件。报告含 `ok/city/schema_version/datasets/errors/warnings`，每条错误带 `dataset/file/row?/field?/code/message`；错误码集合固定（见 contracts C3）。校验与导入是两个函数，导入前必先校验；CLI 可 `--check-only` 只校验。

校验规则要点：
1. manifest 存在、可解析、`schema_version=="1.0"`、`city` 非空；三个数据集键齐全，每个二选一合法（存在：`file` 非空且文件存在、`source` 非空、`retrieved_at` 为合法日期/时间；缺失：`missing==true` 且 `reason` 非空）。
2. CSV 可解码（UTF-8/UTF-8-SIG；无法解码报 `encoding_error`）、header 必需列齐全（`missing_header`）、存在数据集至少 1 行（`empty_dataset`）。
3. 逐行字段校验：必填非空、类型（数值/整数）、枚举（`level ∈ {1A,2A,3A,4A,5A}`、`ticket_free ∈ {"",0,1}`）、范围（`saturation∈[0,100]`、票价≥0、长度上限）、坐标成对且落中国范围（`73≤lon≤135, 18≤lat≤54`，可检出经纬度颠倒）、`ts` 为 ISO 8601 日期时间。
4. `city` 必须等于 `manifest.city`（`city_mismatch`），不做「市」后缀模糊归一（由数据包制作者在生成时规范）。
5. `(名称, 城市)` 包内唯一（`duplicate_key`）；transport/crowd 的 `(名称, 城市)` 必须引用本包景区（`missing_reference`）；跨数据集引用到目标库已有景区的补充检查在导入时做。

### Rationale

- 校验是「坏数据进不来」的关口，必须与写库解耦：只读文件、零 DB 才能保证「校验失败零写入」（SC-002）并让 `--check-only` 在任何环境安全运行。
- 结构化错误（文件/行/字段/错误码）可被测试逐条断言，也直接给维护者可读反馈（FR-003/FR-004）。
- 中国经纬度范围检查是本产品（中国文旅）能可靠检出「经纬度颠倒」的最简确定性规则（经纬度互换后 `lon` 落 18–54 而 `lat` 落 73–135，必越界）；不用启发式阈值。

### Alternatives considered

- **校验与导入合在一处、边导入边校验**：省一次解析，但失败时可能已写部分行（违反零写入），且无法单独 `--check-only`。**否决**。
- **用 pydantic 模型校验**：依赖已有但引入模型类与序列化开销，且 CSV 行级错误定位（行号/字段）需额外胶水；std lib 显式校验更直接、错误码可控。**否决**（不新增模型层）。
- **只在文档约定、不做代码校验**：违反宪法 II「代码负责约束」，脏数据照样进库。**否决**。
- **城市名宽松归一（接受「成都市」自动去「市」）**：方便但隐式魔法，可能掩盖真实错配（如「成都」vs「成都都」）；改为数据包生成时显式规范并在文档说明。**否决**。

---

## R3. 示范城市：成都（仓库内已有官方名录），交通/人流如实标注缺失

### Decision

示范城市 = **成都**。数据包 `data/city-packs/chengdu/`：
- `attractions.csv`：由 `data/raw/chengdu_attractions.csv`（四川省文化和旅游厅 A 级景区名录，103 行，随仓库提交 `1b4f9ab`，2026-10-29）生成：`city` 列「成都市」规范为「成都」，保留 `name/district/level/address`，不填 `lon/lat/ticket_free/price_*`（名录无此数据）；源数据字段原样保留（包括「江堰市」「浦江县」等官方名录笔误，不擅改）。
- `manifest.json`：`attractions` 的 `source` 写明官方名录与仓库内原文件、`retrieved_at: "2026-10-29"`（以仓库提交日期为记录；`notes` 注明原始下载时间未记录）；`transport`/`crowd_index` 为 `missing: true` + 原因（成都市官方开放平台未公开景区交通/人流数据集；第三方转载源不合规，不采集——与 `import_chengdu.py` 文档一致）。

### Rationale

- `data/raw/chengdu_attractions.csv` 是仓库内现成的官方名录，来源清楚、行数稳定（103）、字段与数据包景区表兼容，零联网即可生成示范包（符合「默认离线」与「可追溯」）。
- `import_chengdu.py` 已明确记录成都**没有** transport / crowd_index 官方数据且不得用第三方转载源；本特性正好用数据包规范把这一缺口**结构化标注**（而不是靠脚本注释），是 FR-007 的真实样例。
- 不联网补坐标（高德地理编码属外部服务与配额，spec 明确不在默认流程）；包内坐标留空，依赖坐标的排序/地图按既有缺失行为降级（既有行为，不改）。
- 记录时间用仓库提交日期并在 `notes` 如实说明「原始下载时间未记录」，不把导入日冒充获取时间（FR-002）。

### Alternatives considered

- **示范城市选北京**：北京数据在 `.research/`（被 `.gitignore` 忽略、不在仓库），且已有 `import_data.py` 历史脚本；无法离线从仓库内合规来源生成示范包。**否决**。
- **选一个全新城市（需联网抓官方数据）**：违反「默认离线」与不抓取边界。**否决**。
- **为成都编造交通/人流/坐标数据填满三表**：违反诚实与合规边界（spec FR-007/FR-012）。**否决**。
- **用 `import_chengdu.py` 的高德补坐标结果作为示范包**：需要联网与 `AMAP_KEY` 配额，且结果不在仓库可追溯。**不在本期**；未来可作为单独审批的补充步骤。

---

## R4. 导入通道：服务函数 + 离线 CLI（`app/scripts/`），不新增 HTTP 端点

### Decision

- 服务函数 `app/services/city_pack.py::import_pack(pack_dir, conn=None)`：先 `validate_pack`，不过则返回失败报告且不写；通过则在**单个 SQLite 事务**内按 `(名称, 城市)` upsert `attractions`/`transport`/`crowd_index`，补做「transport/crowd 引用目标库同城已有景区」检查，全部成功提交，任何错误回滚；返回 `ImportSummary`；导入后调用 `cities.invalidate()`。
- 薄 CLI `app/scripts/import_city_pack.py`：`python -m app.scripts.import_city_pack --pack data/city-packs/chengdu [--check-only]`；打印可读摘要/错误，退出码 0/1；`--check-only` 只校验不写库；默认通过 `db.connect()` 写本地库（与 `import_data.py`/`import_chengdu.py` 同类，用户显式运行）。
- 不新增 HTTP 路由、不改 `app/main.py`、不改 OpenAPI baseline、不改前端。

### Rationale

- 导入是运维/数据治理动作（接新城市的人运行一次），不是终端用户功能；既有数据导入都是 `app/scripts/` 脚本模式（`import_data.py`、`import_chengdu.py`、`fetch_chengdu.py`）。CLI 零新契约面、零鉴权面，不扩大公开 API。
- 单事务保证原子性（`app/core/db.py::connect()` 已带 `commit`/`rollback`）；upsert 按 `(名称, 城市)` 与 `import_chengdu.py` 的判重口径一致，并沿用「不覆盖已补坐标」经验。
- `cities.invalidate()` 是既有缓存失效入口（`cities.py`），导入后必须调用；跨进程（CLI 独立进程）天然无缓存，测试内同进程调用时依赖 `invalidate()`。
- 服务函数与 CLI 分离，测试直接调函数（临时库/注入 conn），不依赖子进程。

### Alternatives considered

- **新增管理 HTTP 端点（如 `POST /api/admin/city-packs/import`）**：需鉴权（`ADMIN_TOKEN`/角色）、新 OpenAPI 契约与 baseline 变更、限流与越权测试面，收益低（导入是低频离线动作）。**否决**。
- **改造/删除旧脚本 `import_data.py`/`import_chengdu.py`**：扩大写域与回归面，且旧脚本各有历史输入（`.research/` xlsx、高德补坐标）；本特性不要求替换旧脚本，新接入以统一通道为准。**暂不动旧脚本**。
- **用 `sqlite3.executescript` 拼接 SQL 导入**：易受字段内容影响且不便参数化；用 `executemany`/参数化 `execute`。**否决**。
- **导入前自动备份/重建库**：破坏既有数据风险大且非必需（单事务回滚已足够）。**否决**。

---

## R5. 跨城同名行政区：`resolve_city` 区名歧义显式返回 `None`

### Decision

修改 `app/services/cities.py::resolve_city` 的**第 3 步（区名匹配）**：收集所有命中区名的城市（`dist in d` 或去后缀简称命中），若命中**唯一城市**则返回它；若命中**多个不同城市**（同名区/同名简称）则返回 `None`（歧义不猜）。第 1/2/4 步（完全等于城市名 / 城市名包含 / 别名）顺序与语义不变，因此「去北京朝阳区」仍先命中城市名「北京」→ 北京。

### Rationale

现状第 3 步 `for c in list_cities(): ... return c["city"]` 返回**列表里第一个命中城市**（按景区数降序）；当两城都有「朝阳区」/「鼓楼区」等同名区时，只说区名会串到景区更多的那个城市（违反 spec FR-008 与宪法 III）。单城或唯一区名场景不受影响；带城市名的表达已在前一步命中城市，不受影响。

### Alternatives considered

- **保持首命中**：多城同名区会串数据，违反 spec/宪法。**否决**。
- **维护「区名 → 城市」额外映射表/城市别名配置**：需要第二份真相且与「区名从数据派生」原则冲突。**否决**。
- **区名歧义时默认取景区最多的城市**：仍是猜，会串数据；要求用户明说城市更安全。**否决**。

---

## R6. 规范文档落点：`docs/design/DESIGN-city-data-pack.md` + `docs/README.md` + `docs/decisions.md` D-010

### Decision

- 数据包规范文档放 `docs/design/DESIGN-city-data-pack.md`（字段定义、校验规则、来源/时间要求、缺失标注、目录与示例、接入步骤、已知缺口），在 `docs/README.md` 设计文档表登记一行。
- `docs/decisions.md` 追加 `D-010`（城市官方数据包标准 + 统一导入通道，被否：每城专用脚本、在线管理端点、宽松城市名归一），遵守宪法工作流第 8 条「修改核心逻辑或推翻既有方案时追加决策记录」。

### Rationale

`docs/README.md` 写作约定「新建文档放进对应子目录，不放 docs/ 根」；规范属设计文档 → `design/`。`decisions.md` 记录「选了 A 否了 B」型决策（数据包格式、导入通道、区名歧义）。

### Alternatives considered

- **规范只放 `specs/006-city-data-pack/`**：specs 是过程产物，接城市的人日常查规范应在 `docs/`（constitution Additional Constraints：新增设计文档进入 `docs/` 子目录并更新 `docs/README.md`）。**否决**。
- **放 `README.md`**：README 是「怎么跑」单一真相源，数据包规范是设计文档且内容较长，放 `docs/design/` 更合适，README 可留一句指针（可选）。**否决**。

---

## 未决项处置

无 `NEEDS CLARIFICATION` 遗留：数据包格式（目录 + manifest + CSV）、校验实现（纯文件校验 + 结构化报告）、示范城市（成都，官方名录现成，缺失类如实标注）、导入通道（服务函数 + 离线 CLI）、区名歧义（返回 `None`）、文档落点（docs/design + decisions D-010）均有基于现有代码与仓库数据的合理默认与被否方案。函数签名/错误码细节见 [contracts/city-data-pack-contracts.md](./contracts/city-data-pack-contracts.md)，实体/字段/约束见 [data-model.md](./data-model.md)。
