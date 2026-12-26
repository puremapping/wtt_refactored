# Dispatch PR14-FIX-A：owner R1/R2 后端修复与测试

- **背景**：owner 审 PR #14 结论「安全与契约无阻塞」，要求合并前修 R1 rejected 复活、R2 默认开启叠加误伤，附非阻塞建议。本包只负责后端代码与后端测试。
- **分支**：`feat/010-auto-extract`（基于已推的 `895eeb3`，直接在其上追加新 commit）

## 写域（只允许这些文件）
- `app/services/long_term_memory.py`
- `app/routers/chat.py`
- `app/core/config.py`（仅如确需）
- `tests/test_memory_auto_extract.py`
- 如 R1 跨会话拒绝口径影响既有测试预期，仅可改 `tests/test_long_term_memory.py` 或 `tests/test_memory_api.py` 中冲突断言并在回报中明示（尽量不改）。

禁改：`web/**`、`docs/**`、`specs/**`、`app/core/db.py`、`tests/baseline/openapi-baseline.json`、其他测试文件。

## R1：rejected 不复活（覆盖 owner 3 条路径）
owner 实测 3 路径：① 同会话 reject `["早起"]` 后说「我讨厌排队」→ 显式并集 `["早起","排队"]` 与旧 rejected JSON 不等而重置 pending，`早起` 复活；② 显式 `["摄影"]` reject 后画像 `interests` 变为 `["摄影","徒步"]`，`refresh_candidates` 把行重置 pending；③ 跨新会话重说同一句重插 pending。
修法（推荐一次到位、覆盖 3 路径）：
1. 新增动态建表（在 `long_term_memory.py` 内用 `conn.execute`，不改 `db.py` SCHEMA）`memory_rejected_items(user_id TEXT NOT NULL, field TEXT NOT NULL, item_key TEXT NOT NULL, PRIMARY KEY(user_id, field, item_key))`（`item_key` 用 `json.dumps(item, ensure_ascii=False, sort_keys=True)` 规范化）。
2. `act_on_candidate(action="reject")` 置 `rejected` 时，把被拒项（列表逐项；标量整体一项）写入 `memory_rejected_items`（`INSERT OR IGNORE`）。`clear_memories` 删除该用户全部 `memory_rejected_items`；`delete_memory` 删除该用户该 `field` 的 `memory_rejected_items`（重置记忆后可重新建议）。
3. 新增内部过滤 `_filter_rejected(user_id, field, value)`：列表字段剔除 `item_key` 在 `memory_rejected_items` 中的项（若结果为空或等于当前已生效记忆值则返回 None 表示跳过）；标量字段若值已被拒则返回 None。`refresh_candidates` 与 `refresh_explicit_memory_intents` 在 upsert 前**都必须**过 `_filter_rejected`，且被拒项**绝不进入候选 `value`**（例：`["早起"]` 被拒后说「我讨厌排队」→ 新候选只为 `["排队"]` 或合并后为不含 `早起` 的列表）。两函数与 `act_on_candidate` 须兼容并发写锁（沿用现有事务写法，勿破坏 `with db.connect()` 事务）。
4. 显式意图提取的合并防覆盖仍保留（并集后统一过滤 rejected 项），同字段 `pending` 行若已包含拒绝后保留的新值，不得把 `rejected` 行的整行重置为含被拒项。

## R2：显式规则降噪 + 默认开关策略
- **默认开关策略（选 owner 方案 2）**：保持默认开启（尊重用户产品诉求「Agent 自动提取」），依靠下方彻底降噪减少噪音；同时确保面板常驻明确提示由前端包加强。在 `MEMORY_AUTO_EXTRACT_ENABLED` 处注释写明「方案甲默认开启，配面板明确提示与确认门禁」。
- **显式降噪必须让 owner 表中的用例全部符合预期**（写进参数化测试）：
  | 原话 | 期望 |
  |---|---|
  | `他讨厌挤地铁` / `她不喜欢排队` | 不产 avoid（排除紧邻第三人称主语：触发短语前带 `他|她|它|朋友|室友|同事|同学|家人|老公|老婆|孩子` 等时不捕获） |
  | `受不了我室友` | 不产 avoid（目标为纯人称/人际词如含「室友」或清洗后属于非旅行对象黑名单 `室友、舍友、男朋友、女朋友` 等时跳过） |
  | `我不是不喜欢博物馆` / `我不讨厌早起` | 不产 avoid（豁免双重否定/非否定模式：`不是不`、`不讨厌`、`没有不喜欢`、`不是讨厌`、`没不喜欢`、`并不讨厌` 等，匹配前先从子句中屏蔽这些豁免片段再判否定） |
  | `他让我记住他喜欢早起` | 不产 interests/avoid（含他人代述信号如 `他让我|她让我|他告诉我|室友让我` 直接跳过该句） |
  | `千万不要去购物店` 与 `千万别去购物店` | 两者产出一致：`avoid = ["购物店"]`（统一剥掉目标开头的「去」前缀，清洗后非空才保留） |
- 「别忘带伞 / 别忘了带伞」保持零产出；在 `refresh_explicit_memory_intents` 函数 docstring 中注明「`别忘` 仅在子句能解析为具体偏好值时产候选，纯提醒事项（如带伞）不产」。

## 非阻塞后端顺手修
1. `chat.py` 把 `refresh_candidates` 与 `refresh_explicit_memory_intents` 拆成**两个独立 `try/except Exception: pass`**（画像失败不影响显式），并合并/复用自动提取限流；用 `await asyncio.to_thread(...)` 执行自动提取避免阻塞事件循环（每个函数内部事务自包含，注意 sqlite 线程安全——`with db.connect()` 每次新建连接，跨线程使用安全）。写 1 个测试证明 `refresh_candidates` 抛异常时 `refresh_explicit_memory_intents` 仍会执行且对话 200 9 字段。
2. `auto_extract_enabled` 读函数**去掉 DDL 与 commit**：改为纯 SELECT，捕获 `sqlite3.OperationalError`（表未建）返回默认 True；建表只放在 `set_auto_extract_enabled` 写函数里（GET 未建表时也不写库）。

## 验证命令
- `.venv/Scripts/python.exe -m pytest tests/test_memory_auto_extract.py tests/test_long_term_memory.py tests/test_memory_api.py tests/test_memory_manage.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`（全量，记录 passed/failed/skipped）
- `Test-Path data/wtt.db`（False）

## 回报格式
结论（R1/R2 修复点 + 非阻塞落地项 + 真实测试数字）→ 证据路径 → 下一步建议。
