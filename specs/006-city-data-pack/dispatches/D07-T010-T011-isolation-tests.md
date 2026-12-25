# Dispatch D07：T010–T011 US3 隔离测试先行（B06）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **对应 tasks.md**：T010、T011（US3，P3 测试先行）
- **前置**：US2（D03–D06）完成，`import_pack` 与成都示范包可用。
- **目标**：新增两个独立测试文件：`test_city_resolve_ambiguous.py`（区名歧义当前会失败）与 `test_city_pack_isolation.py`（跨城同名景点/区名隔离与追溯，如实记录当前通过情况）；不修改实现。

## 必读输入（只读）

- `specs/006-city-data-pack/contracts/city-data-pack-contracts.md`（C6、C7）
- `specs/006-city-data-pack/data-model.md`（§6 城市注册表与隔离）
- `app/services/cities.py`（`resolve_city` 现状：第 3 步区名匹配返回第一个命中城市）
- `app/services/recommend.py`（`load_candidates`）、`app/services/itinerary_flow.py`（`build_candidates`）、`app/services/itinerary.py`（`build_itinerary`）、`app/services/agent_facts.py`（`fetch_facts`）
- `tests/conftest.py`（`tmp_db`、`seed_beijing`）、`tests/test_multicity.py`（现有隔离测试写法参考，不修改它）

## 写域（只允许新建以下 2 个文件）

1. `tests/test_city_resolve_ambiguous.py`
2. `tests/test_city_pack_isolation.py`

禁止修改任何 `app/` 文件或其他测试文件；禁止 `git add`/`commit`/`push`；零网络/LLM/真实 `data/wtt.db`。

## 测试内容要求

### 文件 1：`tests/test_city_resolve_ambiguous.py`（T010，≥ 5 个测试函数）

用 `tmp_db` 在临时库插入两座城市数据（直接 SQL INSERT attractions 后 `cities.invalidate()`，不必走 import_pack）：
- 城市甲「北城」（`city` 列就用简短中文如「北城」或真实「北京」+「长春」——用真实城市名更贴近别名/简称逻辑，如北京与某同名区城市「长春」都有 `朝阳区`；或用合成名避免与 fixture 冲突，注意 `resolve_city` 第 2 步城市名包含匹配可能受城市名字符串影响，故合成城市名不要互为子串，如 `甲城`/`乙城` 单字名可能误匹配文本，用三字城市名如「北明市」？注意城市名含「市」后缀影响包含判断。建议用真实感双字城市名且互不包含，如「临安」「静安」作城市名 + 同名区「朝阳区」；测试城市名只用于纯 resolve_city 判断）：
  1. `resolve_city("朝阳区")`：两城都有 `朝阳区` 时 → 断言 `is None`（**当前实现会返回非 None → 先失败，符合 TDD**）。
  2. 同名简称歧义：两城分别有 `鼓楼区` 与 `鼓楼县`（去后缀简称都为「鼓楼」），文本 `resolve_city("想去鼓楼那边")` → 断言 `is None`（当前失败）。
  3. 唯一区名仍可解析：只有一城有 `玄武区`，`resolve_city("玄武区")` 或 `"去玄武"` → 返回该唯一城市（当前已通过，作回归保护）。
  4. 城市名优先于区名：文本同时含城市名与同名区（如「临安朝阳区」——注意第 2 步城市名包含在文本即命中「临安」）→ `resolve_city("我想去临安朝阳区") == "临安"`（当前已通过，回归保护）。
  5. 歧义时 `is_supported("朝阳区")` → `False`（当前失败）；完全等于城市名与别名行为不变（单城用例下 `resolve_city("临安")=="临安"`）。

### 文件 2：`tests/test_city_pack_isolation.py`（T011，≥ 4 个测试函数）

用 `tmp_db` + `import_pack` 导入两城合成数据包（在 `tmp_path` 生成两个数据包目录，避免写仓库）：
- 城市 A 与 城市 B（如「临城」与「安城」）都有同名景点「人民公园」（A 的 metro `地铁A1号线`、saturation `11.0`；B 的 metro `地铁B9号线`、saturation `88.0`），以及各自区名数据（A 含独有区 `安阳新区` 或不与 B 冲突的区名；再另设两城共有同名区 `同新区` 各配一个独有景点如「A独景」「B独景」）。
  1. `recommend.load_candidates(city=A)` 中「人民公园」的 `crowd == 11.0` 且 metro/交通信息来自 A；`load_candidates(city=B)` 的「人民公园」`crowd == 88.0` 且来自 B（用 `has_metro` 或 metro 属性按 `recommend` 返回结构断言——先读 `recommend.py` 确认候选对象属性名）。
  2. `itinerary_flow.build_candidates({"primary":"探索/新奇","destination":A}, city=A)` 所有候选 name 属于 A 的景区集合，不含 B 的独有景点；对 B 同理；`itinerary.build_itinerary` 生成的 stops 名称全部属于目标城市集合，不混城市。
  3. 城市注册表：`list_cities()` 中 A、B 的 `districts` 各自包含「同新区」与各自独有区，A 的 `districts` 不含 B 的独有区名；`agent_facts.fetch_facts(A, "有什么")` 返回的名称只属 A（含 A 的「人民公园」，不含 B 独有景点）。
  4. 追溯元数据与规范文档检查（仓库内真实文件只读）：`data/city-packs/chengdu/manifest.json` 解析后 `datasets.attractions` 有非空 `source` 与 `retrieved_at`，`transport`/`crowd_index` 有 `missing is True` 与非空 `reason`；`docs/design/DESIGN-city-data-pack.md` 文本包含 `retrieved_at`、`missing_reference` 与 `attractions.csv`。此用例当前即可通过（作保护）。

## 可机检验收判据

- 两个测试文件均存在且能正常 collect（无 ImportError/SyntaxError）。
- 运行结果中 `tests/test_city_resolve_ambiguous.py` **有失败**（歧义用例失败，证明 TDD 红灯）；`tests/test_city_pack_isolation.py` 结果如实记录（允许全绿或部分红，但要写明哪些通过哪些失败及原因）。
- `git status` 新增仅这 2 个测试文件（在本包写域内），无 `app/` 改动。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_city_resolve_ambiguous.py tests/test_city_pack_isolation.py -o addopts="" -q
```

## 体量估计

约 10 分钟：同属测试文件族的两个新文件 + 单条 pytest 验证命令，拆开派两人反而增加数据构造重复，单 coder 一轮完成。

## 回报格式

结论（两文件各自 passed/failed 数及失败项是预期 TDD 红灯的确认） → 证据路径（2 个测试文件路径 + pytest 输出摘要） → 下一步建议（D08/T012 实现区名歧义修复）。禁止只读一句就结束。
