# Dispatch D01：T001–T003 离线基线 + 城市官方数据包规范文档（B01）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **对应 tasks.md**：T001、T002、T003
- **目标**：确认 006 开工前离线基线绿并记录变更前对照快照；按已冻结契约写出面向使用者的《城市官方数据包规范》设计文档、登记文档索引、追加决策记录 D-010。
- **必读输入**（只读）：
  - `specs/006-city-data-pack/contracts/city-data-pack-contracts.md`（C1/C2/C3/C7）
  - `specs/006-city-data-pack/data-model.md`（§2 Manifest、§3 CSV、§4 ValidationReport/ErrorCode、§7 字段约束索引）
  - `specs/006-city-data-pack/research.md`（R1/R3/R4/R5/R6）、`plan.md`
  - `docs/README.md`（现有表格格式）、`docs/decisions.md`（现有 D-xxx 格式，最新编号 D-009）
  - `.gitignore`、`tests/conftest.py`

## 写域（只允许修改/新建以下文件）

1. `docs/design/DESIGN-city-data-pack.md`（新建）
2. `docs/README.md`（只在「设计文档」表加一行登记 `design/DESIGN-city-data-pack.md`，不改其他行）
3. `docs/decisions.md`（只在末尾追加 `D-010` 段，不改既有条目）

禁止碰：任何代码、`app/`、`tests/`、baseline、`data/`、`specs/`（除不修改本任务书）、`wtt_core/`；禁止 `git add`/`commit`/`push`；禁止跑任何联网命令或调用 LLM；绝不创建/写入 `data/wtt.db`。

## 执行内容

1. **T001 基线验证**：跑全量离线 pytest（见验证命令），记录 passed/failed 数与耗时；运行前后确认仓库 `data/wtt.db` 不存在（若事先存在则记录字节/SHA256 且运行后不变；若运行后新出现非预期文件立即停止并如实报告）。
2. **T002 只读对照快照**（不新建仓库文件，结果写进回报）：
   - `tests/baseline/openapi-baseline.json` 的 SHA256；
   - `test_openapi_contract.py`、`test_frontend_contract.py`、`node --test web/tests/walks.test.js` 的当前通过状态；
   - `git status --porcelain -uall` 与 `git diff --name-only` 当前输出（预期除既有豁免 untracked 与 006 规格目录外无 tracked 改动）；
   - 确认 `.gitignore` 不会忽略 `data/city-packs/`（`.gitignore` 只忽略 `data/*.db` 等）。
