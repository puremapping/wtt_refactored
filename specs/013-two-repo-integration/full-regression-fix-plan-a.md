# FULL-1 只读归因：画像纠正锁 4 项（C 组）+ 纠正墓碑守卫 11 项（B 组）

- 归因范围：仅 `tests/test_profile_corrections.py` 4 项与 `tests/test_correction_guard.py` 11 项。
- 性质：只读归因，未修改业务/测试/baseline；仅新增本文件；探针脚本与临时 pytest 目录都在 Temp。
- 证据：
  - `C:/Users/mengzhe/AppData/Local/Temp/opencode/FULL1-isolated-20261230/full-pytest.log`
  - `C:/Users/mengzhe/AppData/Local/Temp/opencode/FULL1-isolated-20261230/test-reports.jsonl`
  - `specs/013-two-repo-integration/full-regression-isolated.md`、`full-regression-audit.md`
- 定向复现命令（隔离临时库，无网、无真实模型、无 `.env` 读取）：

```text
.\.venv\Scripts\python.exe -m pytest tests/test_correction_guard.py tests/test_profile_corrections.py -q --tb=no -p no:cacheprovider --basetemp=<Temp>/opencode/attr-a-pytest-temp
```

结果：178 项中 15 failed / 163 passed，失败 nodeid 与 FULL-1 完全一致（B 组 11 + C 组 4）。

---

## 一、总览

| 组 | 数量 | 归因 | 最小修复域 | 已批范围 | 需人决策 |
|---|---:|---|---|---|---|
| B 纠正墓碑守卫 | 11 | **013 T-U1C-P 真实回归**：`apply_profile_corrections` 给每个纠正字段写入 `_strong_intent` 锚点，`guard_filtered_profile` 用锚点把「任何不等于当前已纠正值」的模型候选整字段拦下（含列表值），与既有墓碑语义（只拦旧值，放行新值）直接冲突 | 业务：`app/services/conversation/correction_guard.py:414-422` + `app/services/conversation/corrections.py:508-528` | 是（T-U1C-P 写域含两文件），但派单书明确「不得删除/放宽既有确定性（尊重 R5 既有测试）」 | **是**：强意图锚点边界（冻结整字段值 vs 只拦墓碑旧值；是否覆盖列表项）是契约选择，不得擅自改断言 |
| C 画像纠正锁 | 4 | **013 R5b2 真实回归 + 夹具假设失效**：`orchestrator.py:246` 把 `_build_reply_messages` 从 try/except 内提到 try 外，prompt 构造触发 `cities.list_cities()` 查 `attractions`；测试只用 conftest 自动夹具（只改 DB_PATH、不 `init_db`）→ `no such table: attractions` 不再被吞 | 业务优先：`orchestrator.py:246-253` 恢复 try/except 降级（或 `cities.py:44-62` 缺表容错）；夹具加固可选：`tests/test_profile_corrections.py:485-503` 改用 `tmp_db` 或 monkeypatch `cities.supported_description` | 是（R5b2 写域含 `orchestrator.py`；`cities.py` 属 T-U2B/其他域） | 建议业务侧恢复旧降级（不改契约）；如仅加固夹具需人确认是否接受生产路径继续抛错 |

补充：C 组 `test_primary_confirm_lock_reconfirm_and_clear` 在修掉 no-table 后**仍会失败**（`test_profile_corrections.py:563 KeyError: 'primary'`），原因与 B 组同源——`clear` 也写锚点，`guard_filtered_profile` 把模型候选 B 拦掉。即该 1 项依赖 B 组修复。

---

## 二、B 组：纠正墓碑守卫 11 项（根因同一）

### 根因链路（带行号）

