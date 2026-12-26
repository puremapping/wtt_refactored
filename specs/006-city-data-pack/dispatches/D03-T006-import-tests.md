# Dispatch D03：T006 import_pack 服务测试先行（B03a，US2）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **对应 tasks.md**：T006（US2，P2，测试先行任务；与并行任务 D04 写域零重叠）
- **前置**：D02 已完成（`app/services/city_pack.py` 已有 `validate_pack`）。`import_pack` 尚未实现——本任务只写测试，**不实现 `import_pack`**，确认测试因 `import_pack` 不存在/未实现而失败。
- **目标**：写出覆盖导入语义与示范包导入的离线测试文件 `tests/test_city_pack_import.py`。

## 必读输入（只读）

- `specs/006-city-data-pack/contracts/city-data-pack-contracts.md`（C4、C4.1、C5、C6、C7）
- `specs/006-city-data-pack/data-model.md`（§3.1–3.3 DB 映射、§5 ImportSummary 与导入流程）
- `app/services/city_pack.py`（已有 `validate_pack` 与常量，复用其表头常量）
- `app/core/db.py`（`attractions/transport/crowd_index` 列结构）
- `app/services/cities.py`、`app/services/recommend.py`（`recommend`/`load_candidates` 签名）、`app/services/itinerary_flow.py`（`build_candidates` 签名）
- `tests/conftest.py`（`tmp_db`、`seed_beijing` fixture：`tmp_db` monkeypatch `db.DB_PATH` 并 `init_db()`；`seed_beijing` 插入 5 个北京景点）

## 写域（只允许新建以下 1 个文件）

- `tests/test_city_pack_import.py`

禁止修改/新建其他任何文件（包括 `app/services/city_pack.py`、`data/` 下文件）；禁止 `git add`/`commit`/`push`；禁止网络/真实 LLM。

## 接口约定（D05 实现方必须满足，测试按此写）

`from app.services.city_pack import import_pack`：`import_pack(pack_dir, conn=None) -> dict`，返回 `ImportSummary`：
`{ok: bool, city: str|None, counts: {"attractions": {"inserted":int,"updated":int,"unchanged":int}, "transport": {...}, "crowd_index": {...}}, missing_datasets: [str,...], errors: [...]}`。
- `conn=None` 时内部用 `app.core.db.connect()`（读 `app.core.db.DB_PATH`，因此 `tmp_db`/`seed_beijing` monkeypatch 对默认连接生效）；也可接受测试传入 sqlite 连接做测试，测试统一用默认 `conn=None` + `tmp_db`/`seed_beijing` 最贴近生产路径。
- 校验失败直接返回 `ok=False` + `errors`（同 ValidationReport），不触库；导入期错误回滚并返回 `ok=False` + `errors`（不抛裸异常给调用方）；成功返回 `ok=True` 并内部调用 `cities.invalidate()`。

## 测试用例要求（全部在临时库/临时目录运行）

helper：用 `tmp_path` 造小型合成数据包（可复用 `app/services/city_pack.py` 的表头常量生成 CSV），包内 `city` 如「测试城A」（非真实城市避免歧义）或「成都」（示范包测试）。

1. **基本导入与注册表/数据边界**：`seed_beijing` 临时库中，造一座合成城市（如「宜城」，5 个景区、含区名 `东区/西区`、部分带 transport/crowd），manifest 三表 present。调 `import_pack`：
   - `r["ok"] is True`；`counts["attractions"]["inserted"] == 5`，transport/crowd `inserted` 与行数一致；`missing_datasets == []`。
   - `cities.city_names()` 含「宜城」且对应 `count == 5`、`districts` 含「东区」「西区」；`cities.supported_description()` 含「宜城」；`cities.is_supported("宜城") is True`；`cities.resolve_city("宜城东区") == "宜城"`。
   - `recommend.load_candidates(city="宜城")` 非空且每个 `item.city == "宜城"`（且带地铁/crowd 的值与导入一致）；`itinerary_flow.build_candidates({"primary":"探索/新奇","destination":"宜城"}, city="宜城")` 非空且全部 name 属于该包景区集合。
