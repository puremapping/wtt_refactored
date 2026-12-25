# Dispatch D10：T010 交叉验证服务测试先行（US2）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T010
- **前置**：US1 `import_evidence_batch`/`query_evidence` 已绿（D06 完成）；`cross_check_records`/`build_cross_checks` 尚未实现。
- **目标**：编写 `tests/test_evidence_crosscheck.py`（≥20 场景），跑出干净预期失败。

## 必读输入（只读）

- `specs/007-source-evidence/data-model.md`（§1.1/§1.2、§6.1–6.3、§7 CrossCheck 相关）
- `specs/007-source-evidence/contracts/evidence-contracts.md`（K4）
- `app/services/evidence.py`（已实现的 `import_evidence_batch` 接口，**只读不改**）

## 写域（只允许新建 1 个文件）

- `tests/test_evidence_crosscheck.py`

禁止改 `evidence.py` 或其他文件；禁止 `assert not hasattr` 占位断言；不 `git add/commit/push`、零网络/LLM。

## 测试写法

- 顶层只 `from app.services import evidence as ev`（模块已存在）与 `tmp_db`；调 `ev.cross_check_records(...)` 与 `ev.build_cross_checks(...)`（属性在运行时才取 → 未实现时抛 `AttributeError` 为用例失败而非 collection error）。
- 提供 `_rec(value, source_name="源A", evidence_type="objective", is_demo=False, evidence_time="2026-10-01", eid=None, ...)` 纯 dict 工厂（字段含 `id`（纯函数 records 里用 `id` 或 `evidence_id`？——**统一口径**：`cross_check_records` 的输入 `records` 是 `query_evidence` 返回的 DB 记录 dict，主键字段名为 **`id`**！所以输出 `SourceCitation.evidence_id` 应取 `r.get("id", r.get("evidence_id"))` 兼容——在测试里纯函数 records 直接用 DB 形态字段：`id`、`city`、`name`、`dimension` 及业务键）供纯函数测试；用 `import_evidence_batch` 导入临时库测 `build_cross_checks` 时同样对齐。

## 必须覆盖场景（≥20 个测试函数/参数化用例，推荐 ≥24 项）

1. `cross_check_records` 纯函数（组内构造 DB 形态记录 dict）：
   - 空 `records=[]` → `status="empty"`、`status_label="暂无证据"`、`record_count=0`、`citations==[]`、`demo_only=False`。
   - 客观一致：2 个不同 `source_name` 同 `value="free"` → `status="consistent"`、`objective.status="consistent"`、`objective.distinct_sources==2`、`objective.distinct_values==["free"]`。
   - **同一家刷屏不算多源**：两条记录 `source_name` 都为「同一网站」但 `source_url` 不同、值都为 `free` → `objective.distinct_sources==1` 且 `objective.status="single_source"`、主 `status=="single_source"`。
   - 客观冲突：`free` vs `paid` 两个来源 → 主 `status=="conflicting"`、`status_label=="客观事实冲突"`、`citations` 长度 == 2 且值含 `{free, paid}`（无 `winner`/`merged_value` 键，若代码多加也无妨但测试断言存在冲突双方值即可）。
   - 主观一致：`experience` 两条 `subjective` 同为 `positive`（不同 `source_name`）→ 主 `status="consistent"`（仅主观存在时取 `subjective.status`）。
   - 主观分歧：纯主观 `positive` vs `negative` → 主 `status=="divergent_opinion"`、`status_label=="主观观点分歧"`，`subjective.status=="divergent_opinion"`、`objective.status=="empty"`。
   - **主客观并存（客观一致+主观分歧）**：`ticket_free` 或 `experience` 组内 2 条客观同 `value` + 2 条主观不同 `value` → 主 `status=="consistent"`（客观优先）、`objective.status=="consistent"`、`subjective.status=="divergent_opinion"` 且 `citations` 含全部 4 条（`len==record_count==4`）。
   - 客观冲突+主观一致：主状态 `conflicting`，`subjective.status=="consistent"` 保留可见。
   - 排序与字段：`citations` 顺序按 `evidence_time` 降序、`source_name` 升序、`id`（→`evidence_id`）升序；每条 `SourceCitation` 含契约 13 键（`evidence_id, source_name, source_kind, source_url, source_ref, evidence_time, time_basis, evidence_type, value, value_label, summary, credibility, is_demo`）且 `is_demo` 是 `bool`、`value_label` 与维度匹配（如 `free` → `免费`）。
   - `demo_only`：全组 `is_demo=True` → `True`；含 1 条 `False` → `False`。
2. `build_cross_checks`（`tmp_db` 用 `import_evidence_batch` 导入两城多组证据后测）：
   - 响应形状：`ok is True`、`filters` 含传入 `city/name/dimension/limit`、`total_groups` 与 `groups` 键存在；`groups` 每项含 `city/name/dimension/dimension_label/status/status_label/objective/subjective/record_count/distinct_sources/demo_only/citations` 全部键。
   - 过滤精确：`city="成都"` 只回成都组，跨城同名「人民公园」不串进结果（在另一城也插「人民公园」不同结论证据）。
   - `dimension` 过滤与 `(city, name, dimension)` 字典序：造 3 组乱序插入，断言 `groups` 排序严格按 `(city, name, dimension)`。
   - `limit` 截取：`limit=2` 时 `len(groups)==2` 而 `total_groups` 为未截取组数（如 3）。
   - `status` 五值标签映射与 K4 完全一致。

## 可机检验收判据

- `pytest --collect-only` 收集成功（≥20 项，无 collection error）。
- 当前运行 `passed == 0` 或绝大多数失败（`failed ≥ 20`），失败原因为 `cross_check_records`/`build_cross_checks` 属性不存在（`AttributeError`）或函数未实现；不改现有测试。
- 只新增本测试文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_crosscheck.py -o addopts="" -q
```

## 体量估计

约 10 分钟：单测试文件 ≥20 场景 + 1 条 pytest 命令；与并行 D09/D11 文件写域互斥。

## 回报格式

结论（收集数、failed 数与原因确认） → 证据路径（测试文件路径 + pytest 输出） → 下一步建议。