1. `tests/test_correction_guard.py:66-71` `_corrected_conv()` 调用 `corr.apply_profile_corrections(...)`；11 项失败测试全部经 `_corrected_conv()` 构造会话（`test_clear_old_values...` 与 `test_tombstone_clear_null_marker...` 直接调用 `apply_profile_corrections`）。
2. `app/services/conversation/corrections.py:508-528`（013 T-U1C-P 新增）为每个 op 字段写入 `conv.profile["_strong_intent"][field] = {"op": op, "before": before, "timestamp": ...}`，包括 `destination`/`must_see`/`hours`/`companions` 的 replace/remove_value/clear。
3. `app/services/conversation/correction_guard.py:414-422`（013 T-U1C-P 新增，位于 `guard_filtered_profile` 字段循环内）：
   - 第 416-419 行取 `anchors = conv.profile.get("_strong_intent", {})` 与 `anchor = anchors.get(key)`；
   - 第 420 行 `protected = conv.profile.get(key)`（纠正后的当前值；`clear` 后为 `None`）；
   - 第 421 行 `if value != protected and not _affirmative_remention(value, user_text, key): continue`。
   - 结果：只要该字段被纠正过，模型给出的**任何新值**（既非旧墓碑值、也非当前值）都被整字段丢弃，`_allowed_value` 的墓碑放行语义（只拦 `old_value`）根本走不到。
   - 附加缺陷：第 421 行把**列表值**原样传给 `_affirmative_remention`；`_value_key`（`correction_guard.py:131-152`）对 list 返回 `str(value)`，永远无法在 `user_text` 中匹配，因此列表字段即使被用户肯定重提（`改回兵马俑`）也解不开。
4. 对照基线 `git show HEAD:app/services/conversation/correction_guard.py`：HEAD 无 `_strong_intent` 锚点块，只有墓碑规则；11 项测试是 013 前既有契约（`tests/test_correction_guard.py` 为 FIX-B2/FIX-C1 契约，T-U1C-P 派单书要求尊重既有确定性）。

### 逐 nodeid

| nodeid | 预期 | 实际 | 根因文件:行号 | 最小修复域 | 已批范围 | 需人决策 |
|---|---|---|---|---|---|---|
| `tests/test_correction_guard.py::test_tombstone_new_scalar_value_allowed`（函数 :112，断言 :115） | `{"destination": "长沙"}`（新值放行，只拦旧值上海） | `{}` | `correction_guard.py:416-422`；锚点写入 `corrections.py:508-528`（destination replace→成都） | 业务（守卫/锚点语义） | 是（T-U1C-P 写域） | 是（是否冻结整字段值） |
| `...::test_tombstone_remove_value_blocks_only_deleted_item`（:118，:121） | `{"must_see": ["故宫", "长城"]}` | `{}` | 同上；另 `:421` 对 list 调 `_affirmative_remention` 永不成立 | 业务 | 是 | 是 |
| `...::test_tombstone_replace_list_blocks_whole_old_list_items`（:124，:128） | `{"must_see": ["长城"]}` | `{}` | 同上（must_see replace 锚点） | 业务 | 是 | 是 |
| `...::test_tombstone_clear_blocks_old_value_but_allows_new_value`（:146，:150） | `{"hours": 6}`（8 被拦，6 放行） | `{}` | 同上（hours clear 锚点，protected=None） | 业务 | 是 | 是 |
| `...::test_tombstone_clear_null_marker_does_not_block_new_values`（:153，:159） | `{"hours": 8}`（old_value=None 的 clear 不冻结字段） | `{}` | 同上 | 业务 | 是 | 是 |
| `...::test_tombstone_clear_list_blocks_old_items_but_allows_new_items`（:162，:166） | `{"must_see": ["颐和园", "长城"]}`；再跑旧值返回 `{}` | `{}`（第一次即空） | 同上（must_see clear 锚点） | 业务 | 是 | 是 |
| `...::test_affirmative_remention_unblocks_removed_list_item`（:200，:204） | `{"must_see": ["故宫", "新地标"]}` | `{}` | 同上 + list 传入 `_affirmative_remention` 缺陷 | 业务 | 是 | 是 |
| `...::test_guard_is_pure_and_deterministic`（:296，:308） | `out1` 含 `must_see`，可 `append` 且不污染入参 | `out1` 无 `must_see` → `KeyError: 'must_see'` | 同上（must_see 被锚点拦，确定性/纯函数断言无法执行） | 业务 | 是 | 是 |
| `...::test_real_glm_step4_sample_all_resurrections_blocked`（:331，:338） | `out["must_see"] == ["故宫"]`，其余新字段保留 | `KeyError: 'must_see'`（列表被整段拦） | 同上（must_see 锚点；companions/secondary/primary_intensity 无锚点故保留） | 业务 | 是 | 是 |
| `...::test_change_back_list_item_unblocks`（:485，:489） | `{"must_see": ["故宫", "兵马俑"]}`（user_text「改回兵马俑」肯定重提） | `{}` | 同上 + list 传参缺陷（肯定重提也解不开） | 业务 | 是 | 是 |
| `...::test_clear_old_values_never_resurrect_without_affirmative_remention`（:599，:611） | `{"companions": "父母", "must_see": ["新景点"]}` | `{"companions": "父母"}`（must_see 列表被整段拦） | 同上（must_see clear 锚点 + list 传参缺陷；companions 因「还是和父母一起去」命中肯定线索才保留） | 业务 | 是 | 是 |

