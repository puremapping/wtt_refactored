# Dispatch D12：T013 `evidence.py` 模型喂料可选权重代表与时间口径 helper（US2）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T013
- **前置**：D09 的 `tests/test_source_feedback_prompt.py` 已落盘；007 既有 `evidence.py` 未改。
- **目标**：给 `build_prompt_evidence_text` 加可选 `weights=None` 参数与代表选取 helper、`time_basis_label`；**默认路径输出与原来逐字不变**，既有 `test_evidence_prompt.py` 全绿。

## 必读（只读）

- `specs/009-source-feedback/data-model.md` §4.1、§7；contracts K4
- `tests/test_source_feedback_prompt.py` 的 `test_prompt_*`（对齐测试断言）
- `app/services/evidence.py` 当前 `_select_prompt_citations`、`_format_prompt_citation`、`build_prompt_evidence_text`（原代码 609–680 行一带）

## 写域（只允许 1 个文件）

- `app/services/evidence.py`（additive 修改 `build_prompt_evidence_text` 的函数签名与选代表那一行调用 + 文件末尾新增 helper 函数；不改 `cross_check_records`/`build_cross_checks`/`_source_citation`/`query_evidence`/`import_evidence_batch` 等其他函数）

禁止改测试/router/其他；不 `git add/commit/push`；零网络/LLM；不碰 `.env`；`data/wtt.db` 不得出现。

## 实现要点（严格按 data-model §4.1）

1. `def time_basis_label(basis: str) -> str:` → `return TIME_BASES.get(basis, "") if basis else ""`。
2. 私有 `_select_prompt_citations_weighted(group: dict, weights: dict) -> list[dict]`：
   - `citations = list(group.get("citations") or [])`；若空 → `return []`。
   - `factor(c)`：从 `weights` 查 `c.get("evidence_id")`（先 `weights.get(c.get("evidence_id"))`，为 None 再查 `weights.get(str(c.get("evidence_id")), 1.0)`），转 float 失败按 1.0。
   - **中性短路**：若所有 `c` 的 `abs(factor(c) - 1.0) < 1e-9` → `return _select_prompt_citations(group)`。
   - 非中性：`idx_of = {id(c): i for i, c in enumerate(citations)}` 或直接用 `enumerate` 建 `(idx, c)` 列表按 `(-factor(c), idx)` 排得 `ordered_pairs`。
   - `distinct_values`（保持原 `citations` 首次出现顺序收集）与 `is_conflict`（`group.get("status") in ("conflicting","divergent_opinion")` 或 `len(distinct_values) > 1`）：
     - **冲突/多值分支**：`target = min(len(citations), 4)`。把 `distinct_values` 按 `(该值最大 factor 降序, 值在原 distinct_values 中序号升序)` 排序；依次对每个值取该值中 factor 最大（并列原 idx 最小）且尚未选过的 citation，凑够 `min(len(distinct_values), 4)` 个代表（若 `len(distinct_values) > 4` 取前 4 个值对应代表）。然后若 `len(selected) < target`：先从「未选且 `source_kind` 不在已选集合」的候选按 `(-factor, idx)` 补入直到满 `target`；仍不满再从剩余候选按 `(-factor, idx)` 补满。返回 `selected`。
     - **单值/非冲突分支**：`target = min(len(citations), 2)`；第 1 个取 `ordered_pairs[0]` 的 citation；若有第 2 个名额（`target >= 2` 且还有候选）：先从未选且 `source_kind != 第1个.source_kind` 的候选里按 `(-factor, idx)` 取第 1 个；没有不同 `source_kind` 候选则取 `ordered_pairs` 里未选的第 1 个。返回 `selected`。
3. 公开 `def select_prompt_citations_for_group(group: dict, weights: dict | None = None) -> list[dict]:` → `weights is None` 时 `return _select_prompt_citations(group)`，否则 `return _select_prompt_citations_weighted(group, weights)`。
4. `build_prompt_evidence_text(city: str, limit: int = 12, weights: dict | None = None) -> str`：
   - 保留原函数体，仅把循环内 `for c in _select_prompt_citations(group):` 改为 `for c in select_prompt_citations_for_group(group, weights):`（注意：`weights=None` 时 `select_prompt_citations_for_group` 直接调用 `_select_prompt_citations(group)`，结果与原来**完全相同**，字符串逐字相等——比复制两整段代码更干净且零行为差异）。
   - 其余 header/footer/调用 `_format_prompt_citation` 代码不动。

## 可机检验收判据

- `.venv/Scripts/python.exe -m pytest tests/test_source_feedback_prompt.py tests/test_evidence_prompt.py -k prompt -o addopts="" -q` 全绿（其中 `test_evidence_prompt.py` 全量通过，009 的 `test_prompt_*` 全绿；`test_prio_api_*` 未匹配 `-k prompt` 故不跑/或仍红属预期中间态，记录说明）。
- `git diff` 仅改 `app/services/evidence.py`；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_source_feedback_prompt.py tests/test_evidence_prompt.py -k prompt -o addopts="" -q
```

## 体量估计

约 10 分钟：单文件加 3 个函数 + 1 行调用替换 + pytest。

## 回报格式

结论（passed 数） → 证据路径 → 下一步建议。禁止只读一句就结束。
