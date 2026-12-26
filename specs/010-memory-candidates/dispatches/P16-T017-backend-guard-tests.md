# Dispatch P16：T017 US3 后端隔离/敏感/隐私守卫测试（仅末尾追加）

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T017（US3）
- **前置**：R2 通过（7 个操作全部实现）；`tests/test_memory_api.py` 已存在。
- **目标**：在 `tests/test_memory_api.py` **末尾追加** `test_guard_*` 守卫测试（不改任何已有行，前缀 SHA256 自证），预期直接全绿；失败不改实现/断言，原样回报。

## 必读（只读）

- `specs/010-memory-candidates/tasks.md` T017 全文；contracts K2–K5、K7；`data-model.md` §2–§6
- `tests/test_memory_api.py` 现有 fixture 与辅助函数（复用 override `current_user_optional`、造会话、统计表行数等，只调用不修改）
- `app/core/db.py`（`connect()`）、`app/services/long_term_memory.py`

## 写域（只允许 1 个文件）

- `tests/test_memory_api.py`（**仅末尾追加**）

禁止改 `app/` 或已有测试行；不 `git add/commit/push`；零网络/LLM；不碰 `.env`；`data/wtt.db` 不得出现。

## 追加内容（函数名前缀 `test_guard_`，对应 tasks T017 5 组全部）

1. `test_guard_unauth_all_ops_401`：override `current_user_optional` 返回 None（未登录/匿名），对全部 **7 个操作**发请求（`GET /api/memories`、`DELETE /api/memories`、`GET /api/memories/candidates`、`POST /api/memories/candidates`、`POST /api/memories/candidates/{cid}`、`PUT /api/memories/{mid}`、`DELETE /api/memories/{mid}`，body 带看似合法值）→ **全部 401**（`r.status_code == 401`）；请求前后临时库 `memory_candidates` 与 `long_term_memories` 行数完全不变（匿名零持久化）。
2. `test_guard_cross_user_isolation_and_forge`：A、B 两个用户各有自己的会话与至少 1 条已确认记忆和 1 条 pending 候选（分别造会话并用服务或接口确认）：
   - A（登录态 override 为 A）用 B 的 `session_id` 调 `POST /api/memories/candidates` → **404**，且 `detail == "会话不存在"`（或含「会话不存在」且不含敏感信息）；
   - A 用 B 的 `cid`/`mid` 依次发：候选 `confirm`、候选 `reject`、记忆 `PUT`（合法新值）、记忆 `DELETE` → **全部 404**，且这 4 次响应的 `detail` **字符串完全相等**（统一「记录不存在」，不可区分存在性）；
   - A 在自己合法请求 body/query 里额外带 `"user_id": "<B的id>"` → 被忽略（返回的数据归属仍为 A，B 的记忆/候选行数与 `value` 完全未变）；
   - B 重新登录态验证自己的 `GET /api/memories` 结果完全未变。
3. `test_guard_sensitive_never_stored`：造画像 `interests` 含敏感词的会话 → 提取候选里不含 `interests`（或不含敏感值）；对合法候选 `confirm` 显式传敏感 `value` 或 `PUT /api/memories/{mid}` 传敏感 `value`（≥6 个敏感样例参数化：含「身份证」「银行卡」「手机号」「家庭住址」「宗教」「收入」各 1 例）→ **全 400** 且库中记忆值不包含任何敏感词；正常兴趣（「古建筑」「博物馆」「美食」）经 `confirm` 能正常写入 `200`（不误伤）。
4. `test_guard_no_events_log_profile_pollution`：
   - 会话造好后记录临时库 `events` 表行数、`SELECT id, profile FROM sessions ORDER BY id` 的所有 `(id, profile)` 快照、`evidence_records` 与 `source_feedback` 行数；开启 `caplog.at_level(logging.INFO)`（或 `logging.DEBUG` 捕获）；
   - 完成一轮完整流程：`POST /api/memories/candidates` 提取 → `confirm` 确认（含记忆里的特定值字符串如 `"古建筑"` 或 `pace` 值）→ `PUT` 编辑为独特标记值（如 `"独特标记偏好XYZ"`）→ `DELETE` 单条 → 再确认再 `DELETE /api/memories` 清空；
   - 断言：`events` 表行数不变；`sessions` 的 `(id, profile)` 快照逐字节不变；`evidence_records`/`source_feedback` 行数不变；`caplog.text` **不包含** `"独特标记偏好XYZ"` 也不包含测试里写入的 `evidence` 原文标记词（可用长度 >20 的独特原话标记确认日志未打印它）；接口响应中 `evidence` 长度均 ≤60；`GET /api/memories` 每条 `Memory` 含 `source_session_id`（即使之后从临时库 `sessions` 删掉该行，`GET /api/memories` 依然 200 不报错——放在 `events`/profile 快照断言之后再删 `sessions` 行测试降级行为）。
5. 每个守卫测试尾部断言真实 `Path("data/wtt.db")` 不存在。

## 验收判据

- 追加前后已有内容前缀 SHA256 自证相等（脚本算 `sha256(old_bytes)` 与 `sha256(new_bytes[:len(old_bytes)])` 并贴进回报）。
- `.venv/Scripts/python.exe -m pytest tests/test_memory_api.py -o addopts="" -q` **全绿**（原有用例 + 新守卫全 passed）；若某守卫失败，原样报告失败名与错误摘要，**不改实现、不改断言**。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_memory_api.py -o addopts="" -q
```

## 体量估计

约 10 分钟：末尾追加守卫测试 + 1 条 pytest。

## 回报格式

结论（passed/failed 列表、前缀哈希自证） → 证据路径 → 下一步建议（失败则指明退回包）。禁止只读一句就结束。