### 定性

- **真实回归，不是夹具问题，也不是旧断言简单过时**：11 项测试在 HEAD 语义下全部成立；013 T-U1C-P 新增锚点后行为契约被改写。
- 但 T-U1C-P 的新需求（「保护已纠正结果不被第三个模型值覆盖」）与既有测试（「纠正后模型给非旧值的新值应放行」）在语义上**互斥**，属于有意识契约选择，必须上报人，不得擅自改测试断言。

### 可选修复方向（供人决策，未实施）

- 方案 1（推荐，业务收窄）：锚点只拦「回到用户已撤销/已替换掉的旧值」或「与用户本轮明确表述冲突」的候选；非墓碑新值与列表项的肯定重提放行；同时修正 `:421` 对列表值逐项调用 `_affirmative_remention`。保持 11 项既有断言不动。
- 方案 2（业务收窄 + 字段分级）：仅 `primary`（确认锁）等真正「用户锁定」字段保留整值冻结，其余字段沿用墓碑语义；需核对 `tests/test_013_*` 与 R5 验收。
- 方案 3（契约迁移，禁止擅自）：承认「强意图冻结整字段值」为新契约，逐条改写 11 项断言；**必须先列出给责任人批准**。

---

## 三、C 组：画像纠正锁 4 项（no such table: attractions）

### 根因链路（带行号）

1. `tests/test_profile_corrections.py:485-503` `_chat_with_extract` 只 monkeypatch `web_search.can_use_search` 与 `orch._is_supported_destination`，**没有请求 `tmp_db` fixture**，也没有 patch `cities.supported_description`。
2. `tests/conftest.py:39-50` autouse `_isolated_default_db` 只把 `app.core.db.DB_PATH` 指向 `tmp_path/autouse.db`，**不执行 `init_db()`**；因此库文件是空的（无 `attractions` 表）。
3. `app/services/conversation/orchestrator.py:246-253`（013 R5b2 改动）：`reply_messages = _build_reply_messages(conv, itinerary=projected_itinerary, guidance=guidance_decision)` 被**提到 try 块之外**（当前 try 从约 :270 开始，只包住 `llm.chat_raw`）。HEAD 版本（`git show HEAD:app/services/conversation/orchestrator.py:121-140`）中 `_build_reply_messages(...)` 位于 `try: msg = llm.chat_raw(...)` 内，异常被 `except Exception` 吞掉并降级为「回复生成异常」文本。
4. `app/services/conversation/prompts.py:164` 在构建回复 prompt 时调用 `cities.supported_description()`。
5. `app/services/cities.py:158-167` `supported_description()` → `list_cities()`（`cities.py:44-62`）→ `_has_city_column()`（`cities.py:30-37`）在空库上 `PRAGMA table_info(attractions)` 返回空集，`False`；随后 `cities.py:60` 执行 `SELECT COUNT(*) FROM attractions` → `sqlite3.OperationalError: no such table: attractions`。
6. 异常未被捕获（因第 3 步的 try 外提），4 项测试在 `orch.chat(...)` 直接抛出。

### 逐 nodeid

