# Quickstart Validation: 城市官方数据包标准与示范城市接入

**Feature**: `specs/006-city-data-pack/` | **Date**: 2026-12-25

> ⚠️ **计划指南（实施前）**：本文件是 `/speckit.plan` 产出的离线验收路径，对应 spec FR-001～FR-012 与 SC-001～SC-006。006 尚未实现、任务未拆分（`tasks.md` 待 `/speckit.tasks`）；以下命令与测试文件为 implement/reviewer 的验收清单，**当前运行会因模块/数据包/用例不存在而失败**，不作为已通过证据。实施完成后由 coder 回报、reviewer 只读复核并在 `validation-evidence`（如需要）留痕。

## 1. 环境前提

- 仓库根：`D:\fs\workspace\projects\wtt_refactored_devprojectsystem`；Python 解释器 `.venv/Scripts/python.exe`。
- 所有 pytest 必须加 `-o addopts=""`（项目既有 addopts 会干扰），例：
  `.venv/Scripts/python.exe -m pytest <files> -o addopts="" -q`
- 默认全程**零真实 LLM、零网络、零真实 `data/wtt.db`**：新增测试用 `tests/conftest.py` 的临时库隔离（`tmp_db`/`seed_beijing` 等 fixture）或注入连接。
- 无前端改动；前端回归 `node --test web/tests/walks.test.js` 与 `cd web && pnpm build` 应原样通过。

## 2. 计划新增的离线测试（写域以 `/speckit.tasks`/任务书为准）

| 测试文件（拟） | 覆盖 | 对应 |
|---|---|---|
| `tests/test_city_pack_validation.py` | `validate_pack`：合法包（含三类数据集正例）通过；≥15 类坏包全部拒绝并定位到 `dataset/file/row/field/code`——缺 manifest/缺键/坏 schema_version/坏 retrieved_at/混用 missing/空 reason/缺文件/路径穿越/编码错误/缺 header/空数据集/缺必填/坏枚举/坏类型/坐标越界与颠倒/只填单坐标/city_mismatch/重复键/缺引用；校验前后文件字节不变、不触库 | FR-001～004/007、SC-001/002、C1–C3 |
| `tests/test_city_pack_import.py` | 临时库：导入示范包成都 → `city_names()` 含成都、区名/计数与包一致、`supported_description()` 更新、`resolve_city("成都")`/`resolve_city("武侯区")` 可识别；`recommend`/`build_candidates` 按成都过滤且只返回成都；重复导入幂等（第二次全 `unchanged`，无重复行）；无坐标包不覆盖库内已有坐标；缺失类留空 + `missing_datasets`；坏包/引用缺失导入零写入或回滚；同名景点（人民公园）与同名区名隔离；`/api/chat` 响应字段与 OpenAPI baseline 不变 | FR-005～011、SC-002～006、C4/C5/C6 |
| `tests/test_city_resolve_ambiguous.py` | 两城同名区名 → `resolve_city("朝阳区") is None`；带城市名（「北京朝阳区」）→ 北京；唯一区名仍可解析；简称去后缀歧义同样 `None`；`test_cities.py` 既有断言不改 | FR-008、SC-004、C6 |

> 测试文件名为计划建议，最终以 `/speckit.tasks` 与批准的 dispatch 写域为准；新增测试均为独立新文件，不改既有测试断言（与 004/005 同原则）。

## 3. 后端离线验证（实施后）

```powershell
# 数据包校验 + 导入 + 区名歧义
.venv/Scripts/python.exe -m pytest tests/test_city_pack_validation.py tests/test_city_pack_import.py tests/test_city_resolve_ambiguous.py -o addopts="" -q

# 既有城市/多城隔离/推荐/行程/契约回归（确认未改算法与公开契约）
.venv/Scripts/python.exe -m pytest tests/test_cities.py tests/test_multicity.py tests/test_recommend_hardening.py tests/test_agent_facts.py tests/test_openapi_contract.py -o addopts="" -q
```

预期：全绿；`data/wtt.db` 运行前后不存在（或字节/哈希不变）；无真实模型/网络。

## 4. 数据包与导入 CLI 验收（实施后，离线）

```powershell
# 1) 只校验示范包（不写库，输出 ValidationReport 摘要）
.venv/Scripts/python.exe -m app.scripts.import_city_pack --pack data/city-packs/chengdu --check-only

# 2) 导入到本地库（如需要；演示时用临时库/备份库，勿在 CI 默认流程跑真实库）
.venv/Scripts/python.exe -m app.scripts.import_city_pack --pack data/city-packs/chengdu
```

