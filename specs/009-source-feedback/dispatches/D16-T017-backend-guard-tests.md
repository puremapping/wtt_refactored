# Dispatch D16：T017 后端 US3 守卫审计测试（仅末尾追加到 `tests/test_source_feedback_api.py`）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T017（US3）
- **前置**：R2 通过（US1/US2 实现已验收）；`tests/test_source_feedback_api.py` 已存在。
- **目标**：在文件**末尾追加** `test_guard_*` 守卫测试（**不改任何已有行**），把衰减精确性、限流零写库、输入边界、事实表零污染与时间口径锁死；预期直接全绿。

## 必读（只读）

- `specs/009-source-feedback/data-model.md` §2–§7；contracts K2–K5/K7；quickstart §3
- `tests/test_source_feedback_api.py` 现有内容与 fixture 写法（复用其 fixture 与 override 风格）
- `app/services/source_feedback.py`（`compute_weight` 签名）与 `app/services/evidence.py`（`query_evidence`）

## 写域（只允许 1 个文件）

- `tests/test_source_feedback_api.py`（**仅末尾追加**，不得修改/删除已有任何行）

禁止改 `app/` 或其他测试；不 `git add/commit/push`；零网络/LLM；不碰 `.env`；`data/wtt.db` 不得出现。

## 追加内容（函数名前缀 `test_guard_`）

1. `test_guard_half_life_exact`：构造单条 `{"dimension":"*", "value":"up", "updated_at": (now - timedelta(days=30)).isoformat()}`（显式传 `min_w=0.6, max_w=1.8, step=0.1, half_life_days=30` 和固定 `now` 调 `compute_weight`）→ `weight - 1` 与 `0.05` 的差在 1% 内（约 `0.05`）；60 天处 `weight - 1 ≈ 0.025`；再测一条与全局行混合：`compute_weight(rows, dimension="*", ...)` 只算全局行不重复累加（若有 2 条全局行则净贡献为 2 行相加，不为 3 倍）。
2. `test_guard_rate_limit_reset_and_user`：
   - monkeypatch `SOURCE_FEEDBACK_RATE_ANON_PER_MIN=1` 并调 `reset_feedback_limiters()`：匿名先 POST 一次 `up`（200）再 POST 一次 `up`（第二次被 429 或成功？**注意阈值 1 下第一次 upsert 就耗掉配额**——所以测试流程：设阈值 1 前先写入一条反馈，然后 `reset_feedback_limiters()` 清零限流计数，再连续发 2 次 `reset` POST：第 1 次 200（已清掉反馈），补写反馈需调大阈值再调小——**更简单写法**：先写一条反馈 → monkeypatch 阈值=1 + `reset_feedback_limiters()` → 发第 1 次 `POST /api/evidence/feedback/reset`（200，清掉）→ 调大阈值写入新反馈（或直接测试第 1 个写请求后第 2 个写请求 429）→ 推荐直接断言：匿名阈值 1 时第 1 次写请求 200、紧接着第 2 次 `POST /api/evidence/feedback/reset` 返回 **429**（未执行清空——为此先让第 1 次写请求用另一个信源 `source_key2` 写 up，原 `source_key1` 反馈仍在，然后 429 的 reset body 带 `source_key1` → 断言 `source_key1` 的反馈**还在**未被清！这个设计既测 429 又真实验证「429 零清空」）。
   - 登录档同理：monkeypatch `SOURCE_FEEDBACK_RATE_USER_PER_MIN=1` + `reset_feedback_limiters()`，第 1 次写请求用 `source_key2`，第 2 次 reset 带 `source_key1` → **429** 且 `source_key1` 反馈仍在。
3. `test_guard_400_zero_write_extra`（≥8 例参数化或循环）：`dimension=""` 显式空串、`dimension=5`（数字）、`reason=["accurate"]`、`value="Up"`、`source_key="   "`、`source_key` 含 `\x00`、`evidence_id=True`、body `{}` → 每例断言 400 且临时库 `source_feedback` 行数与操作前完全一致。
4. `test_guard_evidence_records_untouched`：往临时库 `import_evidence_batch` 写一条 `credibility="low"` 的证据（`source_kind="manual"` 等合法字段），用户对该 `source_key` 用多个维度/多信源反馈提升权重后，`evidence.query_evidence` 该行 `value/summary/credibility/is_demo` 与写入后原值完全一致；`GET /api/evidence` 响应文本不含 `"preference_weight"` 与 `"priority_citations"`。
5. `test_guard_time_basis_via_priorities_api`：同一 `(city, name, dimension)` 下写一条 `time_basis="collected"` 与一条 `time_basis="published"` 证据（不同 `source_name`/`source_url` 避免合并，且摘要分别带能区分的中文标记词如 `来源甲采集摘要` 与 `来源乙发布摘要`）→ GET `/api/evidence/priorities?city=<city>&include_prompt=1` → 200，响应含 `prompt_text`：逐行检查 `prompt_text.splitlines()`，含 `来源甲采集摘要` 的行含「采集整理时间」且不含「发布时间」，含 `来源乙发布摘要` 的行含「发布时间」。
6. 结尾断言 `Path("data/wtt.db").exists()` 为 False。

## 可机检验收判据

- 追加前后已有行前缀哈希不变（脚本计算追加前文件字节 SHA256 与追加后前 N 字节 SHA256 相等，写进回报）。
- `pytest tests/test_source_feedback_api.py -o addopts="" -q` **全绿**（含原有用例）；若某条守卫失败，**不改实现也不改断言**，原样回报失败测试名与错误摘要（orchestrator 会退回对应实现包返工）。
- `data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_source_feedback_api.py -o addopts="" -q
```

## 体量估计

约 10 分钟：单文件末尾追加守卫用例 + 1 条 pytest。

## 回报格式

结论（passed/failed 列表、前缀哈希自证） → 证据路径 → 下一步建议（失败时指明应退回哪个实现包）。禁止只读一句就结束。