| nodeid | 预期 | 实际 | 根因文件:行号 | 最小修复域 | 已批范围 | 需人决策 |
|---|---|---|---|---|---|---|
| `tests/test_profile_corrections.py::test_primary_confirm_lock_prevents_model_override_and_persists`（函数 :506，调用 :530） | chat 返回且 `out/stored.profile["primary"] == 确认值`，模型 B 不覆盖 | `sqlite3.OperationalError: no such table: attractions`（`cities.py:60`，经 `prompts.py:164`、`orchestrator.py:246`） | `orchestrator.py:246-253`（try 外提）；`cities.py:30-62`（缺表不容错）；`tests/conftest.py:39-50` + `tests/test_profile_corrections.py:485-503`（空临时库夹具假设） | 业务（orchestrator 恢复 try/except 降级，或 cities 缺表容错）；可选夹具加固 | R5b2 写域含 orchestrator.py；cities.py 属 T-U2B 域 | 建议业务侧恢复旧降级；是否只改夹具需人确认 |
| `...::test_primary_confirm_lock_reconfirm_and_clear`（:538，调用 :552） | 重确认后模型 B 不覆盖；`clear` 后模型 B 可写入（:563 `stored_after_clear.profile["primary"] == B`） | 第一层同上 no-table；**修掉 no-table 后第二层仍失败**：`test_profile_corrections.py:563 KeyError: 'primary'`（`clear` 写入 `_strong_intent` 锚点，`correction_guard.py:421` 拦掉模型候选 B） | 同上 + `corrections.py:508-528` / `correction_guard.py:416-422`（B 组同源） | 业务（C 修复 + B 锚点修复） | 是 | 是（依赖 B 决策） |
| `...::test_primary_confirm_lock_session_isolation_and_reset`（:567，调用 :578） | 新会话可写入模型 B，原会话保持 A | `sqlite3.OperationalError: no such table: attractions` | 同第 1 项 | 业务/夹具 | 是 | 同上 |
| `...::test_primary_unconfirmed_keeps_original_merge_and_chat_behavior`（:588，调用 :603） | 未确认 primary 时 `_merge_profile` 默认后者覆盖，chat 后存储 B | `sqlite3.OperationalError: no such table: attractions` | 同第 1 项 | 业务/夹具 | 是 | 同上 |

### 定性

- **真实回归（R5b2 改动引入）叠加夹具假设失效**：`_build_reply_messages` 从 try 内移到 try 外，使原本被吞掉的 DB 异常变成未捕获崩溃；测试侧 `_chat_with_extract` 依赖「chat 回复路径不查库/异常被吞」的旧假设。
- 不是「旧断言需要契约迁移」：4 项断言仍描述有效行为。

### 探针验证（只读，未改仓库）

- 探针插件 `C:/Users/mengzhe/AppData/Local/Temp/opencode/attr_probe_plugin.py`：仅把 `cities.list_cities` 包成缺表时返回 `[]`，定向跑 `test_profile_corrections.py -k primary` → 4 项中 3 项通过，`test_primary_confirm_lock_reconfirm_and_clear` 仍失败（:563 `KeyError: 'primary'`，B 组锚点所致）。
- 探针插件 `C:/Users/mengzhe/AppData/Local/Temp/opencode/attr_probe_plugin2.py`：同时（a）`list_cities` 缺表返回 `[]`、（b）`apply_profile_corrections` 后剥离 `_strong_intent` → `tests/test_correction_guard.py` + `tests/test_profile_corrections.py` 共 178 项 **178 passed / 0 failed**。证明两组 15 项失败完全由上述两个根因覆盖。

---

## 四、建议修复顺序（仅建议，未实施）

1. **C 组业务修复（先做，低争议）**：`orchestrator.py:246-253` 恢复 HEAD 的 try/except 降级（或把 `_build_reply_messages` 的 cities 查询改为缺表返回空/延迟到 try 内），使 4 项中 3 项转绿；同时评估 `tests/test_profile_corrections.py:485-503` 是否需要显式 `tmp_db` 夹具加固（避免再次依赖「异常被吞」）。
2. **B 组需人决策后修复**：确定强意图锚点边界（方案 1/2/3），再改 `correction_guard.py:414-422`（含列表值 `_affirmative_remention` 传参）与 `corrections.py:508-528`；此步同时解决 C 组第 2 项（:563）。
3. 修复后复跑定向两文件，再跑 FULL-1 隔离回归并更新证据。

## 五、偏离/限制

- 未修改任何业务、测试、baseline；仅新增本归因文件。
- 未执行完整 FULL-1（只定向复现两文件 15 项），未读密钥、未联网、未调用真实模型。
- 探针仅在 Temp 目录下以 pytest 插件方式临时 monkeypatch，未落盘改仓库。