2. **幂等与坐标/空值保留**：第一次导入后，手工给库内某景区补 `lon/lat`（UPDATE），第二次导入同一包 → `ok=True`，三表 `inserted == 0` 且全部行为 `unchanged`（inserted=updated=0，`unchanged` 等于各表行数），`attractions`/`transport`/`crowd_index` 中该城市行数不变（无重复行）；预置坐标未被清空。再测试「变更 1 行 level」的包 → `updated == 1`。
3. **缺失类**：manifest 将 transport 与 crowd_index 标 `missing:true+reason`，只含 attractions.csv → 导入 `ok=True`、`missing_datasets` 含这两项（顺序按 DATASET_NAMES），库中该城 transport/crowd 0 行；`itinerary_flow.build_candidates` 对该城仍可运行不报错（无坐标缺失降级按现有代码行为，只断言不抛异常、返回候选为列表）。
4. **引用目标库已有景区**：目标库已有「宜城A景点」，数据包只有 `transport`（present）指向「宜城A景点」且包内 `attractions` 标 `missing:true`（注意：attractions 标 missing 时，包内景区集合为空，导入期补查目标库）→ `import_pack` `ok=True`、transport 写入成功。
5. **引用缺失失败原子回滚**：包内 attractions 有 3 行合法景区（目标库原本没有），但 transport 有一条指向「不存在的景点XYZ」→ `import_pack` 返回 `ok=False` 且 `errors` 中存在 `code == "missing_reference"`；查询目标库：该 3 个景区**一个都不在** `attractions` 中（证明前面数据集已写入的部分被整体回滚）、transport 对应行也不存在，且城市列表不含该合成城市。
6. **校验失败零写入**：坏包（如 `level="9A"`）调 `import_pack` → `ok=False`、`errors` 非空；记录调用前后 `tmp_db` 库内 `attractions/transport/crowd_index` 行数与 `data/wtt.db`（不存在）断言零变化。
7. **导入期异常整体回滚**：monkeypatch `app.services.city_pack` 内部某个写函数或让第二条数据集触发 `sqlite3.IntegrityError`（可行做法：预建一个同名触发器 `CREATE TRIGGER fail_insert BEFORE INSERT ON transport BEGIN SELECT RAISE(ABORT,'boom'); END` 于临时库！——推荐用临时库触发器制造 transport 插入失败，干净且不依赖内部实现），断言 `import_pack` 返回 `ok=False`（不抛出未捕获异常）且 `attractions` 本次插入的行也被回滚、无残留。
8. **同名景点不串（基础断言，详细跨城隔离在 D07 T011）**：`seed_beijing` 北京已有「人民公园」（metro 地铁4号线或特定值——用 `seed_beijing` 之外自造两城同名景区也行），导入另一城同名「人民公园」带不同 metro，断言两城 `load_candidates` 各自 `has_metro`/交通互不覆盖。也可合并进用例 1/5。
9. **示范包导入用例**（依赖并行 D04 产出的 `data/city-packs/chengdu`，本任务写完时该目录可能尚未存在，测试写成正常路径读取即可，失败原因记录为「import_pack 未实现 / 示范包未生成」属预期）：导入 `Path("data/city-packs/chengdu")` 到 `seed_beijing` 临时库 → `ok=True`、`missing_datasets` 含 transport 与 crowd_index；导入后 `cities.city_names()` 含「成都」，成都 `count` 等于 103（或与 CSV 数据行数一致，用 `csv` 读示范包行数比对），`cities.is_supported("成都") is True`，`cities.resolve_city("武侯区") == "成都"`，`cities.resolve_city("成都") == "成都"`；`recommend.load_candidates(city="成都")` 非空且所有 `item.city == "成都"`；`itinerary_flow.build_candidates({"primary":"探索/新奇","destination":"成都"})` 非空且所有候选 name 都在示范包名称集合内；重复导入示范包第二次全 `unchanged`。

## 可机检验收判据

- 文件存在且 `pytest --collect-only` 能正常收集（≥ 8 个测试函数）。
- 在未实现 `import_pack` 的情况下运行该文件：**全部用例失败（failed ≥ 8，passed == 0，无 collection error / SyntaxError）**；失败原因主要为 `ImportError`/`AttributeError`（`import_pack` 不存在）。若个别辅助用例不依赖 `import_pack` 导致 passed，确保所有用例都通过调用 `import_pack` 断言结果，使当前全部失败。
- `git status` 新增仅 `tests/test_city_pack_import.py`（本包范围内）。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_city_pack_import.py -o addopts="" -q
```

## 体量估计

约 8 分钟：只写一个测试文件、单条 pytest 验证命令，与并行 D04（数据包文件）写域零重叠。

## 回报格式

结论（收集数 / 预期失败数与失败类型确认） → 证据路径（测试文件路径 + pytest 输出关键行） → 下一步建议（D05 实现 import_pack）。禁止只读一句就结束回合，必须写完并跑出预期失败再回报。
