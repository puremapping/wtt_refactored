# Dispatch D06：T007 反馈三端点与限流/隔离测试先行（`tests/test_source_feedback_api.py`）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T007（US1 API 测试先行）
- **前置**：W2 并行；反馈路由尚未追加到 `app/routers/evidence.py`。
- **目标**：只写 `tests/test_source_feedback_api.py`，覆盖 `GET /api/evidence/feedback`、`POST /api/evidence/feedback`、`POST /api/evidence/feedback/reset` 全部契约；跑出干净红灯。**预留 US3 守卫测试后续在文件末尾追加的约定（测试函数统一以 `test_fb_` 开头，方便 `-k` 区分，同时本包断言全 fail）**。

## 必读（只读）

- `specs/009-source-feedback/data-model.md` §3.2、§5（4 操作行中前 3 个）
- `specs/009-source-feedback/contracts/evidence-feedback-contracts.md` K1、K2、K5
- `tests/test_web_search_api.py`（限流 monkeypatch、`tmp_db`、TestClient 写法参考）、`app/routers/deps.py`（`current_user_optional` 签名与返回值 shape）
- `tests/conftest.py`

## 写域（只允许新建 1 个文件）

- `tests/test_source_feedback_api.py`

禁止改 `app/` 或其他测试；禁止 `assert not hasattr` 占位；不读 `.env`；不 `git add/commit/push`；零网络/LLM；`data/wtt.db` 不得出现。

## 测试写法硬要求

- 登录态通过 `app.dependency_overrides[deps.current_user_optional]` 注入（假用户 dict 形如 `{"id": "userA", ...}`，先看 `deps.py` 里 `current_user_optional` 返回值实际 shape 并兼容）；fixture 结束后清理 `app.dependency_overrides`。
- fixture monkeypatch `config.SOURCE_FEEDBACK_RATE_ANON_PER_MIN=20`、`SOURCE_FEEDBACK_RATE_USER_PER_MIN=60`、`SOURCE_FEEDBACK_MIN_WEIGHT=0.6`、`SOURCE_FEEDBACK_MAX_WEIGHT=1.8`、`SOURCE_FEEDBACK_STEP=0.1`、`SOURCE_FEEDBACK_HALF_LIFE_DAYS=30`、`SOURCE_FEEDBACK_ANON_TTL_SECONDS=86400`；若 `routers.evidence` 存在 `reset_feedback_limiters` 则调用（用 `getattr(evidence_router, "reset_feedback_limiters", None)` 容错调用，存在才调）；通过 `importlib` 拿 `source_feedback` 若有 `clear_feedback_state` 也容错调用。辅助函数查临时库行数用 `db.connect()` 查 `source_feedback`（表不存在视为 0）。
- 所有测试函数名以 `test_fb_` 开头。

## 必覆盖（对应 tasks.md T007 全部要点）

1. `test_fb_get_empty_and_shape`：匿名无 header GET → 200，key 集合恰 `{"ok","items","defaults"}`，`items==[]`，`defaults` 含 `min_weight/max_weight/step/half_life_days` 且值与默认一致；写入若干反馈后 GET `items` 每项含 11 个 `FeedbackItem` 键（`source_key/source_kind/source_name/dimension/value/reason/reason_label/weight/preference_label/updated_at/reason_text`），登录只返回本人项。
2. `test_fb_post_three_states`：登录 A 依次 POST `up` → 200 键集合恰 `{"ok","item","cleared"}`、`cleared=False`、`item["value"]=="up"`；重复 `up` → 表中行数仍 1；改 `down` → 行数仍 1 且 `item["value"]=="down"`；`clear` → `cleared=True`、`item["weight"]==1.0`、`item["value"]=="clear"`、表中无该行。
3. `test_fb_post_400_matrix`（参数化 ≥12 例，每例断言 **400** 且临时库行数前后相等、匿名内存无新增）：
   - 非 JSON body（`data="not json"`）、JSON 数组（`json=[1,2]`）、空 JSON `{}`、缺 `value`；
   - `value="maybe"`、`value="UP"`（大小写严格）、`value=123`；
   - `dimension="bogus"`、显式 `dimension=""`、`dimension=5`；
   - `reason="随便写一段自由文本"`、`reason=["x"]`；
   - 无 `source_key` 也无 `evidence_id`、`source_key="   "`（纯空白）、`source_key` 201 字、`source_key` 含 `\x00`/`\n`、`evidence_id` 不存在（999999）、`evidence_id="abc"`、`evidence_id=True`、`evidence_id=-1`；
   - 匿名 `X-Feedback-Anon-Id` 缺失、`"x"`（太短）、65 位长串。
4. `test_fb_user_id_in_body_ignored`：登录 A 的 body 含 `"user_id":"userB"` 提交 `up` → 200 后 `SELECT user_id` 为 A 的 ID，B 的 GET 查询为空。
5. `test_fb_reset_endpoint`：A 造 2 个信源反馈 + B 1 个；A 发 `{}` reset → 200 `{"ok":true,"cleared":2}`，再发 `{}` → `cleared==0`；A 再发 `{"source_key": 某键}` → 只清该信源；B 的记录不受影响；匿名无合法 header reset → 400；非法 body（数组）→ 400。
6. `test_fb_rate_limit_429`：monkeypatch `config.SOURCE_FEEDBACK_RATE_ANON_PER_MIN=1` 后调 `evidence_router.reset_feedback_limiters()` → 匿名带合法 header 第 1 次 POST 200、第 2 次 **429** 且行数/内存有效反馈未增加；第 2 次换不同 `source_key` 也 429（按主体/客户端维度限流而非按信源）；reset 端点在阈值 1 下第 2 次也 **429**；GET `/api/evidence/feedback` 在写限流后仍 **200**。
7. 全程断言真实 `Path("data/wtt.db")` 不存在。

## 可机检验收判据

- `pytest tests/test_source_feedback_api.py --collect-only -o addopts="" -q` collect 0 error；当前运行 `passed==0`（路由未实现 → 404/405 断言失败）、无 collection error；`data/wtt.db` 不存在；只新增 1 文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_source_feedback_api.py -o addopts="" -q
```

## 体量估计

约 12 分钟：单 API 测试文件（含参数化 400 矩阵）。

## 回报格式

结论（收集数/failed 数/失败原因） → 证据路径 → 下一步建议。禁止只读一句就结束。
