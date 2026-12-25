# Dispatch D05：T006 反馈服务与权重纯函数测试先行（`tests/test_source_feedback.py`）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T006（US1 测试先行）
- **前置**：W2 并行；`app/services/source_feedback.py` 尚不存在；`app/core/config.py`/`db.py` 由并行包补齐（测试用 `tmp_db` 临时库与 fixture monkeypatch 配置，服务写前防御性建表允许）。
- **目标**：只写 `tests/test_source_feedback.py`，覆盖 US1 服务层全部行为；严格按冻结签名调用。

## 必读（只读）

- `specs/009-source-feedback/tasks.md` 顶部「冻结的服务函数签名」与校验细节
- `specs/009-source-feedback/data-model.md` §2（信源键/主体/列/原因白名单）、§3（公式/FeedbackItem 字段）
- `specs/009-source-feedback/contracts/evidence-feedback-contracts.md` K1–K3
- `specs/009-source-feedback/quickstart.md` §3 场景 1–5
- `tests/test_web_search.py`（`_svc()` 延迟导入与假时钟 fixture 风格）、`tests/conftest.py`（`tmp_db` fixture 用法）、`app/services/evidence.py` 的 `import_evidence_batch`/`query_evidence` 公共接口

## 写域（只允许新建 1 个文件）

- `tests/test_source_feedback.py`

禁止改 `app/` 或其他测试；禁止 `assert not hasattr` 占位；**绝不读取/打印 `.env` 或真实 Key**（本特性不需要任何 Key）；不 `git add/commit/push`；零真实网络/LLM；真实 `data/wtt.db` 不得被触碰/创建。

## 测试写法硬要求

- `_svc()` 内 `importlib.import_module("app.services.source_feedback")`；测试函数体内取模块后调冻结函数名与关键字参数：
  - `submit_feedback(subject_kind, subject_id, *, value, source_key=None, evidence_id=None, dimension="*", reason="", now=None)`
  - `clear_feedback(subject_kind, subject_id, *, source_key=None, dimension=None, now=None) -> int`
  - `list_feedback(subject_kind, subject_id, *, source_key=None, now=None) -> list`
  - `get_subject_feedback_rows(subject_kind, subject_id, *, now=None) -> list`
  - `clear_feedback_state(now=None)`
  - `compute_decay(age_seconds, half_life_seconds)`、`compute_weight(feedback_rows, dimension="*", *, now, min_w=None, max_w=None, step=None, half_life_days=None)`
  - `source_key_for(source_url, source_kind, source_name)`、`is_valid_anon_id(anon_id)`、`preference_label(weight)`、`REASON_LABELS`
- fixture（autouse）用 monkeypatch 设置 7 个 `config.SOURCE_FEEDBACK_*` 默认值为文档值（避免本地 `.env` 干扰），并在前后调用容错 `clear_feedback_state()`；SQL 行数断言用 `db.connect()` 对**临时库**（依赖 `tmp_db` fixture 切换 DB_PATH）执行 `SELECT COUNT(*) FROM source_feedback`（表不存在时以 0 计容错，便于红灯收集）。
- 假时钟 `t0 = datetime(2026, 12, 26, 12, 0, 0)` 注入，不 sleep。

## 必覆盖（≥20 个 test 函数/参数化实例，按 tasks.md T006 全部要点）

1. `source_key_for` 4 类输入（https 去 www.、大写 host 小写、空 URL 回退 `kind:...`、非 http(s) `demo://`/`javascript:` 回退）；`is_valid_anon_id` 正反边界（7 位拒、8 位过、64 位过、65 位拒、中文/空格拒、`None` 拒）。
2. 登录三态与幂等：`up` 权重约 1.1；连续 5 次 `up`（后续 `now` 推进 600s）后行数与 `list_feedback` 长度仍为 1 且 `updated_at` 等于第一次时间字符串（不刷新）；改 `reason` → `updated_at` 更新；`down` 翻转方向 `weight<1` 且行数仍 1；`clear` 返回 item 满足 `value=="clear", weight==1.0, updated_at==""`，表中行删除；重复 `clear` 不抛错幂等。
3. 维度作用域：`"*"` 与 `"ticket_free"` 各存一行互不覆盖；`compute_weight(rows, dimension="*", ...)` 对全局行只算一次；`dimension="bogus"` 与显式 `dimension=""` 抛 `ValueError`。
4. 隔离与输入校验：`u2` 看不到 `u1` 记录；`evidence_id=999999` 抛 `ValueError`；写入一条真实证据（`evidence.import_evidence_batch`，字段按 007 规则合法，`source_kind="web", is_demo=False` 或 `"manual"`）后用其 `id` 传 `evidence_id` 成功并推导出 `source_key`；非法 `value`/`reason`（自由长文本）/超长或含控制字符 `source_key`/`evidence_id` 为 `"123"` 字符串或 `True` bool → 均抛 `ValueError`。
5. 匿名内存与 TTL：`subject_kind="anon", subject_id=<合法 anon_id>` 提交 `up` 后 `list_feedback` 能查到、临时库 `source_feedback` 表行数 **==0**；`now` 推进 `TTL + 1` 秒再查 → 过期为空；不同 `anon_id` 隔离；`clear_feedback_state()` 清空。
6. `clear_feedback`：多信源多维度场景下，传 `(source_key)`（`dimension=None`）清该信源全部维度返回条数；传 `(source_key, dimension="*")` 只删全局维度行；不传 `source_key` 清空该主体全部并返回条数 N，第二次返回 `0`；其他用户不受影响。
7. 权重/衰减/标签纯函数：空列表精确 `1.0`；单条 `up` 行在 `t0` / `t0+30d` / `t0+60d` 的 `weight` 分别 `pytest.approx(1.1)` / `pytest.approx(1.05)` / `pytest.approx(1.025)`（默认 step=0.1）；20 条行列表仍在 `[0.6,1.8]` 内；时间窗内正反馈单调不减、负反馈单调不增；`compute_decay(0, 100)==1.0`、`compute_decay(100,100)==0.5`；`preference_label(1.2)`/`(0.8)`/`(1.0)` 精确字符串为 `偏好提升（权重 1.20）` / `偏好降低（权重 0.80）` / `""`；`REASON_LABELS` 含 5 个指定键。
8. 每条写/查测试确认 `data/wtt.db`（真实仓库路径 `Path("data/wtt.db")`）不存在。

## 可机检验收判据

- `pytest tests/test_source_feedback.py --collect-only -o addopts="" -q` 收集 ≥20 项、0 error；当前运行 `passed==0`（模块不存在导致 failed；若并行包已建好 config/db 也不影响模块缺失红灯），无 collection error；`data/wtt.db` 不存在；只新增 1 文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_source_feedback.py -o addopts="" -q
```

## 体量估计

约 12 分钟：单测试文件 ≥20 场景 + 1 条 pytest 命令。

## 回报格式

结论（收集数/failed 数/失败原因） → 证据路径 → 下一步建议。禁止只读一句就结束。
