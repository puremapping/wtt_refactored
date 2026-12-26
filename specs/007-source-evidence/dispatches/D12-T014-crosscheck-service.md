# Dispatch D12：T014 交叉验证计算与查询服务实现（US2）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T014
- **前置**：US1 reviewer 已通过；D10（`test_evidence_crosscheck.py`）已完成。
- **目标**：在 `app/services/evidence.py` 末尾追加 `cross_check_records` 与 `build_cross_checks`（不改 US1 函数行为）。

## 必读输入（只读）

- `specs/007-source-evidence/data-model.md`（§1.2、§6.2、§6.3、§7 CrossCheck 字段）
- `specs/007-source-evidence/contracts/evidence-contracts.md`（K4）
- `tests/test_evidence_crosscheck.py`（按断言实现）
- `app/services/evidence.py`（现有常量与 `query_evidence`，只追加/复用）

## 写域（只允许修改 1 个文件）

- `app/services/evidence.py`（**仅追加**新函数/私有辅助与状态标签常量；不修改 US1 已通过的 `validate_evidence_batch`/`import_evidence_batch`/`query_evidence` 行为；若需补充模块常量只加新常量名）

禁止改测试或其他文件；不 `git add/commit/push`；零网络/LLM。

## 实现细节（严格对齐 data-model §6 与契约 K4）

常量：`STATUS_LABELS = {"consistent": "来源一致", "conflicting": "客观事实冲突", "divergent_opinion": "主观观点分歧", "single_source": "单一来源", "empty": "暂无证据"}`（若测试里用别的常量名不必硬绑，但导出该常量方便前端/文档对照）。

1. `_block_summary(group_records, kind) -> dict`（返回 `status, status_label, distinct_values, record_count, distinct_sources`）：
   - `records = list(group_records)`；`record_count = len(records)`；`distinct_values = sorted({r["value"] for r in records})`；`distinct_sources = len({r["source_name"] for r in records})`。
   - `record_count == 0` → `status="empty"`；`len(distinct_values) >= 2` → 客观 `conflicting` / 主观 `divergent_opinion`；`distinct_sources >= 2` → `consistent`；否则 → `single_source`。
   - `status_label`：对于 objective `conflicting` 取 `客观事实冲突`、subjective `divergent_opinion` 取 `主观观点分歧`，其余用 `STATUS_LABELS` 对应标签。
2. `cross_check_records(city, name, dimension, records) -> dict`：
   - 兼容传入 `records` 中的 `id` 或 `evidence_id` 作为 `evidence_id`（`r.get("id") if r.get("id") is not None else r.get("evidence_id")`）。
   - 按 `evidence_type` 分 `O`（`"objective"`）、`S`（`"subjective"`）调 `_block_summary`。
   - 主 `status`：都 empty → `empty`；`o["status"]=="conflicting"` → `conflicting`；`o["status"]!="empty"` → `o["status"]`；否则 → `s["status"]`。`status_label = STATUS_LABELS[status]`。
   - `citations`：对该组**全部**记录生成 13 键 dict：`evidence_id, source_name, source_kind, source_url, source_ref, evidence_time, time_basis, evidence_type, value, value_label, summary, credibility, is_demo`（`value_label` 从 `DIMENSIONS[dimension]["values"].get(r["value"], r["value"])` 取，`is_demo = bool(r["is_demo"])`）。排序：`evidence_time` **降序**（注意 ISO 字符串逆序可用稳定排序两次：先按 `source_name` 升序、`evidence_id` 升序、再按 `evidence_time` 降序——用多次稳定 sort 避免字符串 reverse 技巧出错），再 `source_name` 升序、`evidence_id` 升序。
   - `record_count = len(records)`（`== len(citations)`），顶层 `distinct_sources = len({r["source_name"] for r in records})`，`demo_only = record_count > 0 and all(bool(r["is_demo"]) for r in records)`，`dimension_label = DIMENSIONS[dimension]["label"]`（若 `dimension` 不在 `DIMENSIONS` 防御 `DIMENSIONS.get(...)`）。
   - 返回固定键：`city, name, dimension, dimension_label, status, status_label, objective, subjective, record_count, distinct_sources, demo_only, citations`（**不加 `winner`/`merged_value`**）。
3. `build_cross_checks(city=None, name=None, dimension=None, limit=50) -> dict`：
   - 调 `query_evidence(city=city, name=name, dimension=dimension)`；按 `(r["city"], r["name"], r["dimension"])` 分组；组键排序升序得有序组列表 `all_groups`（每组调 `cross_check_records`）。
   - `total_groups = len(all_groups)`；`lim = int(limit)`（正整数）；返回 `{ok: True, filters: {"city": city, "name": name, "dimension": dimension, "limit": lim}, total_groups: total_groups, groups: all_groups[:lim]}`。

## 可机检验收判据

- `tests/test_evidence_crosscheck.py` 与 `tests/test_evidence_model.py` 全部通过（0 failed）。
- 只修改 `app/services/evidence.py`；仓库 `data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_crosscheck.py tests/test_evidence_model.py -o addopts="" -q
```

## 体量估计

约 10 分钟：在已有模块追加两个函数及小辅助（~130 行），单条 pytest 验证链（同时护住 US1 测试）。

## 回报格式

结论（passed 数） → 证据路径（文件路径 + pytest 输出） → 下一步建议。
