# PR #6 重审任务书（第二轮 · 打回项修复复核）

- **PR**：https://github.com/puremapping/wtt_refactored/pull/6
- **新 HEAD**：`a025468a42a56bf63b5eaa07620a2206d848ecac`（提交信息：`[parent] 在外站发布回归中补齐离线试调，安全处理未知测试结果`）
- **上一轮结论**：`PR-6-review.md` 打回——10 条判据全过，唯一阻塞为 2 项既有测试因强制门禁预期失效；已在评论 `8088211682` 授权扩大写域至仅这 2 个既有测试文件，并建议 2 条可选加固。
- **完整 diff 原文（只读）**：`C:/Users/mengzhe/.local/share/opencode/shell/f96007ea1755074136c3ffac297c2aa785ed655b/sh_2b167b093001dDli1hGcHx9bin.out`（1896 行，14 文件）

## 本轮重点核对
1. **写域**：14 文件 = 原 12 文件 + 授权扩大的 `tests/test_agent_runtime.py`、`tests/test_console_agents.py`；无其他越界改动。
2. **2 项旧测试修复**：
   - `tests/test_agent_runtime.py:872-888`：`monkeypatch.setattr(agent_runtime, "_default_opener", fake_opener_factory('{"answer":"ok"}'))` 后调 `agent_testbench.run_test("t2", {"agent_id": aid, "question": "接入测试"})` 取得 `ok=True`，再发布；原「建外站→路由」断言保留。
   - `tests/test_console_agents.py:1263-1279`：`monkeypatch.setattr(agent_runtime, "_default_opener", lambda *_: b'{"answer":"ok"}')`，先 `POST /api/agents/test` 得 `ok`，再 `POST /api/agents/{aid}/publish` 断言 200；原「external 不要求 prompt」语义保留。
   - 确认两处均无真实外网/模型调用、无放宽门禁（未改 `require_pass` 或 `publish_agent` 的拒绝条件）。
3. **可选加固落地**：
   - `app/services/agent_testbench.py` `_public_result`：`code if code in _MESSAGES else "unknown"` + `_MESSAGES.get(code, "无法识别测试结果，请重新测试")`，未知 code 不当作通过且不回显原始值。
   - `attach_status` 补充「调用方须先将 rows 限定在同一团队」注释。
   - `tests/test_agent_testbench.py` 新增 `test_unknown_stored_result_is_safe_and_blocks_publish`（手工写未知 code → `code=="unknown"` 且发布被拒）。
4. **CI**：`gh pr checks 6` 在新 push 后为 `pending`（actions/runs/51919920723）；可只读复核 PR 自报的全量数字与新增测试逻辑，若 CI 已出结果请据此判断。
5. 其余 10 条判据是否仍全部满足、有无新引入的问题。

## 回报格式
结论（通过 / 打回 + 逐条核对 + CI 状态）→ 证据路径（文件:行号 / diff 行）→ 下一步建议（是否可 approve/merge；若 CI 未出结果请注明待 CI 转绿后合并）。
