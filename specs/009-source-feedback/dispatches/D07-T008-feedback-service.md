# Dispatch D07：T008 反馈与权重服务底座 `app/services/source_feedback.py`（US1）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T008
- **前置**：W2 完成（config 7 常量、`db.py` `source_feedback` DDL 已落盘）；`tests/test_source_feedback.py` 已先行红灯；`tests/test_source_feedback_api.py` 已写（后续 D08 实现路由）。
- **目标**：新建 `app/services/source_feedback.py` 实现 US1 服务底座，使 `pytest tests/test_source_feedback.py` 全绿（不改测试断言）。本包**不实现** US2 的 `sort_citations_by_weight` / `annotate_priority_groups`。

## 必读（只读）

- `specs/009-source-feedback/tasks.md` 顶部「冻结的服务函数签名」
- `specs/009-source-feedback/data-model.md` §1–§3（公式与 FeedbackItem 字段约束）、§2.3 DDL
- `specs/009-source-feedback/contracts/evidence-feedback-contracts.md` K1–K3
- `tests/test_source_feedback.py`（逐条对齐测试实际断言的键名/返回值语义；若测试与 data-model 冲突，以契约为准并在回报说明，不偷改测试）
- `app/core/db.py`（`connect()` 用法与 `SCHEMA` 中 `source_feedback` 段）、`app/services/evidence.py` 的 `DIMENSIONS`（`dimension` 合法键集合）与 `query_evidence`（只读复用公开函数查 `evidence_id`；也可直接 SQL `SELECT * FROM evidence_records WHERE id=?`）

## 写域（只允许 1 个文件）

- `app/services/source_feedback.py`（新建）

禁止改测试/config/db/router/其他；不 `git add/commit/push`；零网络/LLM；**绝不读取/打印 `.env`**；测试只用临时库，`data/wtt.db` 不得被创建或修改。

## 实现要点

1. 常量与纯函数：
   - `REASON_LABELS` 恰 5 键：`accurate` 信息准、`helpful` 有帮助、`spammy` 广告多、`outdated` 过时了、`unreliable` 不靠谱。
   - `source_key_for(source_url, source_kind, source_name)`：`urlsplit` 解析 `http`/`https` 且有 hostname → `"domain:" + hostname.lower().lstrip?`（**用 `removeprefix("www.")` 或 `if host.startswith("www."): host = host[4:]`**，不用 lstrip 防误伤）→ 返回；否则 `"kind:" + str(source_kind or "").strip() + ":" + str(source_name or "").strip()`。
   - `is_valid_anon_id(anon_id)`：`isinstance(str)` 且 `re.fullmatch(r"[A-Za-z0-9_-]{8,64}", anon_id)` 匹配。
   - `compute_decay(age_seconds, half_life_seconds)`：`age<=0` 或 `half_life_seconds<=0` → `1.0`；否则 `0.5 ** (age/half_life_seconds)`。
   - `compute_weight(feedback_rows, dimension="*", *, now, min_w=None, max_w=None, step=None, half_life_days=None)`：默认参数 None 时动态读 `config.SOURCE_FEEDBACK_*`；筛选匹配行（`row["dimension"]=="*"`，且当 `dimension != "*"` 时再含 `row["dimension"] == dimension`）；`now` 为 None 时取 `datetime.now()`；`updated_at` ISO 解析失败按 age 0；无匹配行返回精确 `1.0`；否则 `min(max_w, max(min_w, 1.0 + step * net))`。
   - `preference_label(weight)`：`abs(w-1.0)<1e-9` → `""`；`w>1` → `f"偏好提升（权重 {w:.2f}）"`；`w<1` → `f"偏好降低（权重 {w:.2f}）"`。
