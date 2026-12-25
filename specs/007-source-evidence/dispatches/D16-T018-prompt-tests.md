# Dispatch D16：T018 对话模型喂料来源块测试先行（US3）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T018（与并行 D15 写域互斥）
- **前置**：`evidence.py` 已有导入与交叉验证函数；`build_prompt_evidence_text` 与 `_facts_block` 追加尚未实现。
- **目标**：编写 `tests/test_evidence_prompt.py`，测试函数分两组前缀（`test_prompt_text_` 与 `test_facts_block_`），跑出干净预期失败。

## 必读输入（只读）

- `specs/007-source-evidence/contracts/evidence-contracts.md`（K7 模型喂料节）
- `specs/007-source-evidence/research.md`（R6）
- `tests/test_agent_facts.py`（尤其第 150–200 行 `BuiltinAgent` 与假 LLM 的构造方式、`format_facts` 用法——**照抄它的构造模式**，不改它）
- `app/services/agent_runtime.py`（`BuiltinAgent.__init__` 参数与 `_facts_block`/`answer` 实现，只读）

## 写域（只允许新建 1 个文件）

- `tests/test_evidence_prompt.py`

禁止改 `agent_runtime.py`、`evidence.py`、`test_agent_facts.py`；禁止 `assert not hasattr`；不 `git add/commit/push`、零网络/真实 LLM。

## 测试内容要求（≥ 8 个测试函数；命名严格遵守前缀规则）

**A 组：`test_prompt_text_...`（只测 `ev.build_prompt_evidence_text`，供 D17 用 `-k prompt_text` 单独跑绿）**
1. `test_prompt_text_empty_city_returns_empty`：`tmp_db` 空证据表 → `build_prompt_evidence_text("成都") == ""`；空字符串 `""` → `""`。
2. `test_prompt_text_contains_real_sources_and_rules`：在临时库导入该城 2 组证据（如「武侯祠」`level` 客观官方来源 + 另一演示组带 `is_demo=True`）→ 返回字符串非空；含标题 `【多源证据与来源`；含库内真实的 `source_name` 和 `evidence_time`；含可信度中文标签（如「高」）；演示来源所在行（或包含它的行）含「演示」字样；末尾或文本含「不得编造链接、日期或来源」。
3. `test_prompt_text_conflict_includes_both_values_and_no_fake_url`：导入同对象同维度 `ticket_free` 的 `free`（免费）与 `paid`（收费）两条不同 `source_name` 证据（`summary` 写「来源甲免费说明」「来源乙收费说明」）→ `text` 同时包含这两个 `source_name` 且同时包含「免费」与「收费」字样；若证据库内 `source_url` 都是 `https://` 或空，文本不伪造库内没有的域名（可断言库内塞入的独特域名出现在 `source_name` 时不被篡改；更简单断言文本不含 `http://fake` 或仅断言无 `javascript:`）。
4. `test_prompt_text_city_isolation`：成都和北京各导入不同 `source_name` 的证据 → `build_prompt_evidence_text("成都")` 含成都的来源名、**不含**北京的专属来源名。

**B 组：`test_facts_block_...`（测 `BuiltinAgent._facts_block` 与 `agent_runtime` 集成，供 D18 汇合验证）**
5. `test_facts_block_unchanged_when_no_evidence`：`tmp_db` 只插北京景点（参考 `test_agent_facts.py` 直接 SQL INSERT `attractions` 后调 `_facts_block`）且无 `evidence_records` 记录 → `agent._facts_block("有什么")` 与 `agent_facts.format_facts(agent_facts.fetch_facts("北京", "有什么"))` **完全相等**（`==` 字节一致）。
6. `test_facts_block_appends_sources_and_keeps_base`：同城市既有 `attractions` 又有已导入证据 → `block = agent._facts_block(question)`；断言 `block` 包含原 `format_facts(...)` 的全部行（如 `"只能用上面清单"` 在 `agent.answer` 的 system prompt 里仍在——用假 llm 跑 `agent.answer("成都有什么")` 检查 `llm.calls[0][0]["content"]` 含原约束句和真实 `source_name`），且 `_facts_block` 文本含真实来源名；并确认假 llm 被调次数 == 1（`len(llm.calls) == 1`，证明没新增模型调用）。
7. `test_facts_block_survives_evidence_error`：monkeypatch `app.services.evidence.build_prompt_evidence_text`（或 `app.services.agent_runtime` 内部引用路径，用 monkeypatch 模块属性让抛 `RuntimeError`）→ `agent._facts_block(question)` 仍正常返回非空原 facts 文本、不抛异常。
8. `test_facts_block_when_facts_empty_but_evidence_exists`：库里无匹配景点名录但导入了该城市证据时，`_facts_block` 不崩溃、返回字符串包含证据来源名（按契约 `ev or base` 逻辑允许返回证据块文本）。

`BuiltinAgent` 构造与假 llm 写法务必先读 `tests/test_agent_facts.py` 对齐（避免 `__init__` 参数传错导致测试自身 TypeError——注意 D16 验证时要区分「预期因功能未实现失败」和「测试代码写错 TypeError」：构造部分务必按现有类签名写对，使失败原因集中在功能未实现断言/AttributeError 上）。

## 可机检验收判据

- `pytest --collect-only` 收集成功（≥8 项，无 collection error）。
- 当前运行：`test_prompt_text_*` 组因 `build_prompt_evidence_text` 不存在失败；`test_facts_block_unchanged_when_no_evidence` 和 `test_facts_block_survives_evidence_error`（未抛错时）可能当前已通过（属正常保护项，如实记录 passed/failed 分布）；无因测试脚本本身语法/构造参数错误引起的 TypeError 大面积失败。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_prompt.py -o addopts="" -q
```

## 体量估计

约 8 分钟：单测试文件 + 一条 pytest 命令；与并行 D15（router/main/baseline）写域不重叠且 D15 不改 `evidence.py`。

## 回报格式

结论（两组测试各自的 passed/failed 数与失败原因确认） → 证据路径（测试文件路径 + pytest 输出） → 下一步建议。
