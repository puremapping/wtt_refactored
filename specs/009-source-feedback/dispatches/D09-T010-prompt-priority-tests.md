# Dispatch D09：T010 模型喂料权重代表与 priorities 接口测试先行（`tests/test_source_feedback_prompt.py`）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T010（US2 测试先行）
- **前置**：R1 与 W4 流水线并行（D05–D08 已实现反馈服务与三端点；`evidence.py` 权重参数、`priorities` 路由尚未实现）。本文件与 R1 只读范围无写冲突。
- **目标**：只写 `tests/test_source_feedback_prompt.py`，覆盖模型喂料代表选取、防茧房规则与时间口径、`GET /api/evidence/priorities` 端点；跑出干净红灯。

## 必读（只读）

- `specs/009-source-feedback/data-model.md` §4（代表算法与 priority 字段）、§5（`priorities` 行）、§7（时间标签）
- `specs/009-source-feedback/contracts/evidence-feedback-contracts.md` K4、K5
- `specs/009-source-feedback/quickstart.md` §3 场景 6、8
- `app/services/evidence.py`（`DIMENSIONS` 有哪些维度和 values、`_select_prompt_citations` 007 原版选代表规则、`_format_prompt_citation` 格式）、`app/routers/deps.py`、`tests/test_evidence_prompt.py`（fixture 与临时库写法）

## 写域（只允许新建 1 个文件）

- `tests/test_source_feedback_prompt.py`

禁止改 `app/` 或既有测试；不读 `.env`；不 `git add/commit/push`；零网络/LLM；`data/wtt.db` 不得出现。

## 测试写法硬要求

- 函数前缀 `test_prompt_*`（测 `evidence` 与 `source_feedback` 纯逻辑）与 `test_prio_api_*`（测 `GET /api/evidence/priorities` HTTP）分组，便于 D12 用 `-k prompt` 先跑前半部分。
- `evidence` 模块用 `import app.services.evidence as evidence` 导入，测试内用 `getattr(evidence, "time_basis_label")` 或直接属性访问（未实现时 AttributeError → 测试 failed，collect 0 error）；`source_feedback` 用 `importlib.import_module` 或正常 import（D05 已建）。
- fixture：`tmp_db` + monkeypatch `SOURCE_FEEDBACK_*` 默认值 + 清理反馈缓存/限流容错调用；`evidence` 写入通过 `evidence.import_evidence_batch({"version":"1.0","items":[...]})`（先看 `app/services/evidence.py` 的 `validate_evidence_batch` 与 `DIMENSIONS` 确认合法字段：`value` 必须在对应 `dimension` 的 values 里，例如 `ticket_free` 的 `free`/`paid`，`level` 的 `1A`–`5A`；`crowd` 或其他有 3 个值的维度可用于 ≥3 结论值测试——按 `DIMENSIONS` 真实定义选，若没有任何维度有 ≥3 个 value 值就用多值组或跳过该分支并在回报说明）。
- 登录态 override `current_user_optional` 与匿名 header 两种方式都覆盖至少一个用例；注意 `feedback_rows` 和 `weight_map` 是权重来源，测试可直接用反馈接口或直接向 `source_feedback` 服务提交反馈生成权重，也可以直接给 `evidence.build_prompt_evidence_text` 传 `weights={evidence_id: factor}` 字典。

## 必覆盖（对应 tasks.md T010）

1. `test_prompt_neutral_identical`：构造至少 2 组证据（冲突 + 单值多源）→ `build_prompt_evidence_text(city)` == `build_prompt_evidence_text(city, weights=None)`；构造覆盖所有返回 citation `evidence_id` 的全 1.0 字典 `w_all1`（可用 `query_evidence` 拿 id）→ `build_prompt_evidence_text(city, weights=w_all1)` == 默认逐字相等；`weights={}` 也逐字相等。
2. `test_prompt_conflict_values_covered`：冲突组两条结论 `free`（来源 A 高 factor 1.5、来源 A2 高 factor 1.4 同值）与 `paid`（来源 B factor 0.6）→ 传 `weights` 后 `select_prompt_citations_for_group(group, weights=w)` 选出的 `value` 集合包含 `{"free","paid"}`；`build_prompt_evidence_text(city, weights=w)` 含「客观事实冲突」与两方来源名，且行内含公开 `可信度：` 字样；原 group 的 `status`、`distinct_values`、`distinct_sources`、`citations`（原顺序原内容）完全不变。
3. `test_prompt_diversity_and_weight_order`：单值组（全 `value="free"`）4 条引用，设两条 `source_kind="official"` 的 factor 分别为 1.5/1.4，两条 `source_kind="web"` 的 factor 为 1.2/1.1 → 选 2 个代表时第 1 个是最高 factor 的 official、第 2 个必须是 `source_kind=="web"`（探索保底）；多值组剩余名额优先补未出现 `source_kind`；`source_feedback.sort_citations_by_weight(citations, {id: weight})` 排序正确且不修改原 list 顺序。
4. `test_prompt_time_basis_label`：`evidence.time_basis_label` 四个断言；对 `time_basis="collected"` 且 summary 不含「发布时间」的记录，生成喂料行含「（采集整理时间）」且该行文本 `.count("发布时间") == 0`。
5. `test_prio_api_*`：
   - 400：`limit=0`、`limit=201`、`limit=abc`、`dimension=bogus`、`include_prompt=2`；
   - 200 结构：先用反馈服务或 POST `/api/evidence/feedback` 给当前主体写入非中性权重 → GET `/api/evidence/priorities?city=...&limit=50` → 200 含 `ok/groups/filters`；每组有 `priority_citations` 与 `prompt_citation_ids`；原 `citations` 与 `GET /api/evidence?city=...` 对应组 `citations` 完全相等（顺序与集合）；`priority_citations` 长度 == `citations` 长度且每项多 `preference_weight`/`preference_label`；同结论候选里高权重排前；`prompt_citation_ids` 与 `evidence.select_prompt_citations_for_group(group, weights=对应map)` 返回 id 序列一致（或集合/顺序断言按契约「与模型喂料一致」）。
   - 无反馈主体（另一个 user 或全新 anon header）：每组 `priority_citations` 的 `evidence_id` 顺序 == 原 `citations` 顺序；`include_prompt=1` 时 `prompt_text` == `evidence.build_prompt_evidence_text(city)`。
   - `GET /api/evidence` 响应里 citation 无 `preference_weight`、group 无 `priority_citations`。
   - 真实 `data/wtt.db` 不存在。

## 可机检验收判据

- `pytest --collect-only` 0 error；当前运行 `passed==0` 或只有「因函数已存在但行为尚属原版而碰巧通过的守卫断言」——**目标尽量全 failed**（含中性相等的用例可加正向断言 `hasattr(evidence,'select_prompt_citations_for_group')` 或调用新函数使红灯确定；禁止 `assert not hasattr`）。记录实际 failed/passed 数字与原因。
- 只新增 1 文件；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_source_feedback_prompt.py -o addopts="" -q
```

## 体量估计

约 12 分钟：单测试文件（prompt 纯逻辑 + priorities API）。

## 回报格式

结论（收集数/failed/passed 及原因） → 证据路径 → 下一步建议。禁止只读一句就结束。