3. **T003 规范文档** `docs/design/DESIGN-city-data-pack.md`，必须包含以下章节（标题可微调但内容齐全）：
   - **1. 适用范围与目录结构**：`data/city-packs/<slug>/`，`manifest.json` + `attractions.csv`/`transport.csv`/`crowd_index.csv`；UTF-8/UTF-8-SIG、空行忽略、多余列忽略并给 warning、必需列齐全；存在数据集 0 行报错。
   - **2. manifest.json 字段规范**：`schema_version`（必须 `"1.0"`）、`city`（非空，规范城市名不带「市」后缀）、`datasets` 三固定键齐全；每个数据集二选一：存在 `{file, source, retrieved_at, notes?}`（`file` 非空、无路径穿越、文件存在；`source` 非空；`retrieved_at` 为 `YYYY-MM-DD` 或 ISO 8601，不得用导入日冒充，推断依据写 `notes`）或缺失 `{missing: true, reason}`（`reason` 非空）；禁止混用/都缺。给出完整 JSON 示例（直接用成都示例结构）。
   - **3. 数据集 CSV 字段与校验规则表**：三张表逐列列出「列名 / 必填 / 类型与约束 / 目标库列」。至少写清：景区必填 `name`(≤100)/`city`(==manifest.city)/`district`(≤50,非空)/`level`(∈1A,2A,3A,4A,5A)，可选 `address`(≤200)、`lon/lat`（成对、数值、`lon∈[73,135]`、`lat∈[18,54]` 中国范围可检出经纬度颠倒）、`ticket_free`（空/0/1）、`price_high/price_low`（数值≥0）；transport `attraction_name` 必填及文本列≤200、`level` 若填合法；crowd `name`/`saturation`(∈[0,100])/`ts`（ISO 8601 日期时间，`YYYY-MM-DD` 接受补 `T00:00:00`）；所有表 `(名称, 城市)` 包内唯一；transport/crowd 的 `(名称, 城市)` 引用包内或目标库同城景区。
   - **4. 错误码与 ValidationReport**：固定 13 个错误码表（`missing_file`、`missing_metadata`、`invalid_metadata`、`encoding_error`、`missing_header`、`empty_dataset`、`missing_field`、`invalid_type`、`invalid_enum`、`out_of_range`、`city_mismatch`、`duplicate_key`、`missing_reference`）及各自触发场景；ValidationReport 字段（`ok/city/schema_version/datasets/errors/warnings`）与 `ValidationError` 字段（`dataset/file/row/field/code/message`），行号为 CSV 物理行号（header=1、首数据行 `row=2`），单行多错全报；校验纯文件级、零 DB/网络/LLM、不修改输入、失败零写入。
   - **5. 导入语义与多城市隔离**：`import_pack` 单事务 upsert（attractions 按 `(name,city)` 保留未提供的坐标、空票价字段保留原值；transport/crowd 空单元格保留原值），`counts{inserted,updated,unchanged}`、`missing_datasets`，幂等、失败整体回滚、成功 `cities.invalidate()`；三表按 `(名称, 城市)` 关联，城市注册表从 `attractions.city` 派生；`resolve_city` 顺序：城市名完全匹配 → 城市名包含 → 区名（**唯一城市才返回，多城同名区/同名简称歧义返回 `None`**）→ 别名；不新增 HTTP 端点/路由，不改 `/api/chat` 与 OpenAPI baseline 与 7 前端入口。
   - **6. 合规与离线边界**：官方开放数据/公开名录来源；不采媒体平台、不用逆向 MCP、不编造缺失数据、缺失类显式 `missing+reason`；默认零网络/零真实 LLM/零真实 `data/wtt.db`；联网补坐标属单独审批范围。
   - **7. 示范城市成都摘要（预告/规范对照）**：成都包位置、103 行官方名录、来源与 `retrieved_at` 口径说明（详见 D09 再补完整接入指南，本包只需在规范里以成都 manifest 为示例）。
   - **CLI 使用方式**：写出 `python -m app.scripts.import_city_pack --pack data/city-packs/chengdu --check-only` 与不带 `--check-only` 的导入命令、退出码约定（0 成功 / 1 失败）。
4. `docs/README.md` 设计文档表加一行；`docs/decisions.md` 末尾按现有「决策 / 为什么 / 被否」三段格式追加 `D-010 城市官方数据包标准与离线统一导入`：被否写每城专用脚本、在线管理 HTTP 端点、宽松城市名「市」后缀归一、区名歧义保持首命中。

## 可机检验收判据

- 基线全量 pytest 退出码 0（0 failed）；运行前后 `data/wtt.db` 不存在或字节未变。
- `docs/design/DESIGN-city-data-pack.md` 存在且非空，含 13 个错误码字符串、`retrieved_at`、`manifest.json`、`--check-only`、`73`、`135`、`18`、`54` 与三张 CSV 文件名。
- `docs/README.md` 含 `design/DESIGN-city-data-pack.md`；`docs/decisions.md` 含 `D-010` 且保留原有 D-001…D-009。
- `git diff --name-only` 中 tracked 改动**只有** `docs/README.md`、`docs/decisions.md`（新建文档显示为 untracked）；无任何代码/测试/baseline 改动。

## 验证命令（在仓库根执行）

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
node --test web/tests/walks.test.js
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q
```

另用 `.venv/Scripts/python.exe -c` 校验 `openapi-baseline.json` 的 SHA256 与文档关键字符串存在；只读 `git status --porcelain -uall` / `git diff --name-only`。

## 体量估计

约 12 分钟：1 条全量测试链 + 只读快照 + 3 份同属 docs 的文档写作，单 coder 单轮可完成。

## 回报格式（只回报一次，禁只读一句就结束）

结论（通过/未通过 + 各项结果） → 证据路径（3 个文件路径 + 测试命令关键数字输出） → 下一步建议。若中途遇阻，继续把本任务内能做的做完再一次性回报，禁止只表态。
