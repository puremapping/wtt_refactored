# Dispatch P05：T006 US1 长期记忆服务测试先行（`tests/test_long_term_memory.py`）

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T006（US1 测试先行）
- **前置**：`app/services/long_term_memory.py` 尚不存在；`tmp_db` fixture 由 `tests/conftest.py` 提供。

## 必读（只读）

- `specs/010-memory-candidates/tasks.md` 顶部「冻结的服务公开接口与测试 mock 约定」
- `specs/010-memory-candidates/data-model.md` §1–§5（DDL、值域/35 词、证据片段、状态机）
- `specs/010-memory-candidates/contracts/memory-contracts.md` K1–K3、K5
- `app/services/conversation/store.py`（`save_session` 签名与 `load_session` 如何拆 `profile` JSON）与 `app/services/conversation/models.py`（`Conversation` 字段/构造方式）
- `tests/conftest.py`（`tmp_db` 用法）与 `tests/test_source_feedback.py`（`_svc()` 延迟导入风格）

## 写域（只允许新建 1 个文件）

- `tests/test_long_term_memory.py`

禁止改 `app/` 或其他测试；禁止 `assert not hasattr` 占位；不读 `.env`；不调用指向真实仓库路径的 `init_db()`；不 `git add/commit/push`；零网络/LLM；真实 `data/wtt.db` 必须前后不存在（可用 fixture 断言 `not Path("data/wtt.db").exists()`）。

## 测试写法硬要求

- `_svc()` 内 `importlib.import_module("app.services.long_term_memory")`；每个测试函数体内取模块 `m` 后调冻结函数名与关键字参数：
  - `validate_memory_value(field, value)`、`is_sensitive(text)`、`format_value_text(field, value)`
  - `extract_profile_candidates(profile, messages)`、`find_evidence_snippet(messages, field, value, max_len=...)`
  - `list_memories(user_id)`、`list_candidates(user_id, session_id=None)`
  - `refresh_candidates(user, session_id, *, now=None)`
  - `act_on_candidate(user_id, candidate_id, action, *, value=..., now=None)` —— **不传编辑值时不传 `value` 关键字**（让它走默认 `_UNSET`）；测试非法值时显式传 `value=None` 或非法值。
- 用 `tmp_db` fixture（临时库文件）：造会话用 `Conversation` 实例设置 `session_id`（如 `"ses_uA_1"`）、`profile` dict、`messages` list、`turn=3`、`ready=True`、`created_at`（若构造参数没有则设属性），调用 `save_session(conv, user_id="uA")` 落临时库；然后用 `list_candidates` / `act_on_candidate` 测试。
- 查临时库表行数辅助：通过 `from app.core import db; with db.connect() as conn: conn.execute("SELECT COUNT(*) FROM ...")`（表不存在时 try/except 返回 0，方便红灯收集）；假时钟 `t0 = datetime(2026, 12, 26, 15, 0, 0)` 注入 `now=` 不 sleep。

## 必覆盖（≥22 个 test 函数/参数化实例）

1. `validate_memory_value`：`pace` 三枚举通过（含 strip 空白）；`"慢"`/`"飞快"`/`123`/`None` 抛 `ValueError`；`companions` 五枚举通过、`"和爸妈"`/`""` 抛 `ValueError`；未知 `field="destination"` 抛 `ValueError`；`interests`/`avoid` 列表去重保序、占位项 `"未知"`/`""` 被过滤跳过、全被过滤为空抛 `ValueError`、单项 61 字抛 `ValueError`、31 项抛 `ValueError`、传字符串 `"古建筑"` 而非 list 抛 `ValueError`。
2. `is_sensitive` 与 `SENSITIVE_KEYWORDS`：对「身份证」「银行卡」「手机号」「佛教」「性取向」True；对「古建筑」「咖啡馆」「博物馆」「美食」False；常量含 35 词（`len(m.SENSITIVE_KEYWORDS) == 35`，以 data-model §3 元组字面 35 项为准）。`format_value_text`：列表顿号连接、标量 `str`。
3. `extract_profile_candidates`：画像含 4 稳定字段（合法值）+ 全部一次性字段（`destination/origin/hours/primary/secondary/must_see/summary`）+ 额外非枚举 `pace` 对照或单独用例 → 返回 `list`，每项恰 3 键 `field/value/evidence` 且只含稳定字段；`pace="慢"` 非枚举跳过；`interests` 含敏感词项（如 `"我的身份证"`）→ 该列表字段整字段跳过；`evidence` 长度 ≤60；`find_evidence_snippet` 只匹配 `role=="user"`（assistant 消息里有同词也不采用），>120 字长消息截断结果 ≤60。
4. 候选状态机（登录 `user={"id":"uA", ...}`）：
   - `refresh_candidates` 返回该会话 pending `Candidate`：每项恰 11 键（`id,session_id,field,field_label,value,value_text,kind,evidence,status,created_at,decided_at`），`kind=="new"`、`status=="pending"`；此时 `list_memories` 为 `[]` 且临时库 `long_term_memories` 行数 0。
   - `act_on_candidate(..., action="confirm")`（不传 value）：写入记忆，返回 `memory` 9 键、`candidate["status"]=="accepted"`；`list_memories` 出现该值；同参数重复 confirm → 记忆行数仍 1 且 `updated_at` 不变。
   - `action="reject"`：返回 `memory is None`、`candidate["status"]=="rejected"`、记忆表不变；再次 `refresh_candidates` 同会话同值 → 该候选不再出现在返回 pending 列表中；若会话 profile 该字段改成新值 → 重新出现为 pending。
   - 已有记忆 `pace="松散"`，新会话 S2 候选 `pace="紧凑"` → `kind=="update"`；确认前 `list_memories` 里 `pace` 仍为「松散」；确认后 `pace` 变为「紧凑」且该字段只有 1 条记忆。已有记忆同值新会话 → 不生成该字段 pending 候选。
5. 错误与边界：`refresh_candidates` 传他人会话 SB 或不存在的 session → 抛 `m.NotFoundError`；`session_id=""` 或 101 字 → `ValueError`；`act_on_candidate` 显式 `value=None`、非法枚举值、含敏感词 `value` → `ValueError` 且记忆值与候选 status 均未改变；越权操作他人 `candidate_id` → `NotFoundError`；`action="bogus"` → `ValueError`；`list_candidates` 只含 pending 且候选值 != 当前记忆值、按 `MEMORY_FIELDS` 顺序（`pace` 在 `interests` 前）。

## 可机检验收判据

- `pytest tests/test_long_term_memory.py --collect-only -o addopts="" -q` 收集 ≥22 项、0 error；当前运行 `passed==0`（ModuleNotFoundError failed）；`data/wtt.db` 不存在；只新增 1 文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_long_term_memory.py -o addopts="" -q
```

## 体量估计

约 12 分钟：单测试文件 ≥22 场景。

## 回报格式

结论（收集数/failed 数/失败原因） → 证据路径 → 下一步建议。禁止只读一句就结束。