2. 存储层（登录 DB vs 匿名内存严格分离）：
   - `subject_kind` 必须为 `"user"` 或 `"anon"`，否则 `ValueError`；匿名 `subject_id` 须 `is_valid_anon_id`。
   - 登录 DB：用 `db.connect()` 连接（`sqlite3`）；`_ensure_table(conn)` 执行一次 `CREATE TABLE IF NOT EXISTS source_feedback (...)`（同 DDL）防临时库未 init 建表；所有 `SELECT/INSERT/UPDATE/DELETE` 均带 `WHERE user_id=?`。
   - upsert 规则：`value` 仅 `"up"`/`"down"` 存行（`"clear"` 走删除）；查询现有 `(user_id, source_key, dimension)` 行：
     - 不存在 → INSERT（`created_at=updated_at=now_iso`）；
     - 已存在且 `value` 与 `reason` 均与旧行相同 → **不改 `updated_at`**（也不改 `created_at`），幂等返回原行构造的 FeedbackItem；
     - 已存在但方向或 reason 变了 → UPDATE `value, reason, source_kind, source_name, updated_at=now_iso`（保留 `created_at`）。
   - 匿名内存：`_ANON_STORE: dict` + `_ANON_LOCK = threading.Lock()`，key 为 `(subject_id, source_key, dimension)`，value 为含 `expires_at`（时间戳或 datetime）的行 dict；每次操作按 `now`（默认 `datetime.now()`）清理 `now >= expires_at` 的过期项；每次有效读/写**滑动续期** `expires_at = now + timedelta(seconds=ttl)`（注意：**同值重复 `up` 不改 `updated_at`，但内存 TTL 可滑动续期 `expires_at`——按测试断言执行，若测试对滑动续期有具体期望以测试为准**）；同值重复 upsert 规则与 DB 一致。绝不写 SQLite。
   - `submit_feedback` 校验顺序：`subject_kind/id` → `value ∈ {"up","down","clear"}` → `dimension`（显式传 `""` 也非法！Python 默认参数为 `"*"`，所以校验 `dimension in ("*", *DIMENSIONS)` 会自然拒绝 `""`）→ `reason`（`""` 或 `REASON_LABELS` 键）→ `source_key`（1–200 字符、strip 非空、无 `\x00`–`\x1f` 控制字符）与 `evidence_id`（若 `source_key` 未传有效值则须 `evidence_id` 且 `type(evidence_id) is int`；查库不存在抛 `ValueError`；`source_key` 有效时直接用 `source_key`，忽略不一致 `evidence_id`）；任一项失败抛 `ValueError` 且零写库/零改内存。
   - `clear` 分支：删除该键记录（幂等），返回 FeedbackItem `{"source_key":..., "source_kind":..., "source_name":..., "dimension":..., "value":"clear", "reason":"", "reason_label":"", "weight":1.0, "preference_label":"", "updated_at":"", "reason_text":"未反馈"}`。
   - `list_feedback`：返回当前未过期有效 `up`/`down` 行转 FeedbackItem（含全部 11 个 `FeedbackItem` 键：`weight` 对该行 `dimension` 调 `compute_weight(rows, row["dimension"], now=...)` 合成，`reason_text` 如 `"你标记为有用"`/`"你标记为不靠谱"` 拼上原因标签），按 `(source_key, dimension)` 排序。
   - `get_subject_feedback_rows`：返回原始行 dict（至少含 `source_key/source_kind/source_name/dimension/value/reason/created_at/updated_at`），不泄露他人行；匿名返回前过滤过期项。
   - `clear_feedback`：`source_key=None` → 删该主体全部行返回删除条数；`source_key` 非空时，若 `dimension` 非 None → 删 `(source_key, dimension)`，若 `dimension is None` → 删该 `source_key` 下所有 `dimension`；`source_key` 若传了需校验长度；返回 int 清除数；其他用户数据不动。
   - `clear_feedback_state(now=None)`：清空 `_ANON_STORE`。
3. `source_kind`/`source_name` 冗余字段：从 `evidence_id` 查得行带出；直接传 `source_key` 时 `source_kind` 默认 `""`（或前缀解析）、`source_name` 默认 `source_key`（保证非空可读）。

## 验收判据

- `.venv/Scripts/python.exe -m pytest tests/test_source_feedback.py -o addopts="" -q` **全绿**（passed 数 == 收集数）。
- `pytest tests/test_evidence_model.py -o addopts="" -q` 仍全绿（本模块未污染事实库）。
- 只新建 1 文件；`data/wtt.db` 不存在；无真实网络/LLM。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_source_feedback.py -o addopts="" -q
```

## 体量估计

约 14 分钟：单服务文件 + 1 条 pytest。

## 回报格式

结论（passed 数、实现中因测试约定做的说明） → 证据路径（文件路径 + pytest 输出 + `data/wtt.db` 检查） → 下一步建议。禁止只读一句就结束。