预期：
- 示范包 `ok=true`，`attractions rows=103`，`transport`/`crowd_index` 为 `missing` 且带 reason；退出码 0。
- 故意改坏一份副本（删一列 / 改 `level` 为 `9A` / 把 `city` 改成 `北京` / 删 `retrieved_at`）→ `ok=false`，逐条 error 定位到文件/行/字段/code，退出码 1，库无变化。
- 重复导入同一包 → 第二次 `inserted=0`，`unchanged` 为总数；库无重复行。

## 5. 前端与契约验证（实施后，应零变化）

```powershell
node --test web/tests/walks.test.js
cd web; pnpm build; cd ..
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q
```

- 本特性**不新增 HTTP 路由、不改前端**：OpenAPI baseline、7 入口/`assets/` 契约、walks 应原样通过；任何差异都属非预期，需回退。

## 6. 端到端脚本化离线剧本（临时库，不花钱）

1. **校验正反例**：对 `data/city-packs/chengdu` 跑 `validate_pack` → `ok=true`、`rows=103`、两类 missing；对副本逐项造错（≥15 类）→ 每类 `ok=false` 且 error 定位正确、目标库零写入。
2. **示范城市接入**：临时库先 seed 北京（含同名景点「人民公园」与同名区「朝阳区」假数据），再 `import_pack(成都包)` → `cities.city_names()` 含 `成都`、区名/计数与包一致；`recommend(..., city="成都")` 只返回成都景区、`build_candidates({"destination":"成都"})` 全为成都；北京结果不含成都景点；两城同名景点的人流/交通不互串；两城同名区名 `resolve_city("朝阳区") is None`、带城市名可解析。
3. **幂等与保坐标**：再次导入 → 全 `unchanged`、无重复行；预置库内某成都景区坐标后导入无坐标包 → 坐标保留。
4. **缺失类**：`transport`/`crowd_index` 为空 → 导入成功、`missing_datasets` 列出、推荐/行程按既有降级（按距离/等级排序）运行，不报错。
5. **失败原子性**：构造引用缺失（transport 指向不存在的景区）或导入中途约束错误 → `ok=false`、整事务回滚、库与导入前一致。
6. **契约**：`POST /api/chat` 响应字段与 OpenAPI baseline 不变；7 入口与 `assets/` 不变；`data/wtt.db` 仍不存在。

## 7. 全量回归与反作弊

```powershell
.venv/Scripts/python.exe -m pytest tests/ tests/ products/miniapp/mvp/tests/ -o addopts="" -q
```

- 运行前后检查 `data/wtt.db`：应 `ABSENT`（若出现 0 字节副产物，按 004 T032/T033 经验先确认来源再清理，不盲目删非空文件）。
- 反作弊/反退化：不得为让测试通过而放宽校验规则、删错误码、改 `resolve_city` 既有城市名匹配顺序、改 `recommend.py`/`itinerary_flow.py` join、改 OpenAPI/前端 baseline 或既有测试断言；不得为填满示范包而编造缺失数据；不得引入网络调用或新依赖。

## 8. 常见失败排查

- **`missing_metadata`/`invalid_metadata`**：manifest 缺 `schema_version`/`city`/数据集键，或 `retrieved_at` 非 ISO 日期、`missing` 与存在字段混用、`reason` 为空；按 C1 修正。
- **`city_mismatch`**：CSV 行 `city` 与 manifest.city 不一致（如写了「成都市」而 manifest 为「成都」）；在数据包生成时统一为规范城市名，不要放宽校验。
- **`missing_reference`**：transport/crowd 的 `(名称, 城市)` 找不到同城景区；确认景区数据集包含该条目（或目标库已有同城景区），不要自动跳过。
- **`out_of_range`（坐标）**：`lon/lat` 颠倒或越界；中国范围 `lon∈[73,135]`、`lat∈[18,54]`。
- **导入后注册表看不到新城市**：检查是否调用了 `cities.invalidate()`（同进程缓存）；跨进程 CLI 无需缓存失效。
- **`data/wtt.db` 出现**：测试未走 `tests/conftest.py` 临时库隔离或注入连接；检查 `import_pack` 是否误用真实 `connect()`。
