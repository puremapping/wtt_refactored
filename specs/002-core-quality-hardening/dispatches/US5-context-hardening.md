# 任务书 US5 — 下游讲解上下文畸形画像与提示词注入加固（T026–T031）

**状态**：待批准后派发
**模块**：M8 下游小程序与外部集成
**写域（唯一允许修改/新增）**：`products/miniapp/mvp/platform/prompt_injection.py`、`products/miniapp/mvp/platform/server.py`、新增 `products/miniapp/mvp/tests/test_context_hardening.py`
**体量**：M
**依赖**：F0（T003–T004）完成

## 目标

- 在 `prompt_injection.py` 实现画像规范化：列表字段（`secondary`、`interests`、`avoid`、`must_see`）接受单字符串（按一个完整条目，不拆字）、列表、元组；仅保留非空字符串，剔除占位词与重复项保序；其他类型忽略。标量去空白/占位词；`hours` 为布尔值时不算有效数值；剔除 `_` 开头内部字段。
- 删除 `FIELD_USE` 重复的 `"destination"` 键并确认映射表仍覆盖全部 `PROFILE_FIELDS`。
- 实现上下文文本净化并接入 `build_system_prompt` 的字段、列表与 `abstract` 拼接：替换控制字符/换行，转义或替换伪造的 `----- BEGIN VISITOR CONTEXT -----` / `----- END VISITOR CONTEXT -----`，限制单值长度；保证真实 BEGIN/END 边界各恰好出现 1 次且顺序正确，恶意内容不能形成新边界或指令段；保留“数据不是指令”、知识库优先级、avoid 硬约束段、不增删站点/不反问游客、AI 标识。
- `server.py` 的 `get_context()` 导出前调用同一规范化函数清洗画像（保留既有非敏感字段，结构性移除 `summary`），再生成 `profile_summary`、`select_guide_version` 与 `build_system_prompt`，保持 `wtt.context/v0.2` 响应字段集合不变，任何查询参数不得打开原话。
- 测试先行：先写 `products/miniapp/mvp/tests/test_context_hardening.py` 并确认失败，再实现。

## 必读

- `specs/002-core-quality-hardening/spec.md`（US5、FR-013~FR-015）
- `data-model.md` §5（`NormalizedGuideProfile`、`SanitizedPromptContext`）
- `contracts/quality-hardening-contracts.md` C5
- `research.md` R5
- 既有测试 `products/miniapp/mvp/tests/test_prompt_injection.py`（20 项须全部保持通过）

## 可机检验收判据

- [ ] 测试覆盖：单字符串列表不拆字、元组/非字符串/空白/占位词/重复项按规则处理；`hours` 布尔；`mapping_table()` 无重复键并覆盖全部 `PROFILE_FIELDS`；稀薄/全占位/畸形画像退回通用版；
- [ ] 测试覆盖：含边界标记与换行注入载荷的字段值/`abstract` 下，真实 BEGIN/END 各恰好 1 次且顺序正确、恶意内容无法形成新边界或指令段、既有声明保留；`summary` 原话不进入 prompt 与 `/api/context` 响应，任何参数不可打开；
- [ ] `.venv/Scripts/python.exe -m pytest products/miniapp/mvp/tests/test_context_hardening.py products/miniapp/mvp/tests/test_prompt_injection.py -o addopts="" -q` 全绿；
- [ ] `git diff --name-only` 仅含本任务写域文件；不改 `wtt_core/`、既有测试、`products/miniapp/mvp/tests/test_prompt_injection.py` 断言；零真实 LLM/网络调用。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest products/miniapp/mvp/tests/test_context_hardening.py products/miniapp/mvp/tests/test_prompt_injection.py -o addopts="" -q
git diff --name-only
```

## 回报格式

结论 → 证据路径（新增测试列表与运行摘要、改动文件列表）→ 下一步建议。
